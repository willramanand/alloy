"""Machine validator for Agni-Studio-Acceptance-Ledger.csv (§6.7) & strict candidate gate (W05).

Checks (default mode):
1. All required columns exist and every row has a unique non-empty ID.
2. Every status is one of the documented §6.7 values.
3. Every `Passed` row has a non-empty `Observed` cell AND existing repo-contained evidence path(s).
4. Evidence paths cannot escape `repo_root` (`..` / absolute paths outside root rejected).
5. `Failed` or `Deferred` on data-loss rows (`B09`, `P04.3`, `P08.3`) is a blocking error.
6. Missing/unverified rows (`Not started`, `Blocked`, `In progress`, `Inconclusive`, `Deferred`)
   may not fill `Observed` with literal `'0'`.

Additional checks in `--strict-candidate` mode:
7. Missing required candidate IDs (when `--expected-ids` provided).
8. Empty (0-byte) artifact files on `Passed` rows.
9. `Passed` rows whose ONLY evidence paths are `.agni` source files (no executed artifact/log/JSON).
10. Mismatched `Studio revision` vs `--expected-sha` or `Agni revision` vs `--expected-agni`.
11. Any `Blocked`, `In progress`, `Failed`, `Not started`, or `Inconclusive` row fails qualification.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import pathlib
import sys
import tempfile

VALID_STATUSES = {
    "Not started",
    "In progress",
    "Passed",
    "Failed",
    "Blocked",
    "Inconclusive",
    "Deferred",
}
NON_PASSED_NO_ZERO = {
    "Not started",
    "Blocked",
    "In progress",
    "Inconclusive",
    "Deferred",
}
STRICT_DISALLOWED_STATUSES = {
    "Blocked",
    "In progress",
    "Failed",
    "Not started",
    "Inconclusive",
    "Deferred",
}
DATA_LOSS_IDS = {"B09", "P04.3", "P08.3"}
REQUIRED_COLS = [
    "Kind",
    "ID",
    "Phase",
    "Area",
    "Acceptance criterion",
    "Status",
    "Observed",
    "Evidence path",
]


def _parse_expected_ids(raw: str | None) -> set[str]:
    if not raw:
        return set()
    cand = pathlib.Path(raw)
    if cand.is_file():
        text = cand.read_text(encoding="utf-8")
        return {tok.strip() for line in text.splitlines() for tok in line.split(",") if tok.strip() and not tok.strip().startswith("#")}
    return {tok.strip() for tok in raw.split(",") if tok.strip()}


def _sha_matches(row_sha: str, expected_sha: str) -> bool:
    rs = row_sha.strip().lower()
    es = expected_sha.strip().lower()
    if not rs:
        return False
    # Allow exact match, or short-prefix match (e.g. 7-12 char commit hash matching full 40-char SHA).
    if rs == es:
        return True
    if len(rs) >= 7 and es.startswith(rs):
        return True
    if len(es) >= 7 and rs.startswith(es):
        return True
    return False


def _agni_matches(row_agni: str, expected_agni: str) -> bool:
    ra = row_agni.strip().lower()
    ea = expected_agni.strip().lower()
    if not ra:
        return False
    return ea in ra


def validate_ledger(
    ledger: pathlib.Path,
    repo_root: pathlib.Path,
    *,
    strict_candidate: bool = False,
    expected_sha: str | None = None,
    expected_agni: str | None = None,
    expected_ids: set[str] | None = None,
) -> dict:
    root_resolved = repo_root.resolve()
    errors: list[str] = []
    seen_ids: set[str] = set()
    status_counts: dict[str, int] = {}
    data_loss_failures: list[str] = []
    missing_evidence: list[str] = []
    empty_artifacts: list[str] = []
    source_only_evidence: list[str] = []
    metadata_mismatches: list[str] = []

    with ledger.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = set(reader.fieldnames or [])
        missing_cols = sorted(set(REQUIRED_COLS) - cols)
        if missing_cols:
            return {
                "status": "FAIL",
                "ledger": str(ledger.name),
                "strict_candidate": strict_candidate,
                "total_rows": 0,
                "status_counts": {},
                "data_loss_failures": [],
                "missing_evidence_for_passed": [],
                "empty_artifacts": [],
                "source_only_evidence": [],
                "metadata_mismatches": [],
                "missing_required_ids": [],
                "error_count": 1,
                "errors": [f"missing CSV columns: {missing_cols}"],
            }

        for row_num, row in enumerate(reader, start=2):
            rid = (row.get("ID") or "").strip()
            status = (row.get("Status") or "").strip()
            observed = (row.get("Observed") or "").strip()
            ev_path = (row.get("Evidence path") or "").strip()
            studio_rev = (row.get("Studio revision") or "").strip()
            agni_rev = (row.get("Agni revision") or "").strip()

            if not rid:
                errors.append(f"row {row_num}: empty ID")
                continue
            if rid in seen_ids:
                errors.append(f"row {row_num}: duplicate ID {rid}")
            seen_ids.add(rid)

            if status not in VALID_STATUSES:
                errors.append(f"{rid}: invalid status '{status}'")
            status_counts[status] = status_counts.get(status, 0) + 1

            if strict_candidate and status in STRICT_DISALLOWED_STATUSES:
                errors.append(f"{rid}: strict candidate gate disallows status='{status}'")

            if status == "Passed":
                if not observed:
                    errors.append(f"{rid}: status=Passed but Observed is empty")
                if not ev_path:
                    missing_evidence.append(rid)
                    errors.append(f"{rid}: status=Passed but Evidence path is empty")
                else:
                    existing_parts: list[pathlib.Path] = []
                    for part in [p.strip() for p in ev_path.split(";") if p.strip()]:
                        raw_rel = part.split("#", 1)[0]
                        cand_path = pathlib.Path(raw_rel)
                        if cand_path.is_absolute() or ".." in cand_path.parts:
                            missing_evidence.append(rid)
                            errors.append(f"{rid}: evidence path escapes repo root: {part}")
                            continue
                        resolved = (root_resolved / cand_path).resolve()
                        if not resolved.is_relative_to(root_resolved):
                            missing_evidence.append(rid)
                            errors.append(f"{rid}: resolved evidence path escapes repo root: {part}")
                        elif not resolved.exists():
                            missing_evidence.append(rid)
                            errors.append(f"{rid}: evidence path missing: {part}")
                        else:
                            existing_parts.append(resolved)
                            if strict_candidate and resolved.is_file() and resolved.stat().st_size == 0:
                                empty_artifacts.append(rid)
                                errors.append(f"{rid}: strict candidate gate rejects empty (0-byte) artifact: {part}")

                    if strict_candidate and existing_parts:
                        has_non_source_artifact = any(
                            p.is_file() and p.stat().st_size > 0 and p.suffix.lower() != ".agni"
                            for p in existing_parts
                        )
                        if not has_non_source_artifact:
                            source_only_evidence.append(rid)
                            errors.append(
                                f"{rid}: strict candidate gate rejects evidence without a non-empty non-.agni artifact file"
                            )

                if strict_candidate and expected_sha and not _sha_matches(studio_rev, expected_sha):
                    metadata_mismatches.append(rid)
                    errors.append(
                        f"{rid}: Studio revision '{studio_rev}' does not match --expected-sha '{expected_sha}'"
                    )
                if strict_candidate and expected_agni and not _agni_matches(agni_rev, expected_agni):
                    metadata_mismatches.append(rid)
                    errors.append(
                        f"{rid}: Agni revision '{agni_rev}' does not match --expected-agni '{expected_agni}'"
                    )

            if status in {"Failed", "Deferred"} and rid in DATA_LOSS_IDS:
                data_loss_failures.append(rid)
                errors.append(f"{rid}: BLOCKING data-loss gate status={status}")

            if status in NON_PASSED_NO_ZERO and observed == "0":
                errors.append(f"{rid}: status={status} must not fill Observed with '0'")

    missing_required_ids: list[str] = []
    if strict_candidate and expected_ids:
        missing_required_ids = sorted(expected_ids - seen_ids)
        for mid in missing_required_ids:
            errors.append(f"missing required candidate ID: {mid}")

    return {
        "status": "PASS" if not errors else "FAIL",
        "ledger": str(ledger.name),
        "strict_candidate": strict_candidate,
        "total_rows": len(seen_ids),
        "status_counts": status_counts,
        "data_loss_failures": data_loss_failures,
        "missing_evidence_for_passed": missing_evidence,
        "empty_artifacts": empty_artifacts,
        "source_only_evidence": source_only_evidence,
        "metadata_mismatches": metadata_mismatches,
        "missing_required_ids": missing_required_ids,
        "error_count": len(errors),
        "errors": errors,
    }


def _write_csv(path: pathlib.Path, rows: list[dict[str, str]], extra_cols: list[str] | None = None) -> None:
    fields = REQUIRED_COLS + (extra_cols or [])
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def run_self_test() -> int:
    cases = 0
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        (root / "ok.json").write_text('{"ok": true}', encoding="utf-8")
        (root / "empty.json").write_text("", encoding="utf-8")
        (root / "only_test.agni").write_text("module t;\n", encoding="utf-8")
        (root / "empty_dir").mkdir()

        def base_row(**over: str) -> dict[str, str]:
            r = {
                "Kind": "Phase",
                "ID": "T1",
                "Phase": "P00",
                "Area": "Test",
                "Acceptance criterion": "crit",
                "Status": "Passed",
                "Observed": "measured",
                "Evidence path": "ok.json",
            }
            r.update(over)
            return r

        def strict_row(**over: str) -> dict[str, str]:
            r = base_row(**over)
            r.setdefault("Studio revision", "abc1234")
            r.setdefault("Agni revision", "agni-0.19.0")
            return r

        # 1. Valid default case
        p_ok = root / "ok.csv"
        _write_csv(p_ok, [base_row()])
        assert validate_ledger(p_ok, root)["status"] == "PASS"
        cases += 1

        # 2. Empty Observed on Passed
        p_empty_obs = root / "empty_obs.csv"
        _write_csv(p_empty_obs, [base_row(Observed="")])
        res = validate_ledger(p_empty_obs, root)
        assert res["status"] == "FAIL" and any("Observed is empty" in e for e in res["errors"])
        cases += 1

        # 3. Missing evidence on Passed
        p_miss = root / "miss.csv"
        _write_csv(p_miss, [base_row(**{"Evidence path": "nope.txt"})])
        assert validate_ledger(p_miss, root)["status"] == "FAIL"
        cases += 1

        # 4. Path escape via ..
        p_esc = root / "esc.csv"
        _write_csv(p_esc, [base_row(**{"Evidence path": "../outside.txt"})])
        res = validate_ledger(p_esc, root)
        assert res["status"] == "FAIL" and any("escapes repo root" in e for e in res["errors"])
        cases += 1

        # 5. Data-loss Deferred rejected
        p_dl = root / "dl.csv"
        _write_csv(p_dl, [base_row(ID="B09", Status="Deferred", Observed="", **{"Evidence path": ""})])
        res = validate_ledger(p_dl, root)
        assert res["status"] == "FAIL" and "B09" in res["data_loss_failures"]
        cases += 1

        # 6. Data-loss Failed rejected
        p_dlf = root / "dlf.csv"
        _write_csv(p_dlf, [base_row(ID="P04.3", Status="Failed", Observed="lost")])
        res = validate_ledger(p_dlf, root)
        assert res["status"] == "FAIL" and "P04.3" in res["data_loss_failures"]
        cases += 1

        # 7. Literal '0' rejected across all non-passed statuses
        for st in sorted(NON_PASSED_NO_ZERO):
            p_z = root / f"zero_{st.replace(' ', '_')}.csv"
            _write_csv(p_z, [base_row(Status=st, Observed="0", **{"Evidence path": ""})])
            res = validate_ledger(p_z, root)
            assert res["status"] == "FAIL" and any("must not fill Observed with '0'" in e for e in res["errors"])
        cases += 1

        # 8. Duplicate ID rejected
        p_dup = root / "dup.csv"
        _write_csv(p_dup, [base_row(ID="X1"), base_row(ID="X1")])
        res = validate_ledger(p_dup, root)
        assert res["status"] == "FAIL" and any("duplicate ID" in e for e in res["errors"])
        cases += 1

        # 9. Strict candidate PASS with valid artifact, matching SHA & Agni, all IDs present
        p_strict_ok = root / "strict_ok.csv"
        _write_csv(
            p_strict_ok,
            [strict_row(ID="C1"), strict_row(ID="C2")],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(
            p_strict_ok,
            root,
            strict_candidate=True,
            expected_sha="abc1234567890abcdef",
            expected_agni="0.19.0",
            expected_ids={"C1", "C2"},
        )
        assert res["status"] == "PASS", f"unexpected strict failure: {res}"
        cases += 1

        # 10. Strict rejects 0-byte artifact
        p_empty_art = root / "strict_empty.csv"
        _write_csv(
            p_empty_art,
            [strict_row(**{"Evidence path": "empty.json"})],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(p_empty_art, root, strict_candidate=True)
        assert res["status"] == "FAIL" and "T1" in res["empty_artifacts"]
        cases += 1

        # 11. Strict rejects source-only (.agni) evidence
        p_src_only = root / "strict_src_only.csv"
        _write_csv(
            p_src_only,
            [strict_row(**{"Evidence path": "only_test.agni"})],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(p_src_only, root, strict_candidate=True)
        assert res["status"] == "FAIL" and "T1" in res["source_only_evidence"]
        cases += 1

        # 12. Strict rejects missing required candidate ID
        p_missing_id = root / "strict_missing_id.csv"
        _write_csv(
            p_missing_id,
            [strict_row(ID="C1")],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(
            p_missing_id,
            root,
            strict_candidate=True,
            expected_ids={"C1", "C2"},
        )
        assert res["status"] == "FAIL" and "C2" in res["missing_required_ids"]
        cases += 1

        # 13. Strict rejects mismatched commit SHA
        p_bad_sha = root / "strict_bad_sha.csv"
        _write_csv(
            p_bad_sha,
            [strict_row(**{"Studio revision": "deadbee"})],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(
            p_bad_sha,
            root,
            strict_candidate=True,
            expected_sha="abc1234567890",
        )
        assert res["status"] == "FAIL" and "T1" in res["metadata_mismatches"]
        cases += 1

        # 14. Strict rejects mismatched Agni version
        p_bad_agni = root / "strict_bad_agni.csv"
        _write_csv(
            p_bad_agni,
            [strict_row(**{"Agni revision": "agni-0.18.0"})],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(
            p_bad_agni,
            root,
            strict_candidate=True,
            expected_agni="0.19.0",
        )
        assert res["status"] == "FAIL" and "T1" in res["metadata_mismatches"]
        cases += 1

        # 15. Strict rejects Blocked / In progress / Failed / Deferred rows
        for dis_st in ["Blocked", "In progress", "Failed", "Deferred"]:
            p_dis = root / f"strict_{dis_st.replace(' ', '_')}.csv"
            _write_csv(
                p_dis,
                [strict_row(Status=dis_st, Observed="pending")],
                extra_cols=["Studio revision", "Agni revision"],
            )
            res = validate_ledger(p_dis, root, strict_candidate=True)
            assert res["status"] == "FAIL" and any("strict candidate gate disallows" in e for e in res["errors"])
        cases += 1

        # 16. Strict rejects empty directory as sole evidence path
        p_empty_dir = root / "strict_empty_dir.csv"
        _write_csv(
            p_empty_dir,
            [strict_row(**{"Evidence path": "empty_dir"})],
            extra_cols=["Studio revision", "Agni revision"],
        )
        res = validate_ledger(p_empty_dir, root, strict_candidate=True)
        assert res["status"] == "FAIL" and "T1" in res["source_only_evidence"]
        cases += 1

    print(json.dumps({"status": "PASS", "self_test_cases": cases}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Agni Studio acceptance ledger.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in validator self-tests.")
    parser.add_argument("--ledger", type=pathlib.Path, default=None, help="Path to ledger CSV.")
    parser.add_argument("--strict-candidate", action="store_true", help="Enable strict release-candidate gate.")
    parser.add_argument("--expected-sha", default=None, help="Expected Studio commit SHA.")
    parser.add_argument("--expected-agni", default=None, help="Expected Agni version substring (e.g. 0.19.0).")
    parser.add_argument("--expected-ids", default=None, help="Comma-separated IDs or file path listing required IDs.")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    ledger = args.ledger if args.ledger else (repo_root / "Agni-Studio-Acceptance-Ledger.csv")
    if not ledger.is_file():
        print(f"ERROR: missing ledger at {ledger}", file=sys.stderr)
        return 1
    result = validate_ledger(
        ledger,
        repo_root,
        strict_candidate=args.strict_candidate,
        expected_sha=args.expected_sha,
        expected_agni=args.expected_agni,
        expected_ids=_parse_expected_ids(args.expected_ids),
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
