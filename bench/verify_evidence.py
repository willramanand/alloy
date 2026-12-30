"""Machine validator for Agni-Studio-Acceptance-Ledger.csv (§6.7).

Checks:
1. All required columns exist and every row has a unique non-empty ID.
2. Every status is one of the documented §6.7 values.
3. Every `Passed` row has a non-empty `Observed` cell AND existing repo-contained evidence path(s).
4. Evidence paths cannot escape `repo_root` (`..` / absolute paths outside root rejected).
5. `Failed` or `Deferred` on data-loss rows (`B09`, `P04.3`, `P08.3`) is a blocking error.
6. Missing/unverified rows (`Not started`, `Blocked`, `In progress`, `Inconclusive`, `Deferred`)
   may not fill `Observed` with literal `'0'`.
"""
from __future__ import annotations

import csv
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


def validate_ledger(ledger: pathlib.Path, repo_root: pathlib.Path) -> dict:
    root_resolved = repo_root.resolve()
    errors: list[str] = []
    seen_ids: set[str] = set()
    status_counts: dict[str, int] = {}
    data_loss_failures: list[str] = []
    missing_evidence: list[str] = []

    with ledger.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = set(reader.fieldnames or [])
        missing_cols = sorted(set(REQUIRED_COLS) - cols)
        if missing_cols:
            return {
                "status": "FAIL",
                "ledger": str(ledger.name),
                "total_rows": 0,
                "status_counts": {},
                "data_loss_failures": [],
                "missing_evidence_for_passed": [],
                "error_count": 1,
                "errors": [f"missing CSV columns: {missing_cols}"],
            }

        for row_num, row in enumerate(reader, start=2):
            rid = (row.get("ID") or "").strip()
            status = (row.get("Status") or "").strip()
            observed = (row.get("Observed") or "").strip()
            ev_path = (row.get("Evidence path") or "").strip()

            if not rid:
                errors.append(f"row {row_num}: empty ID")
                continue
            if rid in seen_ids:
                errors.append(f"row {row_num}: duplicate ID {rid}")
            seen_ids.add(rid)

            if status not in VALID_STATUSES:
                errors.append(f"{rid}: invalid status '{status}'")
            status_counts[status] = status_counts.get(status, 0) + 1

            if status == "Passed":
                if not observed:
                    errors.append(f"{rid}: status=Passed but Observed is empty")
                if not ev_path:
                    missing_evidence.append(rid)
                    errors.append(f"{rid}: status=Passed but Evidence path is empty")
                else:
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

            if status in {"Failed", "Deferred"} and rid in DATA_LOSS_IDS:
                data_loss_failures.append(rid)
                errors.append(f"{rid}: BLOCKING data-loss gate status={status}")

            if status in NON_PASSED_NO_ZERO and observed == "0":
                errors.append(f"{rid}: status={status} must not fill Observed with '0'")

    return {
        "status": "PASS" if not errors else "FAIL",
        "ledger": str(ledger.name),
        "total_rows": len(seen_ids),
        "status_counts": status_counts,
        "data_loss_failures": data_loss_failures,
        "missing_evidence_for_passed": missing_evidence,
        "error_count": len(errors),
        "errors": errors,
    }


def _write_csv(path: pathlib.Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=REQUIRED_COLS)
        w.writeheader()
        w.writerows(rows)


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        (root / "ok.txt").write_text("ok", encoding="utf-8")

        def base_row(**over: str) -> dict[str, str]:
            r = {
                "Kind": "Phase",
                "ID": "T1",
                "Phase": "P00",
                "Area": "Test",
                "Acceptance criterion": "crit",
                "Status": "Passed",
                "Observed": "measured",
                "Evidence path": "ok.txt",
            }
            r.update(over)
            return r

        # Valid case
        p_ok = root / "ok.csv"
        _write_csv(p_ok, [base_row()])
        assert validate_ledger(p_ok, root)["status"] == "PASS"

        # Empty Observed on Passed
        p_empty_obs = root / "empty_obs.csv"
        _write_csv(p_empty_obs, [base_row(Observed="")])
        res = validate_ledger(p_empty_obs, root)
        assert res["status"] == "FAIL" and any("Observed is empty" in e for e in res["errors"])

        # Missing evidence on Passed
        p_miss = root / "miss.csv"
        _write_csv(p_miss, [base_row(**{"Evidence path": "nope.txt"})])
        assert validate_ledger(p_miss, root)["status"] == "FAIL"

        # Path escape via ..
        p_esc = root / "esc.csv"
        _write_csv(p_esc, [base_row(**{"Evidence path": "../outside.txt"})])
        res = validate_ledger(p_esc, root)
        assert res["status"] == "FAIL" and any("escapes repo root" in e for e in res["errors"])

        # Data-loss Deferred rejected
        p_dl = root / "dl.csv"
        _write_csv(p_dl, [base_row(ID="B09", Status="Deferred", Observed="", **{"Evidence path": ""})])
        res = validate_ledger(p_dl, root)
        assert res["status"] == "FAIL" and "B09" in res["data_loss_failures"]

        # Data-loss Failed rejected
        p_dlf = root / "dlf.csv"
        _write_csv(p_dlf, [base_row(ID="P04.3", Status="Failed", Observed="lost")])
        res = validate_ledger(p_dlf, root)
        assert res["status"] == "FAIL" and "P04.3" in res["data_loss_failures"]

        # Literal '0' rejected across all non-passed statuses
        for st in sorted(NON_PASSED_NO_ZERO):
            p_z = root / f"zero_{st.replace(' ', '_')}.csv"
            _write_csv(p_z, [base_row(Status=st, Observed="0", **{"Evidence path": ""})])
            res = validate_ledger(p_z, root)
            assert res["status"] == "FAIL" and any("must not fill Observed with '0'" in e for e in res["errors"])

        # Duplicate ID rejected
        p_dup = root / "dup.csv"
        _write_csv(p_dup, [base_row(ID="X1"), base_row(ID="X1")])
        res = validate_ledger(p_dup, root)
        assert res["status"] == "FAIL" and any("duplicate ID" in e for e in res["errors"])

    print(json.dumps({"status": "PASS", "self_test_cases": 11}))
    return 0


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        return run_self_test()
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    ledger = repo_root / "Agni-Studio-Acceptance-Ledger.csv"
    if not ledger.is_file():
        print(f"ERROR: missing ledger at {ledger}", file=sys.stderr)
        return 1
    result = validate_ledger(ledger, repo_root)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
