# Alloy

**Alloy** is an Agni-first, multilingual native GPU IDE built in [Agni](https://agnilang.org) with **Seam 0.12.1**, **Veyl 0.12.1**, and **Rhift 0.12.1** (Direct3D 12 + DirectWrite).

![Alloy IDE — Live Type Layout & Smart Padding Optimizer](evidence/wave4/screenshots/hero_layout.png)

## Highlights

- **Native GPU Workbench (`Seam` + `Veyl 0.12.1` + `D3D12`):** Custom frameless Obsidian/Ember chrome (`#14161B` / `#1B1E24` / `#FF914D`), JetBrains Mono + Segoe UI Variable typography, native HiDPI resizing, zero-flicker `WM_SETCURSOR` OS cursors, native `WM_CHAR`/IME input on canvas surfaces, pointer-captured resizable splitters, and zero UIX recompiles during editing.
- **100% Non-Blocking Architecture:** Dedicated background worker thread for Agni LSP & external LSPs (with burst coalescing and synchronized shutdown), plus off-thread Git status/stage/commit/diff, format-on-save (`agni fmt --stdin`), and direct CLI build/run/test/lint/fix/debug tasks with live animated progress indicators.
- **Agni-Native Deep Tooling & Smart Advisor:**
  - Live **Type Layout** memory visualizer (field offsets, sizes, alignment, padding visualization) with one-click undoable **`Optimize Padding (-N B)`** struct field reordering.
  - **Agni Smart Advisor:** Ownership/move hints (`AGNI_OWN`), first-party naming convention checks (`AGNI_NAME`), and duplicate code block detection (`AGNI_DUP`).
  - Native **Veyl `.uix`** inspector, outline, and parity diagnostics.
  - Built-in **`lldb-dap`** debugging (breakpoints, call stack, variables, watches, interactive debug console).
  - 7 compiling Agni project templates in the interactive Project Wizard.
- **Multilingual Support (P0–P3):**
  - **P0 (Native / Built-in):** Agni, Veyl UIX, JSON, TOML, YAML, Markdown (with live GPU preview)
  - **P1 (Deep / Integrated):** C, C++, GLSL, HLSL, WGSL, Slang, SQL, PowerShell, Bash
  - **P2–P3 (LSP Bridge):** Python, JavaScript, TypeScript, HTML, CSS, Rust, Go, C#, Java
- **Power-User Editor & Workbench UX:** Multi-cursor/word navigation, auto-pairs & skip-over, matching brackets & same-identifier highlights, split editor, `Ctrl+K` Canvas Command Palette, `Ctrl+F`/`Ctrl+H` Find & Replace, `Ctrl+G` Go-to-Line, `F2` Rename Symbol, `Ctrl+Hover` underline + `Ctrl+Click`/`F12` Go-to-Definition, multi-line Markdown hover cards, universal right-click context menus, integrated Win32 ConPTY terminal, and live Git changes/diff/stage/commit panel.

## Requirements

- **Agni `0.19.2+`** (`agni` toolchain from [agnilang.org](https://agnilang.org))
- **Windows 10/11 (x64)** with Direct3D 12 & DirectWrite (optional `lldb-dap` for interactive debugging, `git` for VCS panel)

## Build, Run & Test

```powershell
# Fetch dependencies (veyl 0.12.1, seam 0.12.1, rhift 0.12.1)
agni fetch

# Build release binary
agni build --release

# Launch Alloy on a workspace directory
.\.agni\build\release\agni_studio.exe .

# Run root integration & UI end-to-end tests
agni test --release

# Run first-party linter
agni lint --test

# Run full D3D12 visual QA screenshot suite
pwsh -NoProfile -File bench/qa_enterprise_ide.ps1 -RequireScreenshots
```

## Architecture

Alloy is structured as a thin composition root (`src/`) over 10 focused domain packages (`packages/`):

| Package | Responsibility |
|---|---|
| `packages/workbench` | GPU canvas surfaces, editor viewport, `SingleLineInput`, tool windows, chrome, palette, `.uix` shell |
| `packages/editor_model` | Rope/piece-table `DocumentBuffer`, undo/redo transactions, UTF-8/CRLF editing, diff model |
| `packages/language` | Agni LSP client, external P1–P3 LSP bridge, tokenizers, `.uix` & Markdown analyzers, hover formatting |
| `packages/debug_inspect` | `lldb-dap` controller, Type Layout & Ownership analyzers, **Agni Smart Advisor** |
| `packages/build_test` | Build/test discovery, task runner, `agni fmt`/`fix` wrappers, 7 project templates |
| `packages/workflows` | Git status/diff/stage/commit adapter, terminal emulator, workflow controllers |
| `packages/platform` | Atomic file I/O, recovery journal, workspace trust, ConPTY, Win32 chrome/clipboard/folder picker, screenshots |
| `packages/protocol` | Typed IPC envelopes, keybinding chord dispatch, extension/companion protocol |
| `packages/refactor_pkg` | Transactional multi-file edits, toolchain/package management |
| `packages/bench_harness` | Startup, frame-time, and soak telemetry harnesses |

## License

MIT — see [LICENSE](LICENSE).
