import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import {
    LEGACY_SUBSTRING_LABEL,
    EXACT_TEST_CAPABILITY,
    ClientLifecycleController,
    buildDiagnosticExplainAction,
    buildExactTestAction,
    buildInlayHintConfig,
    buildLegacyTestAction,
    processCachedResponse,
    reconcileTestTree,
} from "./adapter.mjs";

function percentile(sorted, p) {
    if (sorted.length === 0) return 0;
    const rank = Math.max(1, Math.min(sorted.length, Math.ceil((p / 100) * sorted.length)));
    return sorted[rank - 1];
}

// 1. Optionally verify real cairn/editors/vscode baseline manifest (read-only) when available.
const repoRoot = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")), "..", "..");
const cairnDir = process.env.CAIRN_DIR || path.resolve(repoRoot, "..", "cairn");
const cairnPkgPath = path.join(cairnDir, "editors", "vscode", "package.json");
let cairnVscodeVersion = "unavailable_optional_external";
if (fs.existsSync(cairnPkgPath)) {
    const cairnPkg = JSON.parse(fs.readFileSync(cairnPkgPath, "utf8"));
    assert.equal(cairnPkg.name, "agni");
    assert.equal(cairnPkg.version, "0.4.1");
    assert.equal(cairnPkg.capabilities.untrustedWorkspaces.supported, "limited");
    cairnVscodeVersion = cairnPkg.version;
}

// 2. Test discovery reconciliation by opaque stable_id & removal of obsolete nodes.
const initial = reconcileTestTree(new Map(), [
    { stable_id: "id-open-1", label: "storage::open", package: "app", module: "storage", kind: "inline", uri: "file:///a.agni", line: 10, tags: ["fast"], revision: 1 },
    { stable_id: "id-open-slow-2", label: "storage::open_slow", package: "app", module: "storage", kind: "inline", uri: "file:///a.agni", line: 25, tags: ["slow"], revision: 1 },
    { stable_id: "id-dup", label: "dup", revision: 1 },
    { stable_id: "id-dup", label: "dup2", revision: 1 },
], 1);
assert.equal(initial.nodes.size, 3);
assert.equal(initial.added, 3);
assert.equal(initial.errors.length, 1);

initial.nodes.get("id-open-1").status = "passed";
const updated = reconcileTestTree(initial.nodes, [
    { stable_id: "id-open-1", label: "storage::open", package: "app", module: "storage", kind: "inline", uri: "file:///a.agni", line: 18, tags: ["fast"], revision: 2 },
], 2);
assert.equal(updated.nodes.size, 1);
assert.equal(updated.removed, 2);
assert.equal(updated.updated, 1);
assert.equal(updated.nodes.get("id-open-1").status, "passed");

// 3. Exact test action vs legacy substring label (fail closed on stale/missing capability).
const exactOk = buildExactTestAction(updated.nodes.get("id-open-1"), updated.nodes, [EXACT_TEST_CAPABILITY], 2);
assert.equal(exactOk.ok, true);
assert.deepEqual(exactOk.args, ["test", "--exact-id", "id-open-1", "--no-cache"]);

const exactStale = buildExactTestAction(updated.nodes.get("id-open-1"), updated.nodes, [EXACT_TEST_CAPABILITY], 3);
assert.equal(exactStale.ok, false);
assert.equal(exactStale.error, "stale_revision");

const exactNoCap = buildExactTestAction(updated.nodes.get("id-open-1"), updated.nodes, [], 2);
assert.equal(exactNoCap.ok, false);
assert.equal(exactNoCap.error, "capability_unavailable");

const legacy = buildLegacyTestAction("open");
assert.equal(legacy.mode, "legacy_substring");
assert.equal(legacy.scopeLabel, LEGACY_SUBSTRING_LABEL);
assert.ok(legacy.label.includes("Legacy group filter"));

// 4. Restricted mode, crash no-restart-loop, single-process dedup, zero keystroke CLI spawn.
const ctrl = new ClientLifecycleController();
const r1 = ctrl.evaluateStart({ trusted: false, serverEnabled: true, executableFound: true, serverSupportsLsp: true, contextKey: "ctx1" });
assert.equal(r1.action, "syntax_only");
assert.equal(r1.spawned, false);

const r2 = ctrl.evaluateStart({ trusted: true, serverEnabled: true, executableFound: false, serverSupportsLsp: true, contextKey: "ctx1" });
assert.equal(r2.action, "missing_executable");
assert.equal(r2.restartAction, "DoNotRestart");

const r3 = ctrl.evaluateStart({ trusted: true, serverEnabled: true, executableFound: true, serverSupportsLsp: true, contextKey: "ctx1", compatibleVersion: false });
assert.equal(r3.action, "incompatible_version");

// W07: unsupported subcommand (serverSupportsLsp: false) must not restart-loop.
const r3b = ctrl.evaluateStart({ trusted: true, serverEnabled: true, executableFound: true, serverSupportsLsp: false, contextKey: "ctx1" });
assert.equal(r3b.action, "unsupported_command");
assert.equal(r3b.spawned, false);
assert.equal(r3b.restartAction, "DoNotRestart");

const r4 = ctrl.evaluateStart({ trusted: true, serverEnabled: true, executableFound: true, serverSupportsLsp: true, contextKey: "ctx1" });
assert.equal(r4.spawned, true);
assert.equal(r4.processCount, 1);

const r5 = ctrl.evaluateStart({ trusted: true, serverEnabled: true, executableFound: true, serverSupportsLsp: true, contextKey: "ctx1" });
assert.equal(r5.action, "reuse_existing");
assert.equal(r5.spawned, false);
assert.equal(ctrl.processCount, 1);

assert.equal(ctrl.onKeystroke().cliSpawned, false);
const crashed = ctrl.onServerCrash("SIGSEGV");
assert.equal(crashed.restartAction, "DoNotRestart");
assert.equal(crashed.syntaxUsable, true);
assert.equal(ctrl.restartAttempts, 0);

// 5. Diagnostic explanation action (W20) and inlay hint settings forwarding (W21).
const explain = buildDiagnosticExplainAction({
    code: "E0902",
    uri: "file:///a.agni",
    range: { start: { line: 4, character: 2 } },
    message: "borrow conflict",
    relatedInformation: [{ location: { uri: "file:///a.agni", range: { start: { line: 2, character: 4 } } }, message: "first loan here" }],
});
assert.equal(explain.ok, true);
assert.equal(explain.relatedLocations.length, 1);

const hints = buildInlayHintConfig({ parameterNames: false });
assert.deepEqual(hints, {
    agni: {
        inlayHints: {
            bindingTypes: true,
            parameterNames: false,
            borrowSources: true,
            moves: true,
        },
    },
});

// 6. Client processing benchmark: <15 ms per cached response over 1,000 iterations (P02.3).
const cachedPayload = {
    contextKey: "ctx1",
    revision: 42,
    items: Array.from({ length: 64 }, (_, i) => ({ id: `sym_${i}`, label: `storage::open_${i}`, detail: "fn(): void", kind: "function" })),
};
const samplesMs = [];
for (let i = 0; i < 1000; i += 1) {
    const t0 = performance.now();
    const res = processCachedResponse(cachedPayload, "ctx1", 42);
    const dt = performance.now() - t0;
    assert.equal(res.accepted, true);
    assert.equal(res.count, 64);
    samplesMs.push(dt);
}
// W22: context mismatch rejection.
const wrongCtxRes = processCachedResponse(cachedPayload, "ctx_other", 42);
assert.equal(wrongCtxRes.accepted, false);
assert.equal(wrongCtxRes.reason, "context_mismatch");
// W23: stale revision rejection.
const staleRes = processCachedResponse(cachedPayload, "ctx1", 41);
assert.equal(staleRes.accepted, false);
assert.equal(staleRes.reason, "stale_revision");

samplesMs.sort((a, b) => a - b);
const stats = {
    count: samplesMs.length,
    median_ms: Number(percentile(samplesMs, 50).toFixed(4)),
    p95_ms: Number(percentile(samplesMs, 95).toFixed(4)),
    p99_ms: Number(percentile(samplesMs, 99).toFixed(4)),
    max_ms: Number(samplesMs[samplesMs.length - 1].toFixed(4)),
};
// Spec §4.3 gates interactive budgets at p95; max is logged raw for transparency (never hidden).
assert.ok(stats.p95_ms < 15.0, `p95 client processing exceeded 15ms: ${stats.p95_ms}`);
assert.ok(stats.p99_ms < 15.0, `p99 client processing exceeded 15ms: ${stats.p99_ms}`);

console.log(JSON.stringify({
    status: "PASS",
    suite: "vscode_adapter",
    cairn_vscode_version: cairnVscodeVersion,
    client_processing_ms: stats,
    executed_workflows: [
        "W04", "W05", "W06", "W07", "W08", "W09", "W10",
        "W11", "W12", "W13", "W14", "W15", "W16", "W17",
        "W20", "W21", "W22", "W23", "W24",
    ],
}));
