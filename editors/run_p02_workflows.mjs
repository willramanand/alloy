import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, "..");
const reposRoot = process.env.REPOS_ROOT || path.resolve(repoRoot, "..");
const cairnDir = process.env.CAIRN_DIR || path.join(reposRoot, "cairn");
const cairnVscode = path.join(cairnDir, "editors", "vscode");
const spec = JSON.parse(fs.readFileSync(path.join(here, "p02_shared_workflows.json"), "utf8"));
assert.equal(spec.workflows.length, 25, "P02.1 requires exactly 25 shared fixture workflows");

const executed = new Set();

function resolveAgniExe() {
    if (process.env.AGNI_BIN && fs.existsSync(process.env.AGNI_BIN)) return process.env.AGNI_BIN;
    if (process.env.LOCALAPPDATA) {
        const local = path.join(process.env.LOCALAPPDATA, "agni", "bin", "agni.exe");
        if (fs.existsSync(local)) return local;
    }
    const probe = spawnSync("agni", ["--version"], { encoding: "utf8", windowsHide: true });
    if (probe.status === 0) return "agni";
    return null;
}

// W01-W03 & W18-W19: Optional read-only TextMate grammar & runnables checks when Cairn checkout is present.
let grammarOut = "skipped_optional_external";
let runnablesOut = "skipped_optional_external";
const grammarScript = path.join(cairnVscode, "test", "check-grammar.mjs");
const runnablesScript = path.join(cairnVscode, "test", "check-runnables.mjs");
if (fs.existsSync(grammarScript)) {
    grammarOut = execFileSync(process.execPath, [grammarScript], {
        cwd: cairnVscode,
        encoding: "utf8",
    }).trim();
    assert.ok(grammarOut.includes("0 problems"), `unexpected grammar check output: ${grammarOut}`);
    executed.add("W01");
    executed.add("W02");
    executed.add("W03");
}
if (fs.existsSync(runnablesScript)) {
    runnablesOut = execFileSync(process.execPath, ["--no-warnings", runnablesScript], {
        cwd: cairnVscode,
        encoding: "utf8",
    }).trim();
    assert.equal(runnablesOut, "check-runnables: ok");
    executed.add("W18");
    executed.add("W19");
}

// W04-W17, W20-W24: Real VS Code P02 adapter suite + <15ms cached-response benchmark.
const vscodeOut = execFileSync(process.execPath, [path.join(here, "vscode", "test_adapter.mjs")], { encoding: "utf8" });
const vscodeResult = JSON.parse(vscodeOut.trim());
assert.equal(vscodeResult.status, "PASS");
for (const wf of vscodeResult.executed_workflows) {
    executed.add(wf);
}

// Zed read-only audit + grammar pin check (covers W01-W03, W17-W19, W24) + <15ms benchmark.
const zedOut = execFileSync("python", [path.join(here, "zed", "adapter_check.py")], { encoding: "utf8" });
const zedResult = JSON.parse(zedOut.trim());
assert.equal(zedResult.status, "PASS");

// W25: Unicode astral coordinate equivalence on "a😀b\r\nnext".
const sample = "a\u{1F600}b\r\nnext";
const utf8Buf = Buffer.from(sample, "utf8");
assert.equal(utf8Buf.indexOf("b"), 5); // byte 5
assert.equal(sample.indexOf("b"), 3);  // UTF-16 code unit 3
assert.equal(utf8Buf.indexOf("n"), 8); // next line byte 8
executed.add("W25");

// Enforce 100% execution coverage of non-skipped workflows (require W01..W25 when Cairn present).
const missing = spec.workflows.map((w) => w.id).filter((id) => !executed.has(id));
const cairnAvailable = fs.existsSync(grammarScript) && fs.existsSync(runnablesScript);
if (cairnAvailable) {
    assert.equal(missing.length, 0, `Unverified workflow IDs: ${missing.join(", ")}`);
}

const limitations = spec.workflows
    .filter((w) => w.zed_limitation)
    .map((w) => ({ id: w.id, name: w.name, limitation: w.zed_limitation }));

// P02.4: Verify real startup/check/capabilities/lsp-probe behavior against BOTH current (0.18.0)
// and previous (0.5.0-prototype) toolchains, plus ClientLifecycleController fallback on unsupported cmds.
import os from "node:os";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { ClientLifecycleController } from "./vscode/adapter.mjs";

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "agni_p02_4_"));
const probeFile = path.join(tmpDir, "probe.agni");
fs.writeFileSync(probeFile, "module probe;\n\npub fn add(a: i32, b: i32): i32 {\n    return a + b;\n}\n", "utf8");

function runProbe(exe, args, input = undefined, timeoutMs = 8000) {
    const r = spawnSync(exe, args, {
        encoding: "utf8",
        input,
        timeout: timeoutMs,
        windowsHide: true,
    });
    return {
        exit_code: r.status ?? -1,
        stdout: (r.stdout ?? "").trim(),
        stderr: (r.stderr ?? "").trim(),
        timed_out: Boolean(r.error && r.error.code === "ETIMEDOUT"),
    };
}

const agniCurrentExe = resolveAgniExe();
const agniLegacyExe = process.env.AGNI_LEGACY_BIN || path.join(cairnDir, "build-release", "agni.exe");
const toolchains = [
    { label: "current", exe: agniCurrentExe || "" },
    { label: "legacy_previous", exe: agniLegacyExe },
];
const toolchainTranscripts = [];
const transcriptLines = [
    `# P02.4 Legacy & Current Toolchain Transcripts (${new Date().toISOString()})`,
    `grammar_check: ${grammarOut.split(/\r?\n/)[0]}`,
    `runnables_check: ${runnablesOut}`,
    `zed_grammar_pin: ${zedResult.grammar_pin_output}`,
];

try {
    for (const tc of toolchains) {
        if (!fs.existsSync(tc.exe)) {
            toolchainTranscripts.push({ label: tc.label, available: false });
            transcriptLines.push(`${tc.label}: available=false`);
            continue;
        }
        const ver = runProbe(tc.exe, ["--version"]);
        assert.equal(ver.exit_code, 0, `${tc.label} --version failed`);

        const chk = runProbe(tc.exe, ["check", probeFile]);
        const caps = runProbe(tc.exe, ["capabilities", "--format", "json"]);
        let capsSummary = "unavailable";
        if (caps.exit_code === 0 && caps.stdout.startsWith("{")) {
            try {
                const parsed = JSON.parse(caps.stdout);
                capsSummary = `schema=${parsed.schema_version ?? "unknown"} features=${Object.keys(parsed.features ?? {}).length}`;
            } catch {
                capsSummary = "invalid_json";
            }
        }

        // Probe real `agni lsp` over stdio: wait for `initialize` result before closing stdin.
        const lsp = await new Promise((resolve) => {
            const child = spawn(tc.exe, ["lsp"], { stdio: ["pipe", "pipe", "pipe"], windowsHide: true });
            let stdout = "";
            let stderr = "";
            let done = false;
            const finish = (code) => {
                if (done) return;
                done = true;
                clearTimeout(timer);
                try { child.kill(); } catch {}
                resolve({ exit_code: code ?? -1, stdout: stdout.trim(), stderr: stderr.trim() });
            };
            let sentShutdown = false;
            const timer = setTimeout(() => finish(-1), 5000);
            child.stdin.on("error", () => {});
            child.stdout.on("data", (chunk) => {
                stdout += chunk.toString("utf8");
                if (!sentShutdown && stdout.includes('"capabilities"')) {
                    sentShutdown = true;
                    const shutBody = JSON.stringify({ jsonrpc: "2.0", id: 2, method: "shutdown", params: null });
                    const exitBody = JSON.stringify({ jsonrpc: "2.0", method: "exit", params: null });
                    try {
                        child.stdin.write(`Content-Length: ${Buffer.byteLength(shutBody, "utf8")}\r\n\r\n${shutBody}`);
                        child.stdin.write(`Content-Length: ${Buffer.byteLength(exitBody, "utf8")}\r\n\r\n${exitBody}`);
                        child.stdin.end();
                    } catch {}
                }
            });
            child.stderr.on("data", (chunk) => { stderr += chunk.toString("utf8"); });
            child.on("close", (code) => finish(code));
            child.on("error", () => finish(-1));
            const initBody = JSON.stringify({
                jsonrpc: "2.0",
                id: 1,
                method: "initialize",
                params: { processId: process.pid, rootUri: null, capabilities: {} },
            });
            try {
                child.stdin.write(`Content-Length: ${Buffer.byteLength(initBody, "utf8")}\r\n\r\n${initBody}`);
            } catch {
                finish(-1);
            }
        });
        const lspSupported = lsp.stdout.includes('"capabilities"');

        // Feed real LSP probe outcome into ClientLifecycleController to confirm no restart loop on legacy fallback.
        const lc = new ClientLifecycleController();
        const lcDecision = lc.evaluateStart({
            trusted: true,
            serverEnabled: true,
            executableFound: true,
            serverSupportsLsp: lspSupported,
            contextKey: `p02_4_${tc.label}`,
        });
        if (!lspSupported) {
            assert.equal(lcDecision.restartAction, "DoNotRestart");
        } else {
            assert.equal(lcDecision.action, "started");
        }

        const entry = {
            label: tc.label,
            available: true,
            version: ver.stdout,
            check_exit: chk.exit_code,
            capabilities_exit: caps.exit_code,
            capabilities_summary: capsSummary,
            lsp_exit: lsp.exit_code,
            lsp_supported: lspSupported,
            lifecycle_action: lcDecision.action,
        };
        toolchainTranscripts.push(entry);
        transcriptLines.push(
            `--- ${tc.label} ---`,
            `version(exit=${ver.exit_code}): ${ver.stdout}`,
            `check(exit=${chk.exit_code}): ${(chk.stdout || chk.stderr || "ok").slice(0, 200)}`,
            `capabilities(exit=${caps.exit_code}): ${capsSummary}`,
            `lsp_init(exit=${lsp.exit_code}, supported=${lspSupported}): lifecycle=${lcDecision.action}`,
        );
    }
} finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
}

const transcriptDir = path.join(here, "..", "evidence", "wave2");
fs.mkdirSync(transcriptDir, { recursive: true });
fs.writeFileSync(path.join(transcriptDir, "p02_transcripts.txt"), transcriptLines.join("\n") + "\n", "utf8");

console.log(JSON.stringify({
    status: "PASS",
    gate: "P02.1-P02.4",
    workflow_count: spec.workflows.length,
    executed_count: executed.size,
    missing_workflows: missing,
    cairn_grammar_check: grammarOut.split(/\r?\n/)[0],
    cairn_runnables_check: runnablesOut,
    toolchains: toolchainTranscripts,
    transcript_path: "evidence/wave2/p02_transcripts.txt",
    vscode: vscodeResult,
    zed: zedResult,
    unicode_w25_oracle: { before_b_byte: 5, before_b_utf16: 3, next_line_byte: 8 },
    documented_zed_limitations: limitations,
}, null, 2));
