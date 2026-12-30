"""Read-only P02 audit & validation for Zed extension integration."""
import json
import math
import pathlib
import subprocess
import sys
import time

CAIRN_ZED = pathlib.Path(r"C:\repos\cairn\editors\zed")
PIN_CHECK = pathlib.Path(r"C:\repos\cairn\scripts\check_zed_grammar_pin.py")
TASKS_P02 = pathlib.Path(__file__).with_name("tasks_p02.json")


def nearest_rank(values: list[float], pct: int) -> float:
    rank = max(1, min(len(values), math.ceil((pct / 100.0) * len(values))))
    return values[rank - 1]


def main() -> int:
    # 1. Inspect real cairn/editors/zed files (read-only).
    ext_toml = (CAIRN_ZED / "extension.toml").read_text(encoding="utf-8")
    assert 'id = "agni"' in ext_toml
    assert 'version = "0.4.1"' in ext_toml
    orig_tasks = json.loads((CAIRN_ZED / "languages" / "agni" / "tasks.json").read_text(encoding="utf-8"))
    orig_substring_unlabelled = any(
        t.get("args") == ["test", "$ZED_CUSTOM_agni_test_name"]
        and "legacy" not in t.get("label", "").lower()
        for t in orig_tasks
    )

    # 2. Validate pinned grammar matches tree-sitter-agni.
    pin_proc = subprocess.run([sys.executable, str(PIN_CHECK)], capture_output=True, text=True, check=False)
    assert pin_proc.returncode == 0, f"grammar pin check failed: {pin_proc.stdout} {pin_proc.stderr}"

    # 3. Validate P02 task definitions honestly label legacy substring scope and gate exact-id.
    p02_tasks = json.loads(TASKS_P02.read_text(encoding="utf-8"))
    legacy_tasks = [t for t in p02_tasks if t.get("scope") == "legacy_substring_group"]
    exact_tasks = [t for t in p02_tasks if t.get("scope") == "exact_id"]
    explain_tasks = [t for t in p02_tasks if t.get("scope") == "diagnostic_explain"]
    assert len(legacy_tasks) == 1 and "legacy substring" in legacy_tasks[0]["label"].lower()
    assert len(exact_tasks) == 1 and exact_tasks[0].get("requires_capability") == "test_discovery_exact_v1"
    assert len(explain_tasks) == 1

    # 4. Measure task template instantiation latency (<15 ms budget, P02.3).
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
        "cairn_zed_version": "0.4.1",
        "grammar_pin_output": pin_proc.stdout.strip(),
        "baseline_unlabelled_substring_gap_confirmed": orig_substring_unlabelled,
        "client_processing_ms": stats,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
