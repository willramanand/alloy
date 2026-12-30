# ADR-003: Release Packaging, Safe-Start Mode, Migration, and Rollback (`§6.5`)

- **Status:** Accepted (Wave 2 — Packaging & Support Baseline)
- **Date:** 2026-12-29
- **Release Manifest:** `bench/release_manifest.json`
- **Source Commit:** `8fab611b0efe1a036cbfc1f26e4ab07af4fa369a`

## 1. Build Manifest & Redistribution Rules
- Every release candidate publishes `bench/release_manifest.json` pinning exact git revisions (`agni-studio`, read-only consumer baselines `kiln`, `pageweir`, `vortex-game`), compiler (`agni 0.18.0` / LLVM `23.1.6`), registry packages (`seam`, `veyl`, `rhift`, `rhift_d3d12`, `loom`, `validate` at `0.11.0`), fonts, TextMate/Tree-sitter grammars, and debugger adapter status.
- **Confirmed rights / exclusions:** Only first-party Studio code and MIT/Apache/BSD third-party dependencies with notices are bundled. No private consumer repo data (`R`) or raw source telemetry is included.
- **Optional tools:** `agni` toolchain and `lldb-dap.exe` remain independently discoverable; Studio launches cleanly in syntax-only mode when no compiler is installed.

## 2. Target & Packaging Matrix
| Platform | Package Format | Clean-Machine Verification | Status |
|---|---|---|---|
| `windows-x64` | Local relocatable directory / installer candidate (`agni_studio.exe` + notices + manifest) | Win32 D3D12 + DirectWrite verified locally (Win11 26300, RTX 5090) | Active primary |
| `linux-x64` | Relocatable tarball / AppImage (Wayland/XCB + Vulkan) | **Lab-required** (`agni 0.18.0` on Windows host is `codegen_only`) | Unverified / Lab-required |
| `macos-arm64` / `macos-x64` | Deferred | Out of current scope (`codegen_only`) | Deferred |
| `lldb-dap.exe` (Windows) | Optional external LLVM tool | Present at `C:/Program Files/LLVM/bin/lldb-dap.exe`; requires Python 3.13 DLL directory on child `PATH` (handled by `studio_debug_inspect::qualify`) | Qualified w/ runtime discovery note |

## 3. Safe-Start Mode
Launching Studio with `--safe-start` (or selecting safe recovery after crash) enforces:
- Default workbench layout (no restored custom splits or auto-run tasks).
- Optional AI (`P13`), executable extensions (`P14`), and companion servers (`P15`) disabled.
- Zero automatic project process execution on open.
- Explicit recovery picker displaying unsaved recovery journal entries with timestamp and original path (disk files are never implicitly overwritten).

## 4. Updates, Migration, and Rollback Procedure
1. **Stage side-by-side:** Never overwrite the running binary in place. Extract new release to a versioned sibling directory and verify cryptographic signature/SHA-256 digest before cutover.
2. **Backup before migration:** Copy preferences and recovery journal metadata to a timestamped backup directory before migrating schema versions.
3. **Never downgrade a newer recovery journal in place:** If an older binary encounters a newer journal format version, open read-only and prompt the user to export unsaved buffers or upgrade.
4. **Rollback procedure:**
   - Stop Studio and verify no orphaned `agni lsp` / `lldb-dap` child processes remain.
   - Repoint launcher shortcut/symlink to the previous known-good versioned directory (retained until explicit uninstall).
   - Restore pre-migration preferences backup only if schema incompatibility is reported; project source files and user edits remain untouched.
5. **Local troubleshooting bundle:** Opt-in export showing full bundle contents before save (`version`, `capabilities`, redacted failure codes, timing counters — zero source capture by default).
