# P02 Editor Integrations — Inventory, Audit & Adapters

Real read-only inventory against `<REPOS_ROOT>/cairn/editors` (commit `db5597e7ce8def42900dcbe646d6a95952486313`, `agni 0.18.0`, VS Code `1.147.0`, Zed `1.33.0`). Neither `cairn` nor its editor trees are mutated.

## Existing Baseline Results (Executed Read-Only)
| Client | Version | Check Run | Result |
|---|---|---|---|
| VS Code (`cairn/editors/vscode`) | `0.4.1` | `node test/check-grammar.mjs` | PASS (`85 files, 3304 lines, 0 problems`) |
| VS Code (`cairn/editors/vscode`) | `0.4.1` | `node --no-warnings test/check-runnables.mjs` | PASS (`check-runnables: ok`) |
| VS Code (`cairn/editors/vscode`) | `0.4.1` | `vscode-tmgrammar-test -g syntaxes/agni.tmLanguage.json "test/scopes/*.agni"` | PASS (17/17 scope files) |
| Zed (`cairn/editors/zed`) | `0.4.1` | `python scripts/check_zed_grammar_pin.py` | PASS (`5 query files match pinned grammar 1e035764fe`) |
| Tree-sitter (`cairn/editors/tree-sitter-agni`) | pinned `1e035764fe3421b82285352207be448cdf438304` | Grammar pin verification | PASS |

## Gaps Identified (Honest Baseline)
1. **Exact test selection missing (`agni 0.18.0`):** `agni test [FILTER]` currently performs substring matching (`open` matches `open_slow`). No opaque `--exact-id` selector exists in `agni 0.18.0` yet (tracked for P01.4).
2. **VS Code `0.4.1` lacks TestController & explanation action:** `src/extension.ts` exposes whole-project `agni.run` / `agni.test` lenses (`Run` / `Test`), with no discovered test tree, no exact Run/Rerun by stable ID, no legacy-scope label, and no diagnostic explanation action.
3. **Zed `0.4.1` unlabelled substring filter:** `languages/agni/tasks.json` runs `agni test $ZED_CUSTOM_agni_test_name` without disclosing that the filter is a legacy substring group match.
4. **Debugger locally blocked:** `C:\Program Files\LLVM\bin\lldb-dap.exe` is off `PATH` and crashes on `--version` due to missing `python3.dll` (`0x7E`).

## P02 Adapter Artifacts in This Directory
- `vscode/adapter.mjs`: Pure, dependency-free P02 adapter implementing stable-ID test discovery reconciliation, exact-vs-legacy scope labeling, restricted-mode gating, crash/missing-binary no-restart-loop state machine, single-process context dedup, and diagnostic explanation payloads.
- `vscode/test_adapter.mjs`: Unit tests + 1,000-response cached client processing benchmark (asserts `<15 ms` p95/max).
- `zed/tasks_p02.json`: Proposed Zed task definitions labeling legacy substring filters honestly and exposing exact-ID CLI template gated on capability.
- `zed/adapter_check.py`: Read-only audit + schema/grammar-pin validator + client task processing benchmark (`<15 ms`).
- `p02_shared_workflows.json` & `run_p02_workflows.mjs`: 25 shared fixture workflows executed across both VS Code and Zed adapters, explicitly recording host limitations where Zed lacks native TestController APIs.
