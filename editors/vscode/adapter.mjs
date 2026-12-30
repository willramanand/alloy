/**
 * Agni Studio P02 VS Code Adapter (pure module, no `vscode` import required for headless verification).
 * Validates and adapts shared P01 compiler service contracts for VS Code without re-implementing
 * name resolution or borrow analysis.
 */

export const LEGACY_SUBSTRING_LABEL = "Legacy group filter (substring match)";
export const EXACT_TEST_CAPABILITY = "test_discovery_exact_v1";

/**
 * Reconciles discovered test nodes by opaque `stable_id`.
 * Removes obsolete nodes on graph change, preserves existing run state for surviving IDs,
 * and rejects duplicate or empty IDs (fails closed).
 *
 * @param {Map<string, object>} currentNodes
 * @param {Array<object>} incomingNodes
 * @param {number} revision
 * @returns {{ nodes: Map<string, object>, added: number, updated: number, removed: number, errors: string[] }}
 */
export function reconcileTestTree(currentNodes, incomingNodes, revision) {
    const errors = [];
    const seen = new Set();
    const next = new Map();
    let added = 0;
    let updated = 0;
    let removed = 0;

    for (const item of incomingNodes) {
        if (!item || typeof item.stable_id !== "string" || item.stable_id.length === 0) {
            errors.push("rejected node: missing opaque stable_id");
            continue;
        }
        if (seen.has(item.stable_id)) {
            errors.push(`rejected duplicate stable_id: ${item.stable_id}`);
            continue;
        }
        seen.add(item.stable_id);

        const prev = currentNodes.get(item.stable_id);
        const node = {
            stable_id: item.stable_id,
            label: item.label ?? item.stable_id,
            package: item.package ?? "",
            module: item.module ?? "",
            kind: item.kind === "program" ? "program" : "inline",
            uri: item.uri ?? "",
            line: Number.isInteger(item.line) ? item.line : 0,
            tags: Array.isArray(item.tags) ? [...item.tags] : [],
            revision: Number.isInteger(item.revision) ? item.revision : revision,
            status: prev ? prev.status : "idle",
            lastExpectedPanic: prev ? prev.lastExpectedPanic : null,
        };
        if (prev) {
            updated += 1;
        } else {
            added += 1;
        }
        next.set(item.stable_id, node);
    }

    for (const oldId of currentNodes.keys()) {
        if (!next.has(oldId)) {
            removed += 1;
        }
    }

    return { nodes: next, added, updated, removed, errors };
}

/**
 * Builds an exact Run/Rerun command if the toolchain advertises exact selection AND the
 * node revision is fresh. Fails closed on stale or ambiguous identity.
 * Never silently downgrades an exact run to a substring filter.
 */
export function buildExactTestAction(node, knownNodes, capabilities, activeRevision) {
    if (!node || typeof node.stable_id !== "string" || !node.stable_id) {
        return { ok: false, error: "invalid_test_id", args: null };
    }
    const matches = [];
    for (const candidate of knownNodes.values()) {
        if (candidate.stable_id === node.stable_id) {
            matches.push(candidate);
        }
    }
    if (matches.length !== 1) {
        return { ok: false, error: "stale_or_ambiguous_identity", args: null };
    }
    const live = matches[0];
    if (typeof activeRevision === "number" && live.revision !== activeRevision) {
        return { ok: false, error: "stale_revision", args: null };
    }
    if (!capabilities || !capabilities.includes(EXACT_TEST_CAPABILITY)) {
        return {
            ok: false,
            error: "capability_unavailable",
            fallbackHint: LEGACY_SUBSTRING_LABEL,
            args: null,
        };
    }
    return {
        ok: true,
        mode: "exact",
        label: `Run Test (exact): ${live.label}`,
        args: ["test", "--exact-id", live.stable_id, "--no-cache"],
        stable_id: live.stable_id,
    };
}

/**
 * Builds a legacy substring-filter action, explicitly labelled with its true group scope.
 */
export function buildLegacyTestAction(filterText) {
    const clean = typeof filterText === "string" ? filterText.trim() : "";
    return {
        ok: true,
        mode: "legacy_substring",
        scopeLabel: LEGACY_SUBSTRING_LABEL,
        label: clean ? `Run Tests matching "${clean}" (${LEGACY_SUBSTRING_LABEL})` : "Run All Tests",
        args: clean ? ["test", clean] : ["test"],
    };
}

/**
 * Builds a diagnostic explanation action linking the checked diagnostic and related borrow/loan locations.
 */
export function buildDiagnosticExplainAction(diag) {
    if (!diag || typeof diag.code !== "string" || !diag.uri) {
        return { ok: false, error: "invalid_diagnostic" };
    }
    const related = Array.isArray(diag.relatedInformation)
        ? diag.relatedInformation.map((r) => ({
            uri: r.location?.uri ?? r.uri ?? "",
            line: r.location?.range?.start?.line ?? r.line ?? 0,
            character: r.location?.range?.start?.character ?? r.character ?? 0,
            message: r.message ?? "",
        }))
        : [];
    return {
        ok: true,
        command: "agni.explainDiagnostic",
        title: `Explain ${diag.code}`,
        code: diag.code,
        primary: {
            uri: diag.uri,
            line: diag.range?.start?.line ?? 0,
            character: diag.range?.start?.character ?? 0,
        },
        message: diag.message ?? "",
        relatedLocations: related,
    };
}

/**
 * Server lifecycle & trust controller ensuring:
 * - Restricted Mode never spawns an executable (syntax editor stays usable).
 * - Missing binary, unsupported command, or server crash transitions to `stopped_no_restart`
 *   with ZERO restart loops (matches VS Code `CloseAction.DoNotRestart`).
 * - Single language-server process per project context fingerprint (no duplicate processes).
 * - Zero per-keystroke CLI spawning.
 */
export class ClientLifecycleController {
    constructor() {
        this.state = "idle"; // idle | syntax_only | running | stopped_no_restart | incompatible
        this.processCount = 0;
        this.activeContextKey = null;
        this.restartAttempts = 0;
        this.warnings = [];
        this.cliSpawnsOnKeystroke = 0;
    }

    evaluateStart({ trusted, serverEnabled, executableFound, serverSupportsLsp, contextKey, compatibleVersion = true }) {
        if (!trusted) {
            this.state = "syntax_only";
            this.processCount = 0;
            this.activeContextKey = null;
            this.warnings.push("Restricted Mode: syntax highlighting active; server not started.");
            return { action: "syntax_only", spawned: false };
        }
        if (!serverEnabled) {
            this.state = "syntax_only";
            this.processCount = 0;
            this.activeContextKey = null;
            return { action: "disabled", spawned: false };
        }
        if (!executableFound) {
            this.state = "stopped_no_restart";
            this.processCount = 0;
            this.activeContextKey = null;
            this.warnings.push("Agni executable not found; syntax highlighting still works.");
            return { action: "missing_executable", spawned: false, restartAction: "DoNotRestart" };
        }
        if (!compatibleVersion) {
            this.state = "incompatible";
            this.processCount = 0;
            this.activeContextKey = null;
            this.warnings.push("Incompatible Agni toolchain version; syntax highlighting still works.");
            return { action: "incompatible_version", spawned: false, restartAction: "DoNotRestart" };
        }
        if (!serverSupportsLsp) {
            this.state = "stopped_no_restart";
            this.processCount = 0;
            this.activeContextKey = null;
            this.warnings.push("Executable lacks `lsp` subcommand; no restart loop.");
            return { action: "unsupported_command", spawned: false, restartAction: "DoNotRestart" };
        }
        // Single-process dedup for identical context fingerprint.
        if (this.state === "running" && this.activeContextKey === contextKey) {
            return { action: "reuse_existing", spawned: false, processCount: this.processCount };
        }
        this.state = "running";
        this.processCount = 1;
        this.activeContextKey = contextKey;
        return { action: "started", spawned: true, processCount: 1 };
    }

    onServerCrash(reason = "exit") {
        if (this.state !== "running") {
            return { restartAction: "DoNotRestart", syntaxUsable: true };
        }
        this.state = "stopped_no_restart";
        this.processCount = 0;
        this.restartAttempts = 0; // explicitly zero automatic retries
        this.warnings.push(`Server stopped (${reason}); syntax highlighting remains active.`);
        return { restartAction: "DoNotRestart", syntaxUsable: true };
    }

    onKeystroke() {
        // Keystrokes route exclusively over the live LSP stdio session; never spawn CLI.
        return { cliSpawned: false, totalCliSpawnsOnKeystroke: this.cliSpawnsOnKeystroke };
    }
}

/**
 * Normalizes inlay hint configuration payload forwarded to `agni lsp` under `agni.inlayHints` (W21).
 */
export function buildInlayHintConfig(raw = {}) {
    return {
        agni: {
            inlayHints: {
                bindingTypes: raw.bindingTypes !== false,
                parameterNames: raw.parameterNames !== false,
                borrowSources: raw.borrowSources !== false,
                moves: raw.moves !== false,
            },
        },
    };
}

/**
 * Processes a cached LSP response payload (simulating client-side projection/rendering prep)
 * with revision validation.
 */
export function processCachedResponse(response, expectedContextKey, expectedRevision) {
    if (!response) {
        return { accepted: false, reason: "empty" };
    }
    if (response.contextKey !== expectedContextKey) {
        return { accepted: false, reason: "context_mismatch" };
    }
    if (response.revision !== expectedRevision) {
        return { accepted: false, reason: "stale_revision" };
    }
    const items = Array.isArray(response.items) ? response.items : [];
    const projected = items.map((it) => ({
        id: it.id,
        label: it.label,
        detail: it.detail ?? "",
        kind: it.kind ?? "function",
    }));
    return { accepted: true, count: projected.length, projected };
}
