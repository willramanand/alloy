# ADR-002: Veyl Surface, Text Storage Architecture, Accessibility, and GPU Recovery (`P03.4`)

- **Status:** Accepted (Wave 2 — P03.4 Decision Record)
- **Date:** 2026-12-29
- **Studio Baseline:** `8fab611`
- **Toolchain & Packages:** `agni 0.18.0` (LLVM 23.1.6), `seam 0.11.0`, `veyl 0.11.0`, `rhift 0.11.0`, `rhift_d3d12 0.11.0`, `loom 0.11.0`
- **Reference Host:** Intel Core i9-13900K (24C/32T), 64 GiB RAM, Windows 11 Pro 26300, NVIDIA GeForce RTX 5090 (driver `32.0.16.2114`, 3440×1440 @ 174 Hz)

## Decision Summary

1. **Text storage:** Adopt **Candidate C** (`studio_editor_model::StudioDocument`, AVL indexed piece tree with 2 KiB `orig` checkpoints, 4 KiB capped `add` chunking/coalescing, and O(log P + log C + stride) `sub_utf16` indexing).
2. **Rendering & shaping surface:** Adopt **Candidate D** layered on **Candidate C** inside `studio_workbench` (`CachedShapedLine` retaining `ShapedLine`/`ShapedGlyph` cluster runs through `veyl::DirectWriteBackend` on native Win32 D3D12, `MockTextBackend` headless-only).
3. **Seam UI loop:** Mount a single stable `seam::SeamApp` root and canvas `NodeId` with diffed `@state` shadow synchronization (`<=3` patches per keystroke vs 25). Zero edit-triggered UIX recompiles over 10,000 typing/scroll actions.
4. **Accessibility:** Expose semantic tree snapshots, keyboard navigation, hit-testing, and `preferred_visual_col` mapped from shaped cluster metrics (never raw byte offsets).
5. **GPU / surface-lost recovery:** On device/surface loss, rebind canvas handles by monotonic generation while retaining `StudioDocument` state, dirty revisions, and recovery journal ownership (zero silent loss or implicit overwrite).

## Candidate Comparison Table (Measured on Identical Host & Fixture `T`)

Source traces: Lane 1 `packages/editor_model/tests/bench_t_fixture.agni` (`--release`, `#62`) and Lane 2 `packages/workbench/tests/workbench_test.agni` (`#69`).

| Candidate | Architecture | Measured Evidence | Verdict |
|---|---|---|---|
| **A — stock Veyl** | Existing `veyl::TextDocument` piece table, linear line lookup, default canvas | 500 dispersed edits + line lookups on Fixture `T`: stock `veyl::TextDocument` **`17 ms`** vs `StudioDocument` **`3 ms`** (~5.7× slower; unindexed UTF-16 lookup degrades on 1 MiB single line) | **Rejected** as primary storage (retained for compatibility tests) |
| **B — incremental checkpoints** | Stock piece table + reusable line metadata + insert coalescing | Eliminates repeated full-buffer scans, but unbounded `add` pieces degrade split/lookup after heavy fragmentation (`18,530` pieces on Fixture `T`) | **Superseded** by C (missing balanced subtree bounds) |
| **C — AVL indexed piece tree** | Balanced AVL piece tree (`h=17`), 2 KiB `orig` checkpoints, 4 KiB capped `add` chunks, `sub_utf16` subtree sums | Fixture `T` (100k lines, 20k edits w/ anchors): `pieces=18530`, `h=17`, `d0=2790`, `d4=13507`, `d9=18530`; **`d9` commit `p95=3 µs`, `p99=3 µs`, lookup `p95=2 µs`**; pooled commit **`p50=2 µs`, `p95=7 µs`, `p99=10 µs`** (B08 `<1000 µs` / `<4000 µs`); pooled lookup **`p50=1 µs`, `p95=4 µs`, `p99=7 µs`** (B08 `<100 µs`); 1 MiB unbroken line UTF-16 roundtrip **`<100 µs`**; 100×1,000 differential oracle fuzz ops PASS | **KEEP (Storage)** |
| **D — cached shaped text surface** | Candidate C + retained `ShapedLine`/`ShapedGlyph` runs via `veyl::DirectWriteBackend` + stable Seam root | 10,000 typing/scroll actions: **`uix_recompiles=0`** (detector verified `1` on real `hot_reload_shell`), unchanged root+canvas `NodeId`, **`full_doc_serializations=0`**, **`missed_inputs=0`**, `<=3` `@state` patches/keystroke, 1 MiB line windowed `<=4 KiB` scalar-aligned, `NATIVE_WIN32_D3D12_PROBE: OK (DirectWrite)` | **KEEP (Surface)** |

## Honest Platform Limitations
- **Verified locally:** Win32 + D3D12 + DirectWrite (`windows-x64`).
- **Lab-required (unverified locally):** Linux Wayland/Vulkan and XCB/Vulkan (`agni 0.18.0` reports `codegen_only` on Windows host). Headless success never qualifies a native Linux rendering path.

## Rollback / Amendment Trigger
If Wave 2/3 live interactive traces reveal `B03` frame misses (`>8.33 ms` at 120 Hz) attributable to shaping cache invalidation or GPU upload, reopen Candidate D with frame-capture evidence before altering storage.
