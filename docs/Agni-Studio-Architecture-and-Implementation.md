# Agni Studio
## Native IDE architecture and implementation handoff

**Edition 1 · 29 December 2026 · Proposed engineering baseline**  
**Audience** — implementation agent, Agni compiler and packages maintainers, performance reviewers and release owners  
**Scope** — phases 0 through 15, Windows x64 and Linux x64 first

**Decision.** Build Studio in Agni. Use Seam for desktop application services, Veyl for the UI and editor surface, and Rhift through Veyl for rendering. Keep language behavior in the selected Agni toolchain. Start with the existing Veyl piece table. Qualify it under sustained editing before adding a new data structure. The first useful demonstration is opening a real Agni file, typing during analysis, inspecting a borrow, fixing a diagnostic, running exactly one test and recovering the document after a forced restart.

This is a design assignment. Source inspection established the starting points below. There are no measured Studio results, completed phases or promised delivery dates. All new identifiers, interfaces, limits and budgets are proposals unless identified as observed. Agni-Studio-Acceptance-Ledger.csv is the acceptance register. It includes 64 phase checks and 11 product budgets. Keep evidence with the implementation revision.

## Start here — instructions for the implementation agent

1. Read this document through the release criteria. Inventory existing work before creating packages. Preserve unrelated local edits. Follow the current repository instructions, Agni specification, approved API standard and formatter. Record any changed assumptions against the inspected revisions.
2. Begin at P00. Work in dependency order. Implement the smallest working end-to-end increment for each phase, then close every listed requirement for that phase. A prototype can unblock investigation but cannot pass a production gate. Do not replace missing behavior with simulated success.
3. Put Studio product code in the dedicated Studio checkout. Keep shared changes narrow and separately reviewable. If the assignment only grants Studio write access, supply a tested adapter or a proposed upstream patch with a reproducer and mark the dependent gate blocked. Never edit consumer projects for a benchmark. Do not publish, push, install globally or change the user's selected toolchain as a side effect of this brief.
4. For each increment, first add a failing scenario or repeatable baseline. Record exact tool versions, commands, inputs, output, evidence paths and observed numbers. Run the relevant package, platform and consumer checks. Update the acceptance register, architecture notes, known limitations and rollback instructions in the same change.
5. Carry on with independent work when a dependency is missing. Never mark a platform, an accessibility check, an externally hosted feature or a performance result passed without evidence. Report lab-only tasks explicitly. Do not try to finish all sixteen phases in one patch.
6. If one assumption fails, isolate the failure. A slow buffer calls for a buffer change. A missing composition event calls for an input bridge. Neither justifies replacing the entire desktop stack. Benchmark alternatives against the same traces.

### Navigation

| Section | Purpose |
|---|---|
| [1. Evidence and scope](#evidence) | What exists, what is proposed and where to inspect |
| [2. Architecture](#architecture) | Dependency boundaries, protocols, data ownership and failure handling |
| [3. Product design](#product) | Interaction, views, accessibility and workflow |
| [4. Measurement](#measurement) | Reproducible workloads, budgets and release policy |
| [5. Delivery plan](#delivery) | Sixteen implementation phases with acceptance IDs |
| [6. Verification](#verification) | CI, recovery, compatibility, packaging and review |
| [7. Reference material](#references) | Source links, standards and final handoff |

<a id="evidence"></a>

## 1. Evidence and scope

### 1.1 Why Veyl is the default

Veyl already supplies a native retained scene, text infrastructure, controls, input behavior, accessibility adapters and a renderer. Seam adds application coordination. The reason to prototype is to measure interaction between those layers during editor workloads. Building separate window, layout, widget, font and graphics stacks would consume time needed for language tooling and create two UI ecosystems to maintain.

| Inspected baseline | What the implementation can start with | What remains to prove |
|---|---|---|
| [Agni db5597e](https://github.com/willramanand/agni/tree/db5597e7ce8def42900dcbe646d6a95952486313) | CLI, LSP, structured check/build/test results, agent queries, editor grammars, VS Code and Zed clients | Behavior of the installed compiler, tests selected by exact ID, debug data fidelity and costs on consumer workspaces |
| [Agni Packages 7bcf01d](https://github.com/willramanand/agni-packages/tree/7bcf01d948e0f6c06478d4cbf68f08c518b99562) | Seam and Veyl manifests at 0.11.0, Rhift integration, native samples | Version compatibility as a combined Studio build, deployment, frame pacing, long sessions and assistive technology behavior |

**Read these files before designing replacements.** Paths in the first six rows are relative to `agni-packages/packages/`. The rest are relative to `agni/`.

| File | Observed behavior and consequence |
|---|---|
| `seam/src/app.agni`, `seam/src/host.agni` | `SeamApp.host` is public. `SeamHost` exposes `scene_mut`, `mark_needs_paint`, frame operations and idle waiting. A dirty generated shell can call `hot_reload_uix` in `step_frame`. Keep document edits off that path. Read the actual order of event processing, command dispatch, paint and shutdown. |
| `seam/src/commands.agni`, `seam/src/tasks.agni`, `seam/examples/notes_app/src/main.agni` | Reuse commands, settings, task cancellation and headless smoke patterns. The app has bounded event and completion buffers and exposes dropped counters. Add a lossless path for terminal job results. |
| `veyl/src/text/document.agni` | `TextDocument` stores bytes in a piece table with individual undo records. Raw edits construct a next piece list. Line lookup can scan a piece and slicing can skip invalid fragments. The 100,000-line test exercises a middle edit. Sustained fragmented editing, range safety and grouped edits need additional tests. |
| `veyl/src/text/backend.agni`, `veyl/src/render/canvas.agni`, `veyl/examples/samples/node_graph/src/main.agni` | Text shaping, glyph resources, canvas drawing and clips exist. `CanvasDrawList.text_ex` copies each supplied run into a text arena. Measure text copied and shaped during scroll. A headless node graph is a starting sample for interaction. |
| `veyl/src/behavior/text_input.agni`, `veyl/docs/guides/controls-and-accessibility.md` | Reuse input conventions, composition, clipboard and native bridges. The guide records automated bridge checks and pending human screen-reader qualification. A custom code surface needs its own text, range and selection behavior. |
| `veyl/docs/guides/host-integration.md`, `rhift/README.md` | Direct Agni embedding is available. Windows uses Win32 with D3D12 or Vulkan, Linux uses XCB or Wayland with Vulkan. Mock text and Null rendering cannot qualify a GPU or real font stack. |
| `src/lsp/Server.cpp`, `src/lsp/Documents.cpp`, `src/lsp/Bounds.hpp` | Incremental sync, UTF-8 negotiation with UTF-16 fallback, references, rename, hints, hierarchy, formatting and actions exist. `agni/stats` and `agni/dumpAnalysis` are diagnostic hooks. Treat their payloads as internal unless explicitly stabilized. |
| `editors/vscode/README.md`, `editors/zed/README.md`, `editors/tree-sitter-agni/` | Preserve existing front ends. VS Code already supports move and borrow hints and occurrence highlighting. Zed uses the existing grammar. |
| `docs/manual/02-toolchain.md`, `docs/agents/agni-for-agents.md` | `agni context`, `api`, `search`, `guide`, `examples`, `explain`, `capabilities` and project commands are starting points. Inspect each command's actual machine format. Test filtering by name is documented as substring matching. |

### 1.2 Scope decisions

- Native means the application, workbench, editor, adapters and orchestration are written in Agni with .uix views. Separate compiler processes may remain C++. Existing OS libraries, Veyl's shaping stack, a pinned Tree-sitter runtime, a terminal emulator library and external debugger adapters are acceptable at narrow boundaries. Document each native dependency, owner, version and replacement cost.
- Use first-party packages directly where feasible. No Electron, browser-based editor, dependency on the whole Kiln engine, custom debugger engine, GUI toolkit rewrite, language syntax change or compiler fork in the baseline.
- Windows x64 D3D12 and Linux x64 Vulkan on both Wayland and XCB are primary. Windows Vulkan is a separately qualified option. Treat macOS, remote development, cloud sync, collaboration, public extension distribution and mobile as future decisions. Keep platform code localized.
- Everyday Agni development works offline with a compatible installed toolchain and already available packages. Text editing and recovery work without a compiler. AI, extension downloads and accounts never gate the core experience.
- Build third-party host support into Veyl only through reusable contracts. Keep .uix usable by existing non-Agni hosts. Never add Studio concepts to Veyl's UI language or the Agni compiler's language rules.

<a id="architecture"></a>

## 2. Architecture

### 2.1 Dependencies and repository layout

Use the logical modules below. Start in a small number of physical Agni packages and split only when build measurements, independent tests or reuse justify it. Paths are proposed. Avoid a package per widget.

| Studio path | Owns | Allowed dependencies |
|---|---|---|
| `src/main.agni`, `src/app/` | Composition root, service lifetimes, native entry, recovery mode | All public module interfaces |
| `src/workbench/`, `ui/` | Seam lifecycle, commands, dock layout, focus, tabs, dialogs, themes | Seam, Veyl, view models, editor surface |
| `src/editor/model/` | Documents, versions, transactions, anchors, history, snapshots | Text storage adapter and pure value types |
| `src/editor/view/` | Per-pane selection, scroll, folds, shaping, hit testing, paint, accessibility | Model read handles, Veyl, presentation data |
| `src/workspace/` | Roots, file identity, manifests, watches, persistence and trust | Platform I/O and project contracts |
| `src/protocol/` | Framing, typed DTOs, validation, request correlation, test traces | Stdlib and transport abstractions |
| `src/services/` | Project sessions, compiler adapters, syntax worker, diagnostics, indexing, task scheduler | Protocols, workspace contracts and immutable model snapshots |
| `src/tools/` | Build, test, DAP, package, Git, terminal and profiling adapters | Job broker, protocol codecs and explicit permissions |
| `src/platform/` | File identity, durable replace, process groups, PTY, permissions and OS-specific integration | Agni stdlib and reviewed native bindings |
| `tests/`, `fixtures/`, `bench/`, `docs/decisions/` | Oracles, replay data, lab manifests, raw evidence pointers and architecture decisions | Public interfaces or explicit test instrumentation |

UI sends typed intentions to the application. The application owns model mutation and publishes versioned read snapshots. Services return observations or proposed edits. Protocol, model and job modules must run without creating a window or GPU device. Presentation types stay out of the compiler. Check imports automatically in CI.

**Ownership across repositories**

| Location | Changes that belong here | Changes that stay outside |
|---|---|---|
| `agni-studio` | IDE user experience, editor policies, integration, release and tests | Compiler inference, independent package resolver, language-specific UI framework forks |
| `agni` | Compiler queries, semantic transformations, test discovery, exact test selection, structured tracing and protocol clients in existing editors | Dock layout, graphics, product settings |
| `agni-packages/packages/seam` | Reusable event ordering, wakeups, reliable task delivery, focus and lifecycle hooks | Agni project logic and editor commands |
| `agni-packages/packages/veyl` | Reusable surface, text, IME and accessibility mechanisms | Symbol semantics, breakpoints and project history |
| `agni-packages/packages/rhift` | Demonstrated rendering or synchronization defects with minimal reproducer | Workbench-specific rendering policy |

Use the same descriptive branch name for paired Agni and package changes where repository guidance applies. Land backward-compatible producer contracts with fixtures first. Pin a tested packages revision. Then update Studio's consumer. Test the prior supported toolchain without the new capability.

### 2.2 Native composition and thread ownership

Start with `SeamApp`, a stable Studio-owned .uix root and scoped state changes. Use `AppBuilder` for lifecycle, startup, settings and commands. Mount a persistent editor slot for each visible pane. Test one host managed by Seam. If explicit pre-paint work is needed, expose a small ordered hook or drive `SeamHost` directly while retaining Seam's services. Do not pump the same host through two loops.

1. The UI owner drains native input in arrival order and routes it to the focused surface. A composition consumes text input before global shortcuts. Record event time at receipt.
2. Apply one validated edit transaction. Increment the document version once. Invalidate affected layout and enqueue ordered language changes. Request a frame immediately.
3. Drain completed work under a time budget, initially 1 ms per frame at 120 Hz. Apply only matching results. Coalesce replaceable progress and pointer motion. Keep button, key, IME, text, save and final task outcomes ordered and lossless.
4. Resolve layout, visible text and accessibility deltas. Paint dirty panes and present once. Use Veyl's Rhift resource lifecycle. Avoid per-frame device waits and avoid full shell regeneration on caret motion, typing or scrolling.
5. Sleep until input, a worker wake, a pending frame, a timer or a caret transition. Wake sleeping hosts explicitly on cross-thread completion. Coalesce redundant wakes. Stop animations and cursor blinking when inactive where appropriate.

| Work class | Execution | Backpressure and failure |
|---|---|---|
| Input, model commit, focus, scene and present | Single UI owner per application initially | No synchronous compiler calls, filesystem traversal, worker joins or unbounded queue drains |
| Loading, search, tokenization, diff and snapshots | Bounded workers with priority and cancellation | Start with max(1, min(4, logical CPUs minus 2)) CPU workers. Reserve foreground capacity. Separate blocking I/O. Reassess on small machines. |
| LSP, compiler commands, test processes, debugger, terminal | Child processes with dedicated asynchronous pipe readers | Drain stdout and stderr independently. Limit retained logs, preserve exit status and label truncation. Cancel a job tree without killing unrelated processes. |
| Critical task results | Owned state per job plus wake notification | Publish final state once before notifying. On missed notification, scan pending IDs. A dropped progress message never becomes a lost save acknowledgement. |

Never hold a borrowed string, mutable scene reference, OS handle borrow or pointer to a Veyl arena across an asynchronous boundary. Transfer owned immutable data or a proven lifetime-safe snapshot handle using supported Agni transfer rules. Release UI and GPU resources on their owning thread. If a primitive isn't supported, use a copied bounded payload and benchmark it.

### 2.3 Core data contracts

These are language-neutral design records. Map to actual checked Agni types. Keep identifiers opaque and monotonic within a session. Generation changes prevent reuse after close. Use checked conversions at every OS or protocol boundary.

```text
DocumentKey    = (workspace_id, file_id, open_generation)
SnapshotKey    = (DocumentKey, document_revision)
AnalysisKey    = (SnapshotKey, toolchain_epoch, graph_revision, options_revision, server_epoch)
ViewKey        = (pane_id, view_generation, layout_revision)
FileBaseline   = (canonical_target, file_identity, content_digest, encoding, newline_map)
TextChange     = (start_byte, end_byte_exclusive, inserted_utf8)
Transaction    = (id, origin, expected_snapshots, ordered_changes, before_carets, after_carets)
Job            = (id, purpose, scope, input_keys, priority, cancellation, deadline)
Observation    = (job_id, input_keys, status, completeness, payload, warnings)
```

**Document and view.** One mutable document owner per open file identity. Multiple panes share bytes, dirty state, semantic snapshot and undo history. Each pane owns its cursors, preferred visual column, scroll anchor, folding and wrap settings. Reopening a path cannot inherit responses from its previous generation. Link aliases only after identity checks. Handle unsaved documents with stable temporary identifiers.

**Coordinates.** Use half-open UTF-8 byte ranges internally, preserving exact newline bytes, BOM metadata and final newline. Reject invalid scalar boundaries. Never place a public cursor between CR and LF. Maintain indexed conversions for line, UTF-8 column, UTF-16 code units, grapheme boundaries and shaped visual positions. Honor the protocol negotiated for each connection. Compute visual movement with clusters and directional runs. Keep tabs, ligatures and inlays out of source offsets. Pin Unicode data in tests. Open unsupported encodings in a clear read-only or explicit conversion flow.

**Apply.** Validate expected revisions and all original ranges first. Reject intersections or ambiguous inserts unless the originating command defines a deterministic order. Merge duplicate identical carets. Prepare the inverse from the before-image. Apply independent changes from high offsets to low offsets, or in a single ordered splice. On any failure retain the complete previous state. Remap anchors with documented left/right affinity. Increment once, mark saved status by content or saved history identity and emit one change event. Undo and redo produce fresh increasing revisions. Multi-document edits use the journal in P08.

**Staleness.** A result must match every key relevant to it. Cache hits carry the same provenance as fresh results. Discard a stale completion even if cancellation failed. Unversioned server notifications require a conservative policy. Keep them explicitly unconfirmed or suppress until a check tied to known inputs verifies them. Never authorize an edit from an unconfirmed diagnostic.

**Persistence.** Seam settings store handles bounded versioned application preferences. Keep workspace layout local and separate from shared project settings. Use an append-only bounded recovery log with committed checkpoints for dirty text. Keep source recovery content out of routine logs. Default to a versioned file format, defer SQLite until query needs are measured. Recover unsupported schemas read-only and retain the original.

### 2.4 Toolchain topology and compatibility

A Studio build has a **host toolchain** used to compile Studio and its UI packages. Every workspace has a **project toolchain** used to analyze and execute user code. Switching the latter must not replace the running application's Veyl libraries, its SDK, or its compiler. Keep Studio-distributed .uix resources separate from target project resources.

- Resolve a user-selected executable, an explicitly approved project pin, then a known user installation. Record the canonical executable, version, resources, target, profile, features, language mode, active member and dependency graph. Do not silently use another version for a pinned project.
- Start `agni lsp` over stdio for each required compatible workspace context. Share only verified-equivalent contexts. Bound idle sessions and close them cleanly. Run one-shot CLI jobs for explicit disk-based checks, builds and queries. Do not start a compiler on each keystroke.
- Probe LSP capabilities, tool version, supported flags, protocol and report schema independently. `agni capabilities --format json` describes compiler features. It does not alone guarantee any new IDE protocol. Document the tested release matrix by actual revision.
- On a switch, increment the epoch before cancelling work. Stop or detach jobs by policy, flush the prior session, create a new context, replay open snapshots and refresh views. Preserve editor state. If startup fails, offer the previous working selection and syntax-only editing.
- Delegate project selection and package semantics to Agni. Overlays are for unsaved state. For a disk-based job, offer Save and Run or clearly identify the last saved revision. Never claim an old binary represents dirty buffers.

**Protocol evolution.** Prefer standard LSP, DAP and existing JSON reports. Introduce new methods only for demonstrated gaps. Negotiate private capabilities in an experimental namespace with major/minor schema versions and bounds. Do not require a new daemon. Use CLI invocation with structured request input for batch operations when appropriate.

| Proposed capability | Inputs and results | Fallback |
|---|---|---|
| `agni/ownership`, `agni/typeLayout` | Position and snapshot to ordered or branched events, related ranges, precision, target and layout facts | Existing highlights, inlays and explanations |
| `agni/refactor`, `agni/impactAnalysis` | Action, selection, options and indexed scope to expected file versions, edits, conflicts, coverage and affected symbols | Standard actions or preview-only guidance |
| `agni/testDiscovery` and exact selection | Project context to stable test ID, kind, source, tags and run selector understood by that compiler | Explicitly labelled matched group or package |
| `agni/buildProfile`, `agni/instantiations` | Invocation and trace ID to span tree, dependency edges, cache reasons and attribution quality | Whole-process timings |
| `agni/errorPropagation`, `agni/apiContract` | Symbol and graph to checked contracts, error paths and documentation provenance | Existing CLI queries and hover |

Versioned responses distinguish success, empty, partial, cancelled, unsupported, stale and failed. Require document version, request ID and applicable context identity. Validate response cardinality, bounded strings and valid ranges before displaying. Treat identifiers as opaque within their advertised lifetime. A partial result can support browsing and must never silently support a supposedly complete transformation.

### 2.5 Trust, privacy and failure boundaries

Use one workspace trust service for every action, including commands originating in the palette, links, extensions and AI. A file opened in an unknown project still gets local editing, builtin grammar highlighting, search within selected roots and recovery. A workspace may supply preferences for display, subject to validation. It cannot grant itself permission to start programs, switch executable paths, load native code, send data or install dependencies.

| Action | Default for unfamiliar content | Trusted workflow |
|---|---|---|
| Read source, show problems, inspect text | Local data only, bounded decoding and rendering | Same, with selected language services |
| Launch LSP, build, debugger, terminal, Git or package tool | Disabled until trust is granted | Known executable with separate arguments, selected working directory, reviewed environment and visible job |
| Preview a project .uix view | Source and static metadata only | Explicit action in a disposable preview process with time and memory bounds. Never mount project markup into Studio's own scene. |
| AI provider, extensions or network operations | Disabled | Explicit feature enablement, scope and data disclosure. Project trust alone gives no cloud consent. |

Use platform path and file identity routines, including symlink and junction handling. Check destination scope again immediately before writes. Keep trusted roots, installations, credentials and policy in user-controlled storage. Never concatenate file data into a command string or a markup template. Use typed UI state or Seam escaping helpers. Respect Veyl batch semantics. Reject the whole batch on invalid input, identify the offending field and accept unchanged values as successful no-ops.

Bound decoded input, retries and log history. Exclude source, credentials, full environments and private paths from default telemetry. Local metrics use opaque IDs. Diagnostic bundles are opt-in, reviewable and redacted. A child process alone provides crash containment. Do not promise OS isolation until the actual platform controls are qualified.

<a id="product"></a>

## 3. Product design

### 3.1 Workbench

A new user can open a file without choosing a project template. An experienced user can reach every core command with the keyboard. The default view contains a compact title and action row, a single explorer, the editor and a status strip. Extra views open on demand and restore per workspace.

| Region | Default and interaction |
|---|---|
| Title and action row | Project switcher, current member and target, build profile, Run, Debug, Stop and universal search. Show compiler version in the status strip. Expose full paths on demand. |
| Left dock | Files and logical packages, symbols, search results or source control. One active view, a hide action, a draggable boundary and a keyboard resize command. Virtualize all large trees. |
| Center | Tabs with dirty state and pinning, preview tab promoted on edit, breadcrumbs, splits, back/forward, gutter, inline diagnostics and optional hints. Preserve scroll relative to text during edits. |
| Right dock | Documentation, ownership, layout and inspection details share one contextual area. Pin to freeze an explanation with its revision. Prompt to refresh stale information. AI appears only if enabled. |
| Bottom | Problems, run/build output, tests, terminal, debug and performance. Successful background checks do not steal focus. Opening an error navigates to its exact range or marks it stale. |
| Status | Active compiler, workspace context, analysis progress and coverage, trust, caret, indentation, encoding and line endings. Every actionable item has a command equivalent. |

Start with Seam's Agni theme and Veyl design tokens, with a compact Studio layer. Use a four-unit spacing scale, 28–32 logical pixel tool rows, roughly 20–24 logical pixel editor rows and user-adjustable density. At 1280 × 720, collapse the contextual dock first. At 200% scaling, provide overflow actions instead of clipping text. Give focus, warnings and errors a non-color cue. Default to restrained hints, theme-appropriate contrast, visible keyboard focus, reduced motion support and zoom independent of OS DPI.

### 3.2 Commands and accessibility

Use stable IDs such as `studio.file.save`, `studio.test.runAtCursor` and `studio.inspect.ownership`. Each descriptor declares name, group, context predicate, argument type, default binding, execution policy and unavailable reason. Route menus, keys, clickable lenses, palette actions and permitted automation through one dispatcher. Keep command history free of user content.

| Gesture proposal | Action | Context rule |
|---|---|---|
| Ctrl+P / Ctrl+Shift+P | Files / command palette | Search other categories with explicit prefixes and grouped results |
| Double Shift | Search everywhere | Optional, suppress during IME, accessibility modifiers and key repeat |
| Alt+Enter / F2 / F12 | Context actions / rename / definition | Honor active editor, conflicts and platform overrides |
| Ctrl+Shift+T | Restore closed tab | Reopen from recovery if unsaved |
| Ctrl+Enter in test view | Run focused test | Require exact selector or label the broader action |
| F5 / Shift+F5 | Debug / stop | Use active configuration and stop only its owned job |
| Escape | Dismiss topmost transient interaction | Composition, popup, dialog and panel unwind in defined order |

Provide editable keymaps, a conflict list and reset. Handle keyboard layouts with AltGr, dead keys and composition. Restore focus to the invoker after closing a modal. Provide alternatives to all drag actions and hover-only information. Veyl controls are candidates for trees, tabs, splitters and menus. A canvas code view needs a native text provider with selection, visible range, line navigation, hit testing and text changes. Test with Narrator, NVDA and Orca on real hosts. Record high contrast, scalable fonts, mixed DPI and keyboard-only completion of the core workflow.

### 3.3 Three release-defining journeys

1. **New developer.** Open a single .agni file without a compiler. Edit and save. Select a compatible installation. Create a project, open a diagnostic, follow a checked example, run and debug. Restart and recover layout. No account or network needed with local assets.
2. **Engine developer.** Open Kiln. Jump from a call across packages, inspect an inferred borrow and target-specific type, preview a rename, run one affected test, inspect a panic, undo the rename and compare the working tree with the starting bytes.
3. **Toolchain maintainer.** Open an isolated copy of Pageweir or Vortex, compare two installed compilers at identical inputs, inspect a newly introduced diagnostic and a build-stage regression, export a redacted comparison, switch back and resume an unsaved edit.

<a id="measurement"></a>

## 4. Measurement and benchmark contract

Treat the following as proposed acceptance budgets. Measure baseline first. Keep the targets even when the initial prototype misses. A change in hardware, workload, percentile or threshold requires a dated decision explaining why and showing both results. A green synthetic benchmark cannot override a failing real workflow.

### 4.1 Fixture catalog

Use a tracked generator with a recorded seed, version and content digests. Start with seed 1729, store exact edit traces alongside the generator and validate their oracle outputs before timing. Freeze the generator and expected outputs before comparing revisions. Use UTF-8 bytes and binary units. Keep real project data out of public fixtures.

| ID | Input and workload |
|---|---|
| S | Standalone 200-line valid .agni file, one diagnostic variant, empty project, no compiler variant and first-run state |
| M | 100,000 source lines across 500 files in 10 packages, 20 open documents, two visible splits, indexed dependencies, mixed public/private declarations. No individual file over 1 MiB. Validate the graph with the selected compiler. |
| L | One million lines, 5,000 files, staged indexing with partial results, generated outputs ignored, bursts of 10,000 file changes and a large result list. Include supported and unsupported target conditions. |
| T | 100,000-line 1–3 MiB source fixture, one initial piece. Run 10,000 edits at pseudorandom dispersed positions, then 10,000 localized edits. Alternate insert, replace, delete, undo, redo, cursor seeks and scroll. Record piece count and costs per decile. |
| XL | 10 MiB source file, separate 100 MiB log, a 1 MiB line, CRLF, malformed UTF-8 and binary cases. No implied full compiler analysis. Test 4 MiB minus one, exactly 4 MiB and plus one. |
| U | Tab stops, combining accents, astral scalar, ZWJ emoji, CJK composition, RTL comments, mixed-direction strings, ligatures, CRLF and no final newline. Include exact byte and cursor-position oracles. |
| R | Pinned read-only clean consumer inputs from Kiln, Vortex and Pageweir. Copy to disposable worktrees for changes. Record availability, revision, features, SDKs, scripts, package cache and expected tests. Missing projects remain explicitly unverified. |
| F | Deterministic faults including interrupted save, renamed directory, permission loss, full disk simulation, lost GPU, stopped child, delayed reply, missing SDK, duplicate completion and corrupt session checkpoint |

**Lab.** Designate and record a fixed Windows reference and Linux reference, preferably the same class of eight-core CPU, 32 GiB RAM, local NVMe, supported GPU and 120 Hz monitor at 2560 × 1440. Also exercise a four-core, 16 GiB integrated graphics configuration at 60 Hz. Capture CPU, microcode, GPU/driver, power plan, display rate, scale, font set, OS build, compositor, filesystem, available memory and background load. Run optimized builds without a debugger. Test optimized-with-instrumentation overhead separately. Keep headless, virtualized, remote and physical results distinct.

### 4.2 Measurement boundaries

| Metric | Required method |
|---|---|
| Cold start | Launcher start before process creation to first presented editable native frame with a successful input probe. Use a fresh boot or a documented repeatable cold-cache environment. Record provisioning separately. |
| Warm start | Same endpoints with OS caches warm, new process and saved preferences. Report window reuse separately. |
| Input latency | Correlate native input receipt, app commit, frame submission and presentation using event and frame IDs. Confirm visible change with platform presentation data or external measurement. A submit timestamp alone cannot pass a visible-frame gate. |
| Smoothness | Record CPU build, GPU execution, present intervals and missed refresh deadlines separately. Measure during typing, scrolling, open palette, diagnostics, builds and terminal output. Omit idle frames from active FPS distributions. |
| Language response | User request to correctly rendered answer, including queue, IPC, computation and UI. Record hit/miss, graph state and revision. Diagnostics start at final edit and include debounce. Report index completion separately. |
| Memory | Report per-process private committed bytes on Windows and proportional resident memory on Linux, plus native heap, GPU memory, cache sizes and peak. Compare like platforms. Count Studio plus its managed analysis helpers and LSP in the app budget. Report builds and debug targets separately. |
| Idle | Quiesce for 30 s, sample for five minutes with a focused caret and no pending user jobs. Compute process-tree CPU seconds divided by elapsed seconds, normalized to one logical core. Repeat unfocused. |
| Bulk operations | Time start, first useful result, completion, cancellation acknowledgement and final quiescence. Verify content, identities and result counts before accepting times. |

Use at least 30 independent cold launches and 100 warm launches, 5 independent interactive runs with at least 1,000 events per run per critical gesture and 30 repetitions of slower commands. For rare or manual checks report the actual sample count and raw values. Use nearest-rank percentiles, median, p95, p99 when at least 100 observations exist, maximum and failure rate. Report per-run p95 as well as the pooled distribution. Never omit failed operations or discard outliers silently. Freeze random seeds, alternate baseline/candidate order and retain raw traces. Use a 95% bootstrap interval over independent run summaries for comparative claims. Increase repetitions when inconclusive.

### 4.3 Product budgets

Unless a row specifies otherwise, gate at p95 on each primary reference platform separately, with the applicable workload. Use the M fixture for normal workspace interactions. A literal rate or maximum is evaluated as written. Stretch goals do not block releases. Per-phase checks below add to these budgets.

| ID | Required target | Scope and interpretation |
|---|---|---|
| B01 | Cold <500 ms, warm <200 ms | S to editable frame. M restored active tab <750 ms warm, other tabs lazy. No wait for indexing. |
| B02 | Input to visible edit <16 ms at 120 Hz, <34 ms at 60 Hz | S and M, including active build. p99 <33 ms and <50 ms respectively. Record refresh constraints. |
| B03 | Active frame work <8.33 ms at 120 Hz, <16.67 ms at 60 Hz, <1% missed refreshes | Measure CPU and GPU stages individually and actual presentation. Include sustained scroll. |
| B04 | Cached completion and hover <50 ms, indexed definition <50 ms, indexed search first page <100 ms | Correct M answers. Record cold misses independently. |
| B05 | Incremental diagnostics <250 ms | M ordinary body edit. Separately track public API invalidation, target changes and full workspace checks. |
| B06 | 10 MiB first editable viewport <250 ms warm | XL from local storage. Record read completion and document readiness separately. No silently incomplete save. |
| B07 | Idle <1% of one core, empty application <100 MiB, M <500 MiB | Settled state, 20 documents, two panes, one project analysis context. Track peaks separately. |
| B08 | Single edit commit <1 ms, indexed position lookup <100 µs, p99 edit <4 ms | T after fragmentation. Include anchors and line index, exclude asynchronous parsing and present. |
| B09 | No lost committed input, wrong-version edits, false test selection or silent overwrite | Zero tolerance in deterministic runs, platform runs and fault tests. |
| B10 | Two-hour soak after warm-up grows ≤32 MiB in settled app memory, no continuing growth across repeated identical cycles | Compare equal open-document, cache and history state. Confirm resource counts return to bounded levels. Run an eight-hour release soak. |
| B11 | Optional features disabled add ≤2% to warm launch and ≤5 MiB to settled memory in total | Compare paired builds on the same fixture with AI, optional hosts and additional servers absent versus disabled. |

**Regression rule.** A hard correctness failure or missed absolute budget fails the affected gate. Also investigate any reproducible slowdown exceeding 5% and 1 ms for interactive p95, 5% and 10 ms for startup, 10% for microbenchmarks, or 5% and 10 MiB for memory. Hold the change if the interval confirms the regression. If the result is noisy, rerun under controlled conditions and mark inconclusive until resolved. Do not move a failed metric to another workload. Record prerequisite compiler costs separately from Studio overhead. Retain the end-to-end miss even when the cause is upstream.

**Comparisons.** Where available, pin VS Code, Zed and an IntelliJ-family IDE plus actual language integrations. Compare equivalent text actions on identical files and comparable language operations only when supported. Report unsupported cells, enabled extensions, indexing state, fonts, rendering paths and cache differences. Never use a feature-free comparison to claim a semantic performance advantage.

<a id="delivery"></a>

## 5. Delivery plan

| Phase | Work | Prerequisite for sign-off | Result |
|---|---|---|---|
| [00](#p00) | Architecture and baseline | Current checkouts | Measurable starting point |
| [01](#p01) | Shared services | 00 | Compiler contracts and capability matrix |
| [02](#p02) | VS Code and Zed | 01 | Independent clients validate contracts |
| [03](#p03) | Native proof | 00, 01 for integrated demo | Veyl decision with data |
| [04](#p04) | Editor and shell | 03 | Reliable offline editor |
| [05](#p05) | Language integration | 01, 02, 04 | Agni editing alpha |
| [06](#p06) | Projects, build and test | 05 | Internal build-and-test release |
| [07](#p07) | Debugger | 06 | Native debug workflows |
| [08](#p08) | Refactoring | 05, 06 | Checked workspace transactions |
| [09](#p09) | Ownership and memory | 05, 08 for fixes | Compiler explanations |
| [10](#p10) | Packages and documentation | 06, 08 for writes | Reproducible dependencies |
| [11](#p11) | Performance | 00, 06, 10 for locked comparisons | Diagnostic traces and toolchain comparisons |
| [12](#p12) | Git and advanced tools | 04, 06, 08 | Daily-driver candidate after 07–11 |
| [13](#p13) | Optional AI | 08, 10, 12 | Reviewable assistance |
| [14](#p14) | Controlled extensions | 05, 12 | Bounded extensibility |
| [15](#p15) | Companion languages | 05, 14 | Mixed-project support |

Work on P01 and the native parts of P03 may overlap after P00. P07 and P08 can proceed independently after P06. P13 is optional for the product and never a prerequisite for P14. P14 and P15 remain part of this handoff even if the first public release ships earlier.

### Reading the acceptance rows

Every bold ID below has a corresponding row in the CSV. The global B rows in the same file carry the section 4 budgets. The phase instructions, applicable global budgets and acceptance rows are cumulative. Evaluate required budgets on the first build that implements the necessary path. For example, P03 records prototype timing on S and T and measures typing with M open, while P05 qualifies the integrated language path on M. A checked box alone is insufficient. Evidence must identify the tested commit, environment and artifact. Timings refer to p95 unless a different statistic is explicit.

<a id="p00"></a>

### P00 · Architecture and baseline

**Objective.** Establish a reproducible starting point, with permission boundaries and data for later decisions.

1. Record actual repository roots, revisions, dirty files, instructions, installed `agni --version`, `agni capabilities --format json`, package manifests, lockfiles, SDK paths, graphics backends, debugger availability and supported hosts. Keep local paths private in shared reports. Map planned functionality to present, partial, absent or unverified.
2. Create or inspect the Studio app, headless test target, fixture generator, benchmark runner and decision log. Derive package declarations and build commands from checked samples. Prefer a local sibling path dependency during joint development, then test using a reproducible resolved package set. Preserve lockfiles.
3. Run the Seam notes smoke example and a native Veyl sample before changing them. Capture frame and resource counters. Establish current LSP results with a saved request transcript and a dirty-buffer transcript. Measure CLI invocation time and empty-host startup separately.
4. Build an event recorder with a monotonic clock, event ID, process, thread, fixture, iteration, input revision, phase timestamps, outcome and optional counter deltas. Buffer records outside the timed loop. Add fixture verification and an automatic invalid-run detector. Never enable source capture by default.
5. Write decisions on host layering, document ownership, compiler service ownership, OS support and first release scope. Record why existing package mechanisms were accepted or rejected.

| Gate | Verification and exit criterion |
|---|---|
| **P00.1** | Recreate S, M, L, T, XL, U and F twice from a clean directory with identical fixture digests and expected outcomes. Inventory each R project independently. |
| **P00.2** | Reproduce native and headless sample startup and record actual CLI and LSP capabilities on each host. Capture an honest unsupported or blocked result where required. |
| **P00.3** | Demonstrate harness overhead ≤3% on a controlled edit loop, detect a deliberately delayed frame and reject a fixture with the wrong result digest. |
| **P00.4** | Commit baseline manifests, dependency map, branch scope, supported configurations and benchmark definitions. Confirm two repeated measurements agree within 5% or explain and isolate noise before using them. |

**First decision record.** Include the following table in the proof report. Fill it with measurements from the same executable configuration, fonts, hardware and trace. Avoid attributing a frame miss to storage when frame capture shows shaping or a scene rebuild dominates.

| Candidate | Compare | Keep if |
|---|---|---|
| A — stock Veyl | Existing piece table, line lookup and canvas, stable Seam root | All applicable budgets pass and grouped history can be implemented cleanly |
| B — incremental indexes | A plus reusable line metadata, adjacent insert coalescing and batched edits | Reduces fragmented-edit tail latency enough to pass without unbounded memory |
| C — indexed pieces | B with balanced subtree metrics and bounded snapshots | B misses due to measured piece traversal or snapshot costs and C passes the same correctness suite |
| D — cached text surface | Best passing storage with retained shaped runs through Veyl | Paint or shaping dominates, caching improves measured frame misses and input, IME and accessibility stay correct |

**Recovery.** Keep the benchmark runner usable against the unmodified packages and compiler so later regressions can be bisected.

<a id="p01"></a>

### P01 · Shared compiler development services

**Objective.** Serve one set of compiler answers to Studio, existing editors, command-line developers and coding agents.

1. Trace a declaration from project selection and frontend analysis through CLI lookup and LSP hover. Identify the current shared facilities. Extract only demonstrable duplications. Retain the unified executable. Keep C++ compiler changes behind its public tool interfaces, with no compiler AST or allocator ABI embedded in Studio.
2. Add protocol fixtures covering `initialize`, capability negotiation, versioned document changes, save, close, cancellation, shutdown and restart. Exercise body edits, exported signatures, import graph changes, configuration changes, renamed modules and invalid intermediate syntax. Use the currently supported language modes.
3. Specify the project context fingerprint in a versioned schema. Include manifest and lock digests, compiler identity, target, profile, active features, SDK resource version, dependency identities and source overlays. Define separate cache keys for display-only settings. A theme change never reparses a module.
4. Implement test discovery and exact selection first if absent. Discovery returns opaque stable ID, qualified label, package, module, inline/program kind, source URI/range, optional tags and revision. Identity should survive unrelated line insertions. Exact execution revalidates identity and fails closed if stale or ambiguous. Support both inline declarations and test programs. Avoid running user tests merely to list them.
5. Establish read-only ownership, layout and API query boundaries. Provide one real end-to-end capability first, preferably a borrow trace linked to an existing diagnostic. Defer broad transformation execution to P08. Schema fixtures distinguish unknown, unavailable and empty.
6. Prioritize foreground requests over background indexing. Reuse existing incremental analysis where available. Validate invalidation against clean analysis for each trace. Instrument queue wait, analysis, serialization, invalidation reasons, cache reuse, cancellation and result completeness. Protect normal compiler build time.

| Gate | Verification and exit criterion |
|---|---|
| **P01.1** | Compare at least 100 valid and incomplete edit sequences against clean analysis at matching inputs. All promised final diagnostics, symbol identities and ranges agree after normalization. |
| **P01.2** | Discover and run 100 tests with overlapping names across modules, packages and program stems. Exactly one requested test executes, stale identities produce an explicit error and regular substring filtering remains compatible. |
| **P01.3** | Replay 1,000 requests with cancellation, reordering and restarts. Zero cross-context responses accepted. Local cancellation registration <10 ms and obsolete queued work cleared <100 ms. |
| **P01.4** | Preserve existing compiler, editor and CLI contract suites. On matched release builds, disabled Studio-specific instrumentation adds ≤1% to median check/build time and makes no change to program output. |

**Recovery.** Ship capabilities independently. Older clients ignore optional fields and continue using the existing documented behavior.

<a id="p02"></a>

### P02 · Enhanced VS Code and Zed integrations

**Objective.** Exercise the same contracts in distinct clients before building bespoke UI assumptions into Studio.

- Inventory current per-editor support by running the actual clients. Keep VS Code's existing TextMate grammar and Zed's pinned Tree-sitter grammar. Never implement independent name resolution or loan analysis in either extension.
- In VS Code, add discovered test tree nodes, exact Run and Rerun actions, status and expected-panic output through the host testing API where available. Reconcile discovery by stable ID. Remove obsolete nodes on graph change. Preserve run lenses for existing workflows. Provide an explanation action that opens the checked diagnostic and related locations.
- In Zed, use supported tasks, runnable queries, server hints and standard actions. Where native test-tree or bespoke protocol presentation is unavailable, expose a documented CLI action for exact tests. A raw string filter must be labelled as a group. Record capability differences rather than claiming visual parity.
- Keep restricted-mode behavior, user-controlled executable resolution and useful syntax fallback. Test a missing executable, unsupported command, server crash, workspace trust change and incompatible release. Do not force another extension or Studio installation.
- Run the existing grammar corpus, VS Code package checks and extension-host tests, and Zed grammar pin verification. Use local cache or explicitly provisioned harness dependencies. Record separate headless and interactive evidence.

| Gate | Verification and exit criterion |
|---|---|
| **P02.1** | Verify 25 shared fixture workflows in both clients or record a specific host limitation with a tested equivalent. All overlapping semantic results agree with P01. |
| **P02.2** | Confirm an exact action runs one intended test and a legacy action shows its true scope. Missing or stopped server leaves a usable syntax editor without a restart loop. |
| **P02.3** | Added client processing <15 ms per cached response, measured separately from server time. No extra language process for the same context and no per-keystroke CLI startup. |
| **P02.4** | Preserve editor-specific suites and prove unchanged legacy startup against the previous supported toolchain. Record actual extension versions and screenshots or transcripts. |

**Recovery.** Turn off individual optional contributions while keeping existing editor integrations available.

<a id="p03"></a>

### P03 · Native Seam and Veyl proof

**Objective.** Prove the native stack under an actual interactive workload before generalizing it.

**Build the experiment in layers.**

1. Open a native window using the notes and hello examples as references. Add one persistent .uix root with a tree, split pane, two tabs, a status row and a focused canvas/editor region. Reuse Seam's command palette, theme, settings and task bridge. Mount text through a document handle. Never interpolate document contents into UIX.
2. Implement a read-only viewport with `TextDocument`, a visible line index, a bounded overscan region, line numbers, selection and caret. Measure bytes sliced and copied, glyph runs shaped, atlas misses, draw count and upload bytes. Compare a stationary caret, one changed line, smooth scroll, zoom and full resize.
3. Add text insertion, undo, mouse hit testing, native composition and a hidden-tab restore. Replay T and U. Compare ordinary canvas text runs with a cached shaped-run path only when traces show repeated shaping or copying. Verify glyph positions match hit testing. Check containment of clipping and transforms.
4. Attach the actual LSP after the first frame and issue a diagnostic while scrolling. Run a build and a large log stream, trigger a toast, open the palette and change theme. Count shell recompilations. Reacquire invalidated surface handles by generation if the UI tree is replaced.
5. Check `SeamInputEvent` against the native IME path. The observed enum includes committed text and key events. It does not by itself prove delivery of composition start, update, candidate geometry and cancellation to a custom surface. Trace native events before adding a generic bridge.
6. Validate real GPU, native clipboard, display scaling and accessibility. Use `SeamTestHarness` with mock text for deterministic command, focus and state tests only.

| Observed failure | First change to test | Escalation condition |
|---|---|---|
| Shell rebuild on each key | Keep stable root, direct dirty regions and typed state updates | Add a reusable pre-paint or surface lifecycle hook to Seam if event ordering remains insufficient |
| Slow line seek in a large original piece | Bounded line-start checkpoints or chunk metadata | Adopt indexed piece storage only if scans remain material |
| Insertion cost grows with piece count | Coalesce contiguous additions, batch splices and profile allocations | Add a balanced piece index with subtree metrics if B08 still fails |
| Draw list recopies or reshapes the viewport | Cache shaped lines and batch contiguous style runs | Add a generic Veyl shaped-run submission or custom surface primitive if needed |
| Text provider or IME misses events | Extend the reusable native bridge for focused surfaces | Keep that platform experimental until actual user journeys pass |
| GPU device lost | Preserve the model, recreate renderer resources and rebind surfaces | Offer a qualified alternative backend or recovery/export session if recreation fails |

| Gate | Verification and exit criterion |
|---|---|
| **P03.1** | Demonstrate Win32 D3D12, Wayland Vulkan and XCB Vulkan with native input, real fonts, clipboard, composition and one live diagnostic. Preserve the same document across tab changes and resize. |
| **P03.2** | Run T and capture per-decile B08 data, piece count and allocations. Pass B02, B03 and B08 on the selected implementation or keep the failed component open with a reproducer. |
| **P03.3** | Over 10,000 typing and scroll actions observe zero edit-triggered UIX recompiles, zero full-document serialization for painting and no missed committed input during shell updates. |
| **P03.4** | Record an architecture decision for Seam loop, Veyl surface, text storage, accessibility and GPU recovery with matched traces. Headless success cannot qualify a native path. |

**Recovery.** Retain the simplest passing design. If a generic package improvement remains pending, keep the prototype and isolated benchmark rather than committing a permanent private framework copy.

<a id="p04"></a>

### P04 · Text engine and desktop shell

**Objective.** Deliver an editor people can trust with unsaved work even when every language service is down.

**Storage.** Start with a narrow adapter over `TextDocument`. Require byte length, range iteration, line mapping, validated transaction splice, snapshot and history integration. Do not store two full mutable copies. Evaluate the existing undo model for grouped multi-cursor changes. If the backing store records individual edits, add a reusable batch or nonrecording splice path so one layer owns undo. Do not bolt an unbounded second history on top.

If P03 requires an indexed backend, use immutable original/add chunks and a balanced tree of pieces with aggregated byte, line break and UTF-16 counts. Prototype 4–16 KiB text chunks, 16–64 child fan-out, scalar-safe cuts and CRLF boundary handling. Seek by prefix sums, split only touched pieces, coalesce adjacent compatible spans and rebalance locally. Snapshot by persistent root or a bounded copy. Reclaim old chunks only after snapshots, undo and recovery have released them. Measure against T before freezing these parameters. Preserve the public Veyl text behavior for ordinary widgets.

**Presentation.** Separate text layout, decorations and draw commands. Cache by text segment identity, font/fallback, DPI, wrap width, tab width, shaping direction and metric-affecting style. A color change preserves geometry. Invalidate only touched paragraphs and dependent wraps. Maintain a visual-height index for wrapped and folded lines. Shape visible paragraphs plus bounded overscan. For enormous unbroken lines, use bounded windows with explicit degraded wrapping and correct source mapping. Paint background, current line, selection, text, diagnostics, composition and caret in stable order. Anchor scroll through insertions.

**Editing.** Implement typing, selection, rectangular and multiple cursors, word and line movement, indentation, duplicate/move lines, comment toggling when supported, clipboard, bracket pairs, search/replace with preview, undo grouping and redo branch invalidation. Coalesce contiguous typing with a short time window. End a group on navigation, paste, composition commit or command. Preedit is view-local and produces one committed transaction or no edit on cancel. Test cut, paste and drag with simultaneous external changes.

**Files and recovery.** Record the opened identity and baseline digest. On save, capture revision N, validate destination, write a same-directory temporary file, preserve supported permissions and metadata, flush, recheck for conflict, use a qualified OS replacement primitive and request durability where supported. Keep the dirty indicator when the user has reached N+1. Distinguish committed, pending durability and failed writes. For hard links, symlinks, network shares or unsupported atomic semantics, disclose the behavior and offer Save As. Never silently sever links or overwrite external edits.

Checkpoint a local recovery stream within two seconds of dirty activity and on focus loss where practical. Record lengths, generations and checksums. On restart replay only through the last valid commit, preserve damaged originals for inspection and open a comparison if disk content changed. Ask before discarding dirty text. Crash recovery has an explicit window for uncheckpointed edits. Do not promise power-loss durability without platform evidence.

| Gate | Verification and exit criterion |
|---|---|
| **P04.1** | At least 100 seeded traces of 10,000 operations each against a simple byte-string oracle. Check content, anchors, boundaries, undo and redo, including full inverse replay and duplicate cursors. |
| **P04.2** | Pass B01–B03 and B06–B10 as applicable. Verify no whole-file paint, correct two-pane state and bounded CPU on a 1 MiB line, 100 MiB read-only log and 200% DPI display. |
| **P04.3** | Inject interruption at every save and journal transition. Recover the last acknowledged durable state or explicit conflict. Never clear a newer dirty revision or destroy the only good copy. |
| **P04.4** | Complete open, edit, search, split, palette, save, close and recovery by keyboard and with supported screen readers. Pass U with composition cancel and commit on real Windows and Linux input paths. |

**Recovery.** Offer safe launch with a default layout, disabled optional services and a recovery picker. Preserve all dirty recovery files across rollback.

<a id="p05"></a>

### P05 · Complete Agni language integration

**Objective.** Give immediate syntax feedback and accurate compiler answers without blocking interaction.

- Load the pinned Agni Tree-sitter grammar on a worker. Keep one syntax tree per snapshot lineage. Apply edits with byte offsets and points matching each intermediate text state. If edits are missed, parse a fresh immutable snapshot. Diff changed regions, prioritize visible spans and keep recent valid syntax during transient errors. The grammar controls local structure, never type or ownership truth.
- Implement bounded LSP framing over stdio. Use byte-counted content length, independent stderr drainage, capability negotiation, cancellation, orderly shutdown and a single bounded restart with visible recovery. Maintain shadow versions for sent state, map request IDs to analysis keys and resynchronize with the newest snapshot on restart.
- At the inspected revision, server limits include 4 MiB per document, 64 MiB total open text, 256 documents, 1,024 changes per notification and 16 MiB per message. Use compatible caps for the selected build. Account for JSON escaping. Do not send an oversized request or raise compiler limits to make a benchmark appear green.
- When a document grows beyond a limit, suspend its language session, clear obsolete diagnostics, close its server overlay when applicable and show the exact reason. Retain edits, syntax and file workflows. On shrink, reopen from current bytes. Never silently close a dirty overlay and then claim workspace refactoring completeness. Split many changes into valid sequential notifications or send a supported whole-range replacement.
- Render completions, signature help, hover, definitions, type definitions, references, call hierarchy, symbols, folding, selection ranges, hints, semantic tokens, diagnostics, code actions and formatting according to actual server capabilities. Overlay semantic classifications only on their matching snapshot. Distinguish code actions with additional file edits from simple insertions. Preserve diagnostics by producer and deduplicate display without losing provenance.
- Start with 60–100 ms trailing debounce for background analysis, coalescing superseded work. Flush ordered changes before a position-dependent request. Never debounce local text input. Track document-open to first useful answer, incomplete index coverage and server memory.

| Gate | Verification and exit criterion |
|---|---|
| **P05.1** | Replay all supported LSP operations with UTF-8 and UTF-16 and U. Verify incremental syntax against a clean parse after 1,000 edits. Correctly highlight a symbol after an astral character and CRLF. |
| **P05.2** | Pass B04 and B05. Warm M first useful syntax <100 ms and first project answer <2 s after session start. Report full index time and cold miss p95 separately. |
| **P05.3** | Exercise each documented limit below, at and above the boundary. Verify syntax-only state, clear explanations, no data loss and successful re-entry. Test a 1,025-caret transaction. |
| **P05.4** | Kill and restore the language process during an unsaved edit. Verify exact buffer replay, no stale edits, bounded restart, semantic agreement with CLI on saved inputs and B07 with the language server included. |

**Recovery.** A failed connection leaves a functioning editor. Provide Restart Language Service and a redacted status view with the last confirmed context.

<a id="p06"></a>

### P06 · Project, build and test management

**Objective.** Make the selected project and exact inputs visible from the first check to the last test result.

1. Support loose files, a single package and multi-member workspaces. Use compiler context to resolve the active member, module roots, features, generated files, path dependencies, targets and lock status. Keep filesystem and semantic trees distinct. Watch manifests and sources with coalescing. Reconcile on overflow. Exclude generated paths from ordinary search by default and still track compiler-declared inputs.
2. Provide project creation from the actual `agni new` command in a chosen empty location. Validate the destination, show the planned path and do not overwrite existing work. Build launch configurations from typed fields for member, profile, target, arguments, cwd and permitted environment. Keep local secrets out of the shared configuration.
3. Use structured `check` and `build` reports, including nested `compiler_report_json` when present. Support `run` with application arguments separated from tool options. Honor exit status even if parsing a report fails. Keep source paths and related ranges, stdout and stderr distinct. Decode stream fragments across UTF-8 boundaries. Log display has a byte limit and a searchable spool with retention controls.
4. Maintain a job state machine from queued through starting, running and optional cancelling to one of succeeded, failed, cancelled or unavailable. Register ownership before launch. Serialize writers to the same build directory. Allow independent configurations in isolated directories. Cancel the process group, drain, reap and publish one final result. Stop a stale launch if the selected inputs change.
5. Build the test tree from P01 IDs. Associate execution with test, invocation and attempt IDs. Preserve expected panic, observed panic, ordinary failure, skipped reason, output, elapsed time when supplied and incomplete execution. Distinguish assertion failure from infrastructure failure. Support exact run, selected set, package, tag, last failed and history. Do not map absent results to pass.
6. Affected-test selection starts conservative. Track module dependencies, test program inputs and exported changes. On any unknown edge, toolchain switch, build policy change or incomplete graph, broaden to the package or workspace and explain why. Coverage needs real instrumentation and a matching source map. Show unavailable where the compiler cannot supply them.

| Gate | Verification and exit criterion |
|---|---|
| **P06.1** | Reproduce CLI commands for loose file, package, member, active target and release profile. Match exit codes, diagnostic spans and executable identity across at least 30 fixtures including paths with spaces and Unicode. |
| **P06.2** | Run 1,000 mixed tests with name collisions, skip, panic, expected panic, cancellation and crash. All statuses match the independent oracle. Affected-test selection omits zero failing cases in the seeded change corpus. |
| **P06.3** | Queue-to-launch overhead <50 ms excluding compiler work. First visible result <100 ms from receipt, cancel acknowledgement <100 ms and local owned-process cleanup ≤3 s after a bounded grace policy. |
| **P06.4** | Stream 50 MiB of output, cancel a test, start another build and continue typing within B02. After simulated watcher overflow the reconciled project graph matches a clean reload. |

**Recovery.** Fall back to explicit package execution and visible CLI transcripts when structured reports are unavailable. Keep progress, partial results and terminal job outcomes distinct.

<a id="p07"></a>

### P07 · Integrated native debugging

**Objective.** Debug the exact program or test built from the shown inputs with accurate type display and bounded debugger overhead.

- Build a host qualification matrix before selecting defaults. Evaluate `lldb-dap` on Linux and Windows with the installed compiler's debug information. On Windows also evaluate an available compatible DAP backend against actual symbol files and redistribution conditions. Record adapter version, architecture, symbol format, optimized behavior and missing capabilities. A debugger installed on one machine is not evidence for another.
- Implement a typed DAP client with request IDs and timeouts. Initialize, inspect advertised capabilities, initiate launch or attach, process the initialized event, synchronize breakpoints, finish configuration when supported and handle stopped, continued, exited and terminated independently. Support event reordering. Never wait for a launch response that an adapter defers until configuration finishes.
- Verify source and artifact identity at launch. Persist logical breakpoints by file and anchor, then report verified or relocated locations from the adapter. Support continue, step, pause, stack, locals, watches and stop. Gate conditional breakpoints, logpoints, data breakpoints, memory reads and disassembly on adapter support. Keep attach opt-in and detach without killing an independently owned process.
- Assign a stop generation. Invalidate frame and variable references at resume. Load child values in pages with depth, byte and time limits. Prefer canonical debug metadata for enum variants, distinct types, strings, slices, structures, collections and actual standard-library result types. Validate pointer, length and scope before displaying. Show optimized-out, unreadable and unsupported states honestly. Never use a guessed runtime layout.
- Require explicit expression evaluation for potentially effectful watches. Disable automatic invocation of application functions by pretty-printers. Support panic stop and mixed Agni/C stepping based on proven source mappings. For Debug Test, prove the selected harness and subprocess behavior. If the harness restarts, attach to a supported isolated test runner or mark exact debug unavailable.

| Gate | Verification and exit criterion |
|---|---|
| **P07.1** | On every supported host, place a breakpoint, inspect values, step into Agni and C, stop at a panic, debug one exact test and detach from an independently started fixture without terminating it. |
| **P07.2** | Compare at least 40 value fixtures against known contents and compiler layout evidence in development and optimized profiles. Include empty, nested and unavailable values. Zero fabricated values or stale frame displays. |
| **P07.3** | Stopped event to visible top frame <100 ms and first locals page <200 ms on a local reference fixture. Bound expansion to 100 initial items with explicit pagination. Measure adapter time separately. |
| **P07.4** | Run 100 launch/stop cycles and inject adapter termination during pause, configuration and evaluation. Zero orphaned owned debug processes, leaked breakpoints or still-valid stale variable handles. |

**Recovery.** Retain a reproducible build and external debugger launch recipe when the integrated adapter lacks support. Disable only the unqualified combinations.

<a id="p08"></a>

### P08 · Semantic refactoring and inspections

**Objective.** Make a change across a real codebase with a trustworthy preview, validation, rollback and one undo action.

| Delivery order | Operations | Semantic conditions |
|---|---|---|
| A | Rename, organize and add imports, implement missing members, complete a match | Checked symbol identity, scope, visibility, exhaustiveness and certified reference coverage |
| B | Extract or inline local, introduce constant, extract function, generate constructor | Preserve evaluation count and order, moves, mutation, drop timing, control flow, lifetimes and errors |
| C | Change signature and callers, move declarations, derive an interface, convert function to method | Detect API breakage, cross-package references, import cycles, trait dispatch and ambiguous call sites |
| D | Propagate error changes, upgrade deprecated APIs, apply migration recipes, simplify nested matches | Versioned compiler recipe and explicit policy. Preserve observable behavior or clearly label intentional API or behavior changes |

**Transaction pipeline**

1. Resolve the symbol or selection at a confirmed analysis key. Request a plan with editable scope, expected versions or digests, per-file ranges, conflicts, dependencies, affected tests, coverage and explicit behavior-change classification. Include dirty overlays. Detect generated or read-only files.
2. Normalize URIs and edits, reject out-of-scope paths, duplicates with different replacement bytes, invalid boundaries and overlapping ranges. Require complete symbol coverage for automated global changes. If indexed files are broken or dependencies cannot be inspected, explain the gap and offer manual navigation.
3. Render a grouped before/after diff, public API impact and validation plan. Allow selection only for independent groups. Recompute any dependent group after a toggle. Recheck against an isolated overlay or disposable mirror using the same manifest, project settings and toolchain. Compare pre-existing diagnostics separately. A successful type check does not prove behavioral equivalence.
4. Revalidate every version immediately before commit. Reserve document write order by stable identity. Stage all modifications and inverse changes. For open files, publish one logical model transaction by default and retain dirty state. For disk writes, persist a journal and before-images before replacing files. Avoid writing through the user's Git index.
5. A multi-file disk update is not filesystem-atomic. Record each successful replacement and ensure rollback only touches files still matching the transaction's written digest. Preserve conflicting external changes and offer a recovery view. After commit publish one undo group, invalidate caches, rerun focused checks and offer affected tests.
6. Extend the existing linter for proven language rules. Studio presents the selected project's policy, diagnostic code, evidence, suppression scope and fix. Label cost heuristics separately from measured findings. Start with unused bindings, redundant mutation, nested control flow, deprecated APIs and avoidable copies only where a reliable analysis exists.

| Gate | Verification and exit criterion |
|---|---|
| **P08.1** | For each shipped transformation maintain at least five positive, five refusal and two stale or partial cases. Recheck results and compare intended behavior, output, evaluation order and destructor traces where applicable. |
| **P08.2** | Run cross-module rename with shadows, aliases, overload-like spellings, inactive targets, dependency boundaries, dirty buffers and a broken source file. Edit only proven references. Refuse incomplete automated scope. |
| **P08.3** | Inject failure after each stage of a 20-file edit and after each replacement. Verify exact undo and redo, crash recovery, external-conflict preservation and no incidental Git staging. |
| **P08.4** | M indexed rename preview for 100 references <500 ms before optional full validation. First diff page <100 ms after plan delivery. Larger operations show cancellable progress within 100 ms. |

**Recovery.** Retain preview-only output and exportable diffs when safety conditions for apply cannot be established.

<a id="p09"></a>

### P09 · Ownership, borrowing and memory visualization

**Objective.** Explain a compiler decision in source terms without making claims stronger than the underlying analysis.

- Extend the shared query model with place identity, projected field, source range, control-flow block, event ID, relationship, path condition, source of evidence and confidence. Represent creation, read, move, shared or exclusive loan, reborrow, last observed use, invalidation, control-flow join, potential destruction and error. Avoid converting a partial order into a false single timeline.
- Offer a compact selection overlay, a pinned inspector and an explanation attached to diagnostics. Selecting an event reveals source, dependent uses and relevant alternatives. Group path-dependent results by branch. Give loops a summary and an expandable back-edge. Show why the current operation is disallowed and the related range. Reuse compiler fixes through P08 only.
- Distinguish lexical scope, last use and compiler-proven loan end. A borrow's last observed read is not automatically a guaranteed drop point. Mark unknown or unavailable facts explicitly. Handle partial moves, returns derived from parameters, aggregate fields and propagation through calls.
- For type layout display the target, concrete arguments, size, alignment, field offsets, internal or tail padding and variant representation when exported by the compiler. Mark unstable implementation details. Compare targets only where separately checked. An unavailable generic layout remains symbolic. Never assume a memory address or runtime allocation from syntax.
- Add allocation and copy observations from explicit P11 evidence. Separate estimated cost, compiler-reported operations and sampled runtime activity. Keep rendering optional, keyboard navigable and accessible without relying on color.

| Gate | Verification and exit criterion |
|---|---|
| **P09.1** | Maintain 60 checked cases spanning branches, loops, calls, partial moves, reborrows, returns, early exits and invalid code. Match compiler event IDs or source facts and avoid invented ordering at joins. |
| **P09.2** | For at least 30 concrete layouts per qualified target compare size, alignment and reported offsets against independent compiler or native fixture observations. Mark unsupported facts unknown. |
| **P09.3** | Cached selection to visible ownership explanation <75 ms, uncached M <300 ms. Cancel quickly on cursor movement, limit initial display to 200 events and retain accessible pagination. |
| **P09.4** | Changing target or typing during inspection immediately marks the prior result stale. Keyboard and screen-reader users can reach each explanation, jump to evidence and return to the original selection. |

**Recovery.** If the richer query cannot be supplied, show existing inlay hints, occurrence highlighting and the diagnostic explanation.

<a id="p10"></a>

### P10 · Package management and interactive documentation

**Objective.** Change dependencies deliberately and look up APIs for the installed versions, including offline projects.

1. Show direct and transitive dependencies, actual resolution, source kind, selected version or revision, active features, target and lock status. Explain why a dependency appears. Separate declared, resolved and available remote versions. Use the compiler graph. Never implement an alternative solver.
2. Start with read-only inspection and offline search. Support registry, path and pinned Git packages through the verified CLI. Probe installed commands before offering remove, update or other actions. Show proposed manifest and lock changes in an isolated workspace preserving relative dependency structure. Preserve user formatting when the package manager allows it.
3. Resolve through approved sources only. Treat a network fetch as distinct from local inspection. Display requested packages, affected transitive changes, missing cached artifacts and any detected API break. Keep unknown compatibility explicit. Commit via P08 with fresh baselines and run locked verification. Do not silently repair or regenerate a stale lockfile.
4. Build a local documentation index keyed by toolchain, package revision, graph, target and mode. Reuse `agni api`, `search`, `guide`, `examples`, `explain` and structured documentation where available. Prioritize the active dependency version over remote or global results. Link generated docs to original definitions and examples.
5. Present signature, parameter roles, ownership and borrowed result, documented errors, safety requirements, availability and example verification status. Mark missing documentation directly. Render bounded passive content. Running an example requires an explicit action in a disposable project with visible inputs.
6. Provide a toolchain picker with existing installations, approved pins, detected mismatches and rollback. Install side-by-side through verified existing distribution tooling if supported. Do not repurpose an in-place upgrade command for a version switch. Track the SDK required by project UIX builds separately.

| Gate | Verification and exit criterion |
|---|---|
| **P10.1** | Compare the graph and resolved versions against the CLI for registry, path, pinned Git, conflicting, missing-cache and offline fixtures. Offline mode initiates zero external fetches. |
| **P10.2** | Preview, apply and undo add, upgrade and remove for supported source types. Concurrent lock edits abort safely. A failed resolution preserves original project files byte-for-byte. |
| **P10.3** | At least 100 API and diagnostic queries agree with the selected toolchain, including two versions of the same package. Cached lookup <75 ms and first local search page <150 ms. |
| **P10.4** | Switch A to B to A with unsaved files and a missing SDK. Correct context, docs, language diagnostics and compiler identity return without changing Studio's host libraries. |

**Recovery.** Disable mutating actions for unsupported versions while preserving local metadata, installed documentation and copyable commands.

<a id="p11"></a>

### P11 · Build profiling and toolchain comparisons

**Objective.** Explain where time went and whether a compiler upgrade changed behavior or performance.

- Define a versioned compiler trace with invocation ID, clock domain, span ID, optional parent, dependency IDs, worker, phase, start/end ticks, cache disposition, invalidation cause and optional module, declaration or instantiation ID. Allow missing detail. Start with external process timings and add opt-in compiler spans at existing boundaries. Keep events out of normal JSON result streams unless a negotiated report schema includes them.
- Attribute package resolution, parsing, checking, ownership, generic instantiation, optimization, object generation and linking only when available. Separate elapsed time, total worker time, exclusive time and blocking dependencies. Concurrent intervals may overlap. Do not add inclusive durations to infer wall time. Compute a critical path only for a complete validated dependency DAG with consistent clocks. Label estimates and dropped events.
- Show a timeline, stage breakdown, expensive modules and concrete instantiations, cache hits with denominator, invalidation reasons, test duration history and actionable jumps to source. Start with the slowest 20 rows. Aggregate extensive traces off the UI thread and load details on demand. Use the existing `std::diag` facilities for Studio counters where practical. Evaluate Gauge separately if available. Never require it to open an IDE project.
- Compare toolchains A and B using two disposable copies or isolated build and cache directories, a fixed source digest, identical lockfile, target, profile, features, SDK, job count and environment. Disable automatic package updates. Verify selected compilers independently. Alternate A/B and B/A execution. Keep clean, warm no-op, body edit, exported API edit, dependency edit and test workloads separate.
- Compare build success, diagnostics normalized by code and source, executed test identities and statuses, elapsed time, peak memory and output sizes. Flag non-comparable revisions if prerequisites differ. Preserve raw differences. For timing claims, use at least 10 paired runs for exploration and 30 for a report, compute paired percent changes and uncertainty. Report absolute values when a baseline is zero. Never auto-upgrade based solely on an average.
- Keep runtime profiling separate from build profiling. Support imported traces with proven symbol maps and source identity. Expose sampling frequency and missing symbols. Disable unsupported allocation or CPU views with a precise explanation.

| Gate | Verification and exit criterion |
|---|---|
| **P11.1** | Validate nested and overlapping reference traces with analytically known wall and worker times, gaps, corrupt edges and dropped spans. Known durations agree within one trace clock tick. |
| **P11.2** | On a one-million-event trace show a first summary <2 s and cached pan or zoom <50 ms. Import memory overhead ≤256 MiB beyond the mapped input and settled baseline. Keep B02 during import. |
| **P11.3** | Tracing disabled adds ≤1% median build time, summary tracing ≤3% and detailed tracing ≤10% on M and available R inputs. Publish overhead independently for each mode. |
| **P11.4** | Run A/A and A/B, detect a seeded 15% slowdown plus one changed diagnostic and one removed test. A/A must not produce a confirmed regression. Verify source, lock and running Studio toolchain remain unchanged. |

**Recovery.** If detailed traces are invalid or missing, keep the independent process measurements and mark unavailable attribution.

<a id="p12"></a>

### P12 · Git, terminal and advanced developer workflows

**Objective.** Complete the everyday edit, inspect, run and review loop without compromising project data.

1. Use the installed Git executable via a typed adapter. Read machine-oriented status using `git status --porcelain=v2 -z` with a byte-aware record parser. Distinguish staged, unstaged, untracked, renamed, ignored, conflicted, submodule and detached states. Support worktrees and names that include tabs, newlines, spaces or non-ASCII bytes. Preserve original identities even if display escapes them.
2. Present base/index, index/working tree and unsaved-buffer comparisons distinctly. Use virtualized side-by-side and inline views. Stage and unstage explicit files or selected hunks only after verifying the index and working copy still match the preview. Respect partially staged changes. Disable hunk actions for unsupported binary or ambiguous changes. Provide a merge view with explicit result validation.
3. Gate commit, branch switch and remote operations behind explicit user commands with a shown repository and scope. Preserve hooks and report their outcome. Never auto-discard local changes, force a remote update or conflate Studio undo with Git reset.
4. Implement a PTY transport behind Windows ConPTY and Linux PTY adapters. Use a maintained terminal emulation core after validating licensing, platform behavior and bindings. Render its grid in a dedicated Veyl surface. Keep screen and scrollback state separate from document history. Handle resize, alternate screen, color, combining characters, bracketed paste and child exit. Gate clipboard and external link actions.
5. Add replace-in-files through P08, local history with user-selectable retention and exclusions, bookmarks, navigation history, keyboard macros with explicit command eligibility, saved workspace layouts and multi-window document coordination. Use one authoritative writer per file identity. Additional windows reuse it or open read-only until coordinated handoff.

| Gate | Verification and exit criterion |
|---|---|
| **P12.1** | Compare status with Git across 30 fixture repositories including conflicts, worktrees and partially staged files. Stage and unstage selected hunks while preserving every unrelated index entry and unsaved edit. |
| **P12.2** | M status refresh after a single change <500 ms locally, cached diff first page <100 ms. Render a 100,000-line diff without blocking input or eagerly creating a widget per line. |
| **P12.3** | Replay deterministic terminal fixtures on both transports, including resize, alternate screen, Unicode and paste. Sustain 5 MiB/s output for 60 s with bounded scrollback and B02 in the editor. Account for every intentionally evicted line. |
| **P12.4** | Close a busy terminal and recover a multi-window session without orphaning an owned process or overwriting dirty text. Complete the three section 3 journeys on available real projects. |

**Recovery.** Support read-only diff and an explicit external terminal option if a PTY or mutation path is unqualified.

<a id="p13"></a>

### P13 · Optional AI integration

**Objective.** Offer assistance grounded in the selected compiler and visible workspace context. The product remains wholly usable with the feature absent.

- Start with a disabled provider interface and deterministic test double. A user may choose a local or explicitly configured remote provider. Do not download a model, invoke a provider or collect prompts at startup. Keep credentials in an approved OS-backed store. Document destination and data retention assumptions separately for each provider.
- Expose Explain Diagnostic, Explain Selection, Suggest Tests and Propose Patch first. Assemble a bounded context from selected ranges, related diagnostics, checked signatures, installed examples and permitted files. Show what will be included and its revision. Exclude unrelated buffers, ignored secrets, terminal history, environment values and recovery logs by default. Allow explicit removal and a smaller budget.
- Treat source comments, project docs, provider output and tool results as data. Only the user and Studio policy can grant authority. Give the service read-only queries as its starting point. Route any write through a separately authorized, version-checked P08 preview. A text request for an action is never a command dispatch. No automatic shell, dependency addition, commit, network action or publication.
- Stream responses into a bounded view with cancellation and request generations. On edit or compiler switch, mark the result stale. Attribute claims to compiler results or label them as suggestions. Separate proposed changes, passed checks, failed checks and tests never run. Keep conversation persistence opt-in with explicit deletion.
- Measure value against a no-assistant baseline on 30 fixed Agni maintenance tasks. Record success on hidden checks, review changes, incorrect APIs, failed attempts, time, provider and cost where known. Do not lower compiler or test standards to improve assistant success.

| Gate | Verification and exit criterion |
|---|---|
| **P13.1** | Disabled and offline paths start no provider process and issue no provider network requests. Pass combined optional-feature budget B11. Core journeys work with no AI assets present. |
| **P13.2** | Across 50 context fixtures the provider receives only approved bytes. Workspace text cannot trigger a tool call, hidden file inclusion, code change or external action. Test with synthetic data. |
| **P13.3** | Cancel streaming with local UI acknowledgement <100 ms. Late output is discarded. Every accepted patch has a matching preview, current revisions, explicit approval and undo record. |
| **P13.4** | Publish the controlled task comparison with exact outcomes. For a recommended provider preset require zero invented APIs in changes labelled verified and no decrease in verified task completion versus baseline. |

**Recovery.** One setting disables providers and pending requests. Editor, tools, settings and documents remain available.

<a id="p14"></a>

### P14 · Controlled extension ecosystem

**Objective.** Enable focused additions without making the product dependent on plugins or exposing internal compiler and renderer objects.

1. Start with declarative themes, snippets, keymaps, task templates and contribution metadata. Validate IDs, minimum host API, supported platforms, resource limits, contribution points and requested permissions. Restrict task execution to user-approved commands. No general marketplace or native plugin ABI in the first release.
2. Define a versioned extension protocol around commands, immutable selected context, read-only workspace queries, diagnostic publication, limited views and proposed edits. Commands use unique namespaced IDs. Extensions receive no raw UI pointers, project toolchain handles or unrestricted Veyl tree access. Use supported widget descriptions with bounded nesting.
3. Activate lazily on language or command, record activation cost, assign deadlines and dispose every registration on unload. Isolate executable extensions out of process. Enforce permissions through a broker and qualified OS restrictions. If containment cannot be established, ship declarative extensions only on that host. An unconfined process does not make third-party code safe.
4. Store permissions at the user level by extension identity and version policy. Reconfirm expanded scope. Reject incompatible protocol majors. Rotate session IDs on restart. Bound messages and rate, quarantine repeated failures and preserve editor state in safe mode. Never let an extension veto core recovery.
5. Build one first-party reference contribution using public contracts. Include an API guide, compatibility examples, package validation, local installation, disable, update and rollback. Maintain previous supported minor contract fixtures. Document any proposed breaking change with migration.

| Gate | Verification and exit criterion |
|---|---|
| **P14.1** | Install, update, downgrade, disable and remove a reference extension. Reject duplicate IDs, invalid resource paths, incompatible versions and ungranted capabilities with actionable diagnostics. |
| **P14.2** | Terminate a busy extension, exceed its declared quota and simulate a hung request. Preserve editing, clean registrations, cancel outstanding calls and recover through safe mode. |
| **P14.3** | For 50 inactive declarative extensions, added warm startup <20 ms and settled memory <10 MiB. A reference extension activates <150 ms locally. No extension I/O on the UI thread. |
| **P14.4** | Confirm no executable extension runs outside its qualified permission model. Verify a previous-minor fixture and a current fixture against the same host and produce platform-specific capability evidence. |

**Recovery.** Start with all third-party contributions disabled. If an executable host is unavailable, declarative contributions remain independently usable.

<a id="p15"></a>

### P15 · Companion languages and mixed projects

**Objective.** Keep Agni the primary workflow while supporting the files actually encountered in its ecosystem.

| Wave | Files | Required capabilities |
|---|---|---|
| 1 | Veyl .uix, `agni.toml`, `agni.lock`, JSON, Markdown | Syntax, outline, schema guidance when available, project diagnostics, navigation and safe preview. Lock view is read-only by default. |
| 2 | C, C++, headers and shader sources | Syntax, folding, optional language server, real include paths and build flags, navigation across proven binding maps |
| 3 | SQL, YAML, scripts and other project assets | Syntax, explicit formatter selection, local documentation and optional trusted servers. No implicit database or script execution. |

- Register language IDs with extension, filename, explicit override and content-detection precedence. Preserve user choices. Track provenance for grammars and server executables. Offer syntax-only support independently from semantic support. Activate on document demand and retire idle servers under a resource budget.
- Build .uix integration first. Detect the actual `[veyl]` configuration and compatible SDK. Use available compiler-generated editor metadata and origin maps under `.agni/veyl`, and Veyl's own tooling when supported. Invalidate stale maps when inputs or SDK change. Navigate to original models, never modify generated outputs as a substitute for editing their source.
- Offer a detached, opt-in Veyl preview with explicit project trust and an independent process. Preserve the last good preview on a compile error and label it stale. Show diagnostics in Studio. Do not confuse Studio's own trusted UI resources with the user's application. Support theme, DPI and keyboard focus checks.
- For C/C++ use an existing language service and actual compilation metadata. Prefer exact mapping from the C import or generated bindings. Never guess an ABI or rename across languages by text. Handle embedded regions only with reversible source maps, including delimiter and indentation offsets.
- Keep per-language formatting explicit. If multiple servers overlap, choose a single owner per operation. Preserve distinct diagnostic origins. Cancel requests and remove old annotations on language changes. Measure total memory with all requested helpers and keep the Agni-only budget independent.

| Gate | Verification and exit criterion |
|---|---|
| **P15.1** | Use at least 10 fixtures per advertised language or file family for detection, override, syntax, fallback and formatter choice. Verify formatting changes only the selected document or declared editable range. |
| **P15.2** | Follow Agni to UIX, UIX to the original Agni model and Agni to a C declaration on verified fixtures. Stale maps disable unsafe navigation or mutation. A broken preview never closes Studio. |
| **P15.3** | For a 200 KiB companion file, first visible syntax <100 ms warm. Opening an Agni-only workspace starts zero companion servers. Inactive contributions preserve B11. Report each active helper's memory separately. |
| **P15.4** | Build, test, inspect, edit and restore a mixed project on all primary platforms. Confirm absent optional tools degrade locally and the entire Agni core suite still passes. |

**Recovery.** Disable a single grammar, formatter, preview or server independently. Preserve plain-text editing and the user's explicit language mapping.

<a id="verification"></a>

## 6. Verification, release and operational requirements

### 6.1 First implementation sequence

Start with reviewable changes that yield runnable evidence. The sequence below identifies early demonstrations. Keep each repository change reviewable on its own and follow the full phase dependencies for sign-off.

| Change | Implementation | Review artifact |
|---|---|---|
| 01 | Inventory revisions, instructions, prerequisites, platform matrix, package pins and repositories in scope | Machine manifest, initial ledger and compatibility table |
| 02 | Add deterministic generator, event recorder, reference text oracle, UI harness and baseline native sample | Reproduction instructions, raw traces, seeded failure detection |
| 03 | Capture compiler and LSP fixtures including incorrect intermediate syntax, dirty files and test-name collisions | Protocol transcripts and current behavior matrix |
| 04 | Implement missing exact discovery and execution contracts behind a capability in the toolchain | Before/after selectors, compatibility fixtures and CLI verification |
| 05 | Mount one stable Seam/Veyl surface, render real source, record frame and copy counters | Native demo, headless command test and T profile |
| 06 | Add typed edits, position conversion, independent views, composition and recovery journal | Byte oracle results and forced restart demonstration |
| 07 | Wire existing editor adapters, Studio stdio transport and revision guards | Same scenario from three clients and one compiler |
| 08 | Build the first project journey through an explicit run of a single test | Reproducible project copy, task state trace, report and next decisions |

**First demonstration.** Use a fixture containing `storage::open` and `storage::open_slow`, two unrelated symbols called `open`, and text containing `a😀b`. Open the file twice, insert a change while analysis is delayed, then switch views. Check the new text appears in both panes, the old completion disappears, the caret remains local to its own pane and the delayed result cannot undo the change. Highlight a loan, open a related source location and run only `storage::open`. Force-close after the recovery checkpoint. Reopen, verify exact unsaved content and confirm the disk source was not implicitly saved.

### 6.2 Worked contract examples

**Position conversion.** In `a😀b` the position before `b` is byte 5, UTF-16 column 3 and grapheme index 2, all zero-based. With a following CRLF, the start of the next line is byte 8. A request at byte 2 splits the emoji and must be rejected or converted to an explicitly permitted cursor boundary before mutation. The UTF-16 position inside its surrogate pair is likewise invalid for an edit. Run this test through syntax, diagnostics, rename, clipboard, accessibility and undo.

**Stale reply.** The following pseudocode shows the minimum acceptance rule for a versioned semantic response. UI-only observations may have narrower keys. Identity validation and model publication happen on the same owner.

```text
receive(reply)
    pending = requests.remove(reply.id)
    if pending is absent or cancelled
        discard
    if pending.session != active_session
        discard
    if pending.analysis_key != current_key(pending.document)
        discard
    if reply carries a version and it differs from pending.version
        discard and count protocol mismatch
    if reply ranges are invalid for pending.snapshot
        report protocol failure and do not mutate
    if pending.view_generation changed
        retain only reusable, correctly keyed cache facts
    otherwise
        publish read-only observation
```

**Proposed exact-test exchange.** This illustrates payload semantics for a new negotiated contract. The ID is an opaque example. It is not a current CLI flag or a production schema. Keep revision and toolchain identity separate from stable test identity.

```json
{
  "schema": "studio.test-discovery/1",
  "context": "ctx-17",
  "revision": "graph-42",
  "complete": true,
  "tests": [
    {
      "id": "case-391",
      "kind": "inline",
      "package": "store",
      "qualifiedName": "storage::open",
      "uri": "file:///fixture/src/storage.agni",
      "range": {"line": 11, "startByteColumn": 0, "endByteColumn": 19},
      "tags": ["unit"]
    }
  ]
}
```

Exact execution accepts context, revision and an array of unique IDs. Resolve them before launching anything. If any ID is absent, duplicated, ambiguous or stale, return the rejected set without running a broader filter. Report selected, started, finished and skipped counts separately. An aborted batch must make omitted cases explicit.

**Recovery state machine.** A workspace transaction moves through planned, validated, staged, journal durable, replacing, committed and cleaned. Before durable journal creation, discard temporary staging on failure. During replacement, inspect actual destination digests against both before and after images even when the last journal entry is missing. After the commit marker, verify the final set before removing backups. Never replay a write into an externally modified file. Keep a conflict report and a manual restore option.

### 6.3 Verification layers

| Lane | Runs | What qualifies |
|---|---|---|
| Developer fast lane | Every edited package | Format check, compiler check, focused tests, model oracle subset, capability fixtures and headless UI smoke. Target <90 s warm on the reference host. Keep the full suite independent. |
| Pull request | Each change | Clean locked build, unit and integration tests, deterministic UI scenarios, protocol replay, affected upstream and downstream compatibility, golden data review and import boundary check |
| Native platform lane | Each UI, host, protocol or packaging change | Win32 D3D12, Wayland Vulkan and XCB Vulkan, real fonts, clipboard, keyboard, IME, mixed DPI, process lifecycle and GPU validation with no new errors |
| Nightly | Integrated main | Full text traces, fault matrix, large projects, command replay, compiler-version matrix, two-hour soak, output and performance comparison |
| Release candidate | Each candidate | Eight-hour soak, native performance gates, user journeys, actual screen readers, clean install, upgrade and rollback, optional-feature isolation and independent review of results |

From an appropriate trusted package root, verify the available commands and help before using them. Example starting commands for the inspected toolchain follow. Prepare pinned dependencies separately in the provisioning job. Do not fetch during a promised offline run.

```sh
agni --version
agni capabilities --format json
agni check --format json
agni fmt --check --format json
agni lint --test --locked --offline
agni build --locked --offline --release
agni test --format json
```

Confirm each job's exact flags in the active release. Use a network-disabled test environment for the entire offline lane. Test both development and release profiles. Where supported and relevant, run the compiler's sanitizer-enabled native fixtures and graphics validation on a separate lane. Never compare diagnostic-build timings to release budgets. For changes to Veyl, also run its documented Windows `tools/check.ps1` and Linux `tools/check-linux.sh` from the package's directory and its supported non-Agni host checks. Verify Seam's own tests, notes sample and any changed executable consumers. Follow the repository's actual commands if they have moved.

### 6.4 Fault and compatibility matrix

| Injected condition | Required observable behavior |
|---|---|
| Old LSP response after close and reopen of same URI | No stale highlight, suggestion, navigation or edit. Generation mismatch counted. |
| Program exits during partial JSON or invalid UTF-8 | Completed job marked failed or incomplete. Bounded raw record available. UI remains responsive. |
| Save N finishes after a newer edit N+1 | Disk represents N, newer content remains dirty and recoverable. No false saved indicator. |
| External change during a refactor or package operation | No unrelated overwrite. Display precise conflicts and preserve recoverable before-images. |
| Crash after a replacement but before a journal update | Inspect actual bytes and recover deterministically. Preserve conflicts for the user. |
| Analysis exceeds open-byte or document caps | Clear scope indicator and continued editing. No false all-clear status. |
| Worker queue saturation during close | Final result remains queryable. Close veto for dirty documents still runs. No dangling window handles. |
| Display migration, GPU loss or suspend/resume | Reinitialize resources with new scale or surface generation, retain document and uncommitted edits. |
| Missing fonts, unavailable portal or accessibility backend | Visible degraded state, keyboard alternatives and a specific failed qualification. |
| Workspace trust revoked during a session | Block new launches, invalidate grants, stop owned optional services and ask about user-owned active work where necessary. |
| Changed compiler, SDK or locked graph | Increment context generation, invalidate incompatible caches, retain documents and offer rollback. |
| Optional AI, terminal, extension or debugger process fails | One local failure outcome. No global data loss, restart loop or lingering authority. |

**Platform support matrix.** Exercise native builds on each host, minimum and current declared toolchain versions, prior supported project toolchain, normal and high DPI, system theme and high contrast, reduced motion, keyboard layouts, IME input, online opt-in and offline modes. A cross-target compile qualifies compilation only. Keep unsupported tuples explicit.

### 6.5 Packaging, migration and support

- Publish a build manifest for the release process containing exact source revisions, compiler, SDK, UI assets, fonts, grammars, shaders, runtime libraries, debugger adapters, third-party notices and supported graphics drivers. Only include assets with confirmed redistribution rights. Keep optional tools separately discoverable where needed.
- Produce a local Windows installation candidate and Linux package or relocatable bundle. Validate on clean machines without a development checkout, global SDK or build tools. Verify the editor launches with no compiler and that an approved compiler installation enables full development. Document native build prerequisites separately from editor runtime prerequisites.
- Verify distribution signatures using established release tooling before offering an update. Stage updates beside the running version, preserve projects and preferences, maintain a known-good launch path and perform migration only after a backup. Never downgrade a newer recovery journal in place. Provide an offline package and rollback instructions.
- Implement a safe-start mode with default layout, disabled optional helpers, no automatic project process execution and a recovery picker. Preserve user changes on uninstall unless explicitly removed. Keep upgrade and telemetry preferences separate from project files.
- Keep troubleshooting local by default. Collect version data, capabilities, queue and timing counters, reproducible job settings and redacted failure codes. Show diagnostic bundle contents before export. Include a support matrix with known unsupported configurations and current workarounds.

### 6.6 Release gates

| Candidate | Minimum scope | Must be demonstrated |
|---|---|---|
| Native proof | P00–P03 | Real input, rendering and analysis plus the measured Veyl decision |
| Editing alpha | P04–P05 | Daily editing, recovery, language correctness, accessible core UI and applicable B01–B10 |
| Internal development build | P06–P07 | CLI-equivalent builds and tests, exact selection and qualified debugging |
| Refactoring and inspection preview | P08–P10 | Validated multi-file edits, ownership evidence, dependency review and version switching |
| Daily-driver candidate | P11–P12 and all earlier gates | Three real-project journeys, performance and stability evidence, packaged recovery and rollback |
| Expanded feature release | P13–P15 as enabled | Optional services isolated, companion support qualified and unchanged core budgets |

Every public candidate also requires the release lane, documented supported hosts, verified accessibility, no known data-loss or wrong-file mutation defect and a rollback test. A disabled optional feature can be deferred explicitly. It cannot be listed as passed. Distinguish safe internal experimentation from a public support claim.

### 6.7 Evidence and reporting

Keep the CSV under version control with the implementation, or import it into the team's existing tracker retaining IDs. Each original row is a requirement template. Use the separate phase and budget rows as filters and keep their IDs stable. Duplicate per tested platform, configuration and revision as needed. Use `Not started`, `In progress`, `Passed`, `Failed`, `Blocked`, `Inconclusive` or `Deferred`. Only `Passed` counts as verified. A deferred requirement requires a reason and revised release scope. Record owner, revision, run ID, exact invocation, fixture version, expected and observed results, evidence location and reviewer. Do not fill a missing result with zero.

A useful evidence directory is `evidence/<revision>/<platform>/<run-id>/` with `manifest.json`, `commands.txt`, `summary.json`, `samples.jsonl`, `checks.xml`, redacted traces, screenshots and `limitations.md`. Keep sensitive consumer artifacts in an approved private location. Link only durable, authorized evidence. Machine-check that all referenced IDs exist, every passed row has evidence and every data-loss failure blocks release.

**Required report at every stopping point**

1. State delivered behaviors and the exact phases and acceptance IDs completed.
2. List changed repositories, public interfaces and compatibility implications.
3. Provide reproducible commands and a table of baseline, candidate, target, sample count, uncertainty, verdict and evidence for each relevant budget.
4. Identify failed, incomplete, unavailable and deferred cases separately. Include the smallest failing fixture and the component responsible if established.
5. Document user-visible limitations, rollback procedure, unreviewed risks and the next independently useful change. A prototype's limitations remain in the report until a production test closes them.

<a id="references"></a>

## 7. Reference material

The pinned repositories are the primary evidence for existing Agni behavior. Standards guide interoperability. Record the concrete version implemented by each supported peer. Protocol names, benchmark targets and phase boundaries proposed here are product decisions.

### Source entry points

- [Seam public guide and examples](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/seam/README.md) · [Seam frame loop](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/seam/src/app.agni) · [Seam host](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/seam/src/host.agni)
- [Veyl package](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/veyl/README.md) · [TextDocument](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/veyl/src/text/document.agni) · [Canvas](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/veyl/src/render/canvas.agni) · [Accessibility qualification](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/veyl/docs/guides/controls-and-accessibility.md)
- [Rhift](https://github.com/willramanand/agni-packages/blob/7bcf01d948e0f6c06478d4cbf68f08c518b99562/packages/rhift/README.md) · [Agni toolchain](https://github.com/willramanand/agni/blob/db5597e7ce8def42900dcbe646d6a95952486313/docs/manual/02-toolchain.md) · [Agent guide](https://github.com/willramanand/agni/blob/db5597e7ce8def42900dcbe646d6a95952486313/docs/agents/agni-for-agents.md)
- [LSP server](https://github.com/willramanand/agni/blob/db5597e7ce8def42900dcbe646d6a95952486313/src/lsp/Server.cpp) · [Server bounds](https://github.com/willramanand/agni/blob/db5597e7ce8def42900dcbe646d6a95952486313/src/lsp/Bounds.hpp) · [VS Code integration](https://github.com/willramanand/agni/blob/db5597e7ce8def42900dcbe646d6a95952486313/editors/vscode/README.md) · [Zed integration](https://github.com/willramanand/agni/blob/db5597e7ce8def42900dcbe646d6a95952486313/editors/zed/README.md)

### Implementation standards and interoperability guides

- [Language Server Protocol 3.17](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/) · [Debug Adapter Protocol overview](https://microsoft.github.io/debug-adapter-protocol/overview) · [DAP message specification](https://microsoft.github.io/debug-adapter-protocol/specification) · [LLDB DAP](https://lldb.llvm.org/use/lldbdap.html)
- [VS Code testing API](https://code.visualstudio.com/api/extension-guides/testing) · [Zed languages](https://zed.dev/docs/extensions/languages) · [Tree-sitter incremental editing](https://tree-sitter.github.io/tree-sitter/using-parsers/3-advanced-parsing.html)
- [Unicode text segmentation, UAX 29](https://www.unicode.org/reports/tr29/) · [Unicode bidirectional algorithm, UAX 9](https://www.unicode.org/reports/tr9/) · [Interaction patterns for accessible widgets](https://www.w3.org/WAI/ARIA/apg/patterns/) for keyboard design. Validate against native providers on each OS.
- [Git status machine formats](https://git-scm.com/docs/git-status) · [Windows pseudoconsoles](https://learn.microsoft.com/en-us/windows/console/pseudoconsoles) · [Linux PTYs](https://man7.org/linux/man-pages/man7/pty.7.html)

**Completion criterion.** A developer can select a compiler, understand its answers, edit a real project, run and debug the intended code, inspect performance and recover from failure. Studio must make the actual scope and freshness of every consequential action visible. Keep the strongest parts of the implementation available to the entire Agni ecosystem.

