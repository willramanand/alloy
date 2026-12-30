# ADR-001: Agni Studio Stack, Ownership Boundaries, and Baseline

- **Status:** Accepted (P00 Baseline)
- **Date:** 2026-12-29
- **Toolchain Baseline:** `agni 0.18.0` (LLVM 23.1.6)
- **UI/Graphics Registry Baseline:** `seam 0.11.0`, `veyl 0.11.0`, `rhift 0.11.0`, `rhift_d3d12 0.11.0`, `loom 0.11.0`, `validate 0.11.0` (resolved via `agni.lock`)

## Context

Agni Studio is a native IDE built in Agni over Seam, Veyl, and Rhift. P00 requires explicit, durable decisions on host layering, document ownership, compiler service ownership, OS support, package resolution, and first release scope before native editor implementation proceeds.

## Decisions

### 1. Host Layering
- **UI shell & frame loop:** `seam 0.11.0` owns the native window, presentation loop, input routing, and root stability.
- **Text surface & controls:** `veyl 0.11.0` is the default starting surface (see §1.1 of the architecture spec). Any replacement or caching layer (Candidates B/C/D below) must be justified by measured traces on fixture `T` and `XL`.
- **Rendering backend:** `rhift 0.11.0` with `rhift_d3d12 0.11.0` on Windows.
- **Domain packages:** Workspace split into cohesive logical packages under `packages/` (`editor_model`, `workbench`, `platform`, `protocol`, `language`, `build_test`, `debug_inspect`, `refactor_pkg`, `workflows`, `bench_harness`) to isolate tests and avoid per-widget packages.

### 2. Document Ownership
- Single authoritative owner per open buffer (`studio_editor_model`). Multiple views/splits share the immutable snapshot + revision counter while keeping carets, selections, scroll offsets, and composition state local per view.
- Edits commit monotonically by `input_rev`. Stale asynchronous replies (LSP hover, completion, diagnostics, borrow traces) are rejected if their context fingerprint or `input_rev` does not match the live buffer.
- Crash recovery writes to an explicit recovery journal; disk source files are never implicitly overwritten.
- Text coordinates validate scalar/grapheme boundaries (e.g., in `a😀b\r\n`, before `b` is byte 5 / UTF-16 col 3 / grapheme 2; next line is byte 8).

### 3. Compiler Service Ownership
- One unified `agni` executable serves CLI (`agni check|build|test|run`), LSP (`agni lsp` over stdio), and capability discovery (`agni capabilities --format json`).
- Studio does **not** embed C++ compiler ASTs or allocator ABIs. All semantic operations flow through versioned public protocol interfaces (stdio LSP/JSON-RPC).
- No extra language server process is spawned for the same project context fingerprint; no per-keystroke CLI spawning is permitted.
- **Baseline gap recorded (P00.2/P01.4):** `agni 0.18.0 test` currently supports substring filtering (`agni test [FILTER]`), `--list`, `--exclude`, `--tag`, `--failed`, `--affected`, `--timings`, and `--profile-tests`, but does not yet expose an opaque `--exact-id` selector. Legacy editor actions must explicitly label substring matches as group filters until exact selection lands in P01.

### 4. OS & Debugger Support Matrix
| Target | Backend | Local Verification Status | Gate Status |
|---|---|---|---|
| `windows-x64` | Win32 + D3D12 (`rhift_d3d12 0.11.0`) | Verified locally (RTX 5090, Win11 Build 26300, 3440×1440 @ 174 Hz + Virtual Display 2880×1920 @ 60 Hz) | Active primary |
| `linux-x64` | Wayland / XCB + Vulkan | **Lab-required** (no Linux native execution host locally; Agni 0.18.0 reports `codegen_only`) | Tracked / Unverified |
| `macos-arm64` / `macos-x64` | Metal | Out of Wave 1 local scope (`codegen_only`) | Deferred |
| `lldb-dap.exe` | LLVM `C:\Program Files\LLVM\bin\lldb-dap.exe` | **Present but broken locally:** not on `PATH` and exits on `--version` due to missing `python3.dll` (`0x7E`) | Blocked for P07 until Python runtime bundled/configured |

### 5. Package Mechanism Evaluation
- **Accepted:** Registry pins (`seam`, `veyl`, `rhift`, `rhift_d3d12`, `loom` at `0.11.0`) locked in `agni.lock` (`format_version = 4`) for reproducible builds; workspace path dependencies (`packages/*`) for co-developed Studio crates.
- **Rejected:** Copying/vendoring compiler C++ internals into Studio; unpinned floating git dependencies; installing duplicate toolchains inside editor extensions.

### 6. First Release Scope
- Release-defining journeys stay anchored to real consumer inputs (R: `kiln`, `pageweir`, `vortex-game`, read-only pinned revisions in `bench/baseline_manifest.json`).
- Optional features (AI integration P13, third-party extensions P14, companion languages P15) must remain cleanly disableable within budget B11 (`≤2%` warm launch, `≤5 MiB` settled memory).
- Source text capture is **disabled by default** in telemetry and benchmark event recorders (`P00.3`).

### 7. First Decision Record (Candidate Comparison Table — P00 Template)
All measurements must come from the same executable configuration, fonts, hardware, and fixture trace (`T` / `XL`). Populate after P03 native surface proof.

| Candidate | Compare | Keep if | Measured Status |
|---|---|---|---|
| A — stock Veyl | Existing piece table, line lookup, canvas, stable Seam root | All applicable budgets pass and grouped history is clean | Pending P03 |
| B — incremental indexes | A + reusable line metadata, adjacent insert coalescing, batched edits | Reduces fragmented-edit tail latency without unbounded memory | Pending P03 |
| C — indexed pieces | B + balanced subtree metrics and bounded snapshots | B misses due to piece traversal/snapshot cost and C passes correctness | Pending P03 |
| D — cached text surface | Best passing storage + retained shaped runs through Veyl | Paint/shaping dominates; caching cuts missed frames keeping IME/a11y exact | Pending P03 |

## Consequences
- Every downstream phase references `bench/baseline_manifest.json` and deterministic seed-`1729` fixtures from `studio_bench_harness`.
- Any budget, OS target, or toolchain change requires a dated ADR amendment recording before/after measurements.
