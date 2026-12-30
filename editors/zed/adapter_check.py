"""Read-only P02 audit & validation for Zed extension integration."""
import json
import math
import os
import pathlib
import subprocess
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
CAIRN_DIR = pathlib.Path(os.environ.get("CAIRN_DIR", str(REPO_ROOT.parent / "cairn")))
CAIRN_ZED = CAIRN_DIR / "editors" / "zed"
PIN_CHECK = CAIRN_DIR / "scripts" / "check_zed_grammar_pin.py"
TASKS_P02 = pathlib.Path(__file__).with_name("tasks_p02.json")


def nearest_rank(values: list[float], pct: int) -> float:
    rank = max(1, min(len(values), math.ceil((pct / 100.0) * len(values))))
    return values[rank - 1]


def main() -> int:
    # 1. Optionally inspect real cairn/editors/zed files & grammar pin (read-only) if present.
    cairn_zed_audit = "skipped_optional_external"
    cairn_zed_version = "unavailable_optional_external"
    pin_output = ""
    orig_substring_unlabelled = None
    ext_toml_path = CAIRN_ZED / "extension.toml"
    if ext_toml_path.is_file() and PIN_CHECK.is_file():
        ext_toml = ext_toml_path.read_text(encoding="utf-8")
        assert 'id = "agni"' in ext_toml
        assert 'version = "0.4.1"' in ext_toml
        cairn_zed_version = "0.4.1"
        orig_tasks = json.loads((CAIRN_ZED / "languages" / "agni" / "tasks.json").read_text(encoding="utf-8"))
        orig_substring_unlabelled = any(
            t.get("args") == ["test", "$ZED_CUSTOM_agni_test_name"]
            and "legacy" not in t.get("label", "").lower()
            for t in orig_tasks
        )
        pin_proc = subprocess.run([sys.executable, str(PIN_CHECK)], capture_output=True, text=True, check=False)
        assert pin_proc.returncode == 0, f"grammar pin check failed: {pin_proc.stdout} {pin_proc.stderr}"
        pin_output = pin_proc.stdout.strip()
        cairn_zed_audit = "PASS"

    # 2. Validate P02 task definitions honestly label legacy substring scope and gate exact-id.
    p02_tasks = json.loads(TASKS_P02.read_text(encoding="utf-8"))
    legacy_tasks = [t for t in p02_tasks if t.get("scope") == "legacy_substring_group"]
    exact_tasks = [t for t in p02_tasks if t.get("scope") == "exact_id"]
    explain_tasks = [t for t in p02_tasks if t.get("scope") == "diagnostic_explain"]
    assert len(legacy_tasks) == 1 and "legacy substring" in legacy_tasks[0]["label"].lower()
    assert len(exact_tasks) == 1 and exact_tasks[0].get("requires_capability") == "test_discovery_exact_v1"
    assert len(explain_tasks) == 1

    # 3. Measure task template instantiation latency (<15 ms budget, P02.3).
    samples_ms: list[float] = []
    for i in range(1000):
        t0 = time.perf_counter_ns()
        resolved = [
            {
                "label": t["label"].replace("$ZED_CUSTOM_agni_test_name", f"open_{i}").replace("$ZED_CUSTOM_agni_test_id", f"id_{i}"),
                "args": [a.replace("$ZED_CUSTOM_agni_test_name", f"open_{i}").replace("$ZED_CUSTOM_agni_test_id", f"id_{i}") for a in t["args"]],
            }
            for t in p02_tasks
        ]
        dt_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        assert len(resolved) == 5
        samples_ms.append(dt_ms)

    samples_ms.sort()
    stats = {
        "count": len(samples_ms),
        "median_ms": round(nearest_rank(samples_ms, 50), 4),
        "p95_ms": round(nearest_rank(samples_ms, 95), 4),
        "p99_ms": round(nearest_rank(samples_ms, 99), 4),
        "max_ms": round(samples_ms[-1], 4),
    }
    assert stats["p95_ms"] < 15.0, f"Zed task processing p95 >= 15ms: {stats['p95_ms']}"

    print(json.dumps({
        "status": "PASS",
        "suite": "zed_adapter",
        "cairn_zed_audit": cairn_zed_audit,
        "cairn_zed_version": cairn_zed_version,
        "grammar_pin_output": pin_output,
        "baseline_unlabelled_substring_gap_confirmed": orig_substring_unlabelled,
        "client_processing_ms": stats,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
