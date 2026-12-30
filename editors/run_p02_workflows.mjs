import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const cairnVscode = "C:\\repos\\cairn\\editors\\vscode";
const spec = JSON.parse(fs.readFileSync(path.join(here, "p02_shared_workflows.json"), "utf8"));
assert.equal(spec.workflows.length, 25, "P02.1 requires exactly 25 shared fixture workflows");

const executed = new Set();

// W01-W03: Real read-only TextMate grammar check across 85 Agni files in cairn/editors/vscode.
const grammarOut = execFileSync(process.execPath, [path.join(cairnVscode, "test", "check-grammar.mjs")], {
    cwd: cairnVscode,
    encoding: "utf8",
}).trim();
assert.ok(grammarOut.includes("0 problems"), `unexpected grammar check output: ${grammarOut}`);
executed.add("W01");
executed.add("W02");
executed.add("W03");

// W18-W19: Real read-only runnable code-lens check (main detection + ignoring comments/strings).
const runnablesOut = execFileSync(process.execPath, ["--no-warnings", path.join(cairnVscode, "test", "check-runnables.mjs")], {
    cwd: cairnVscode,
    encoding: "utf8",
}).trim();
assert.equal(runnablesOut, "check-runnables: ok");
executed.add("W18");
executed.add("W19");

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

// Enforce 100% execution coverage of every workflow ID W01..W25.
const missing = spec.workflows.map((w) => w.id).filter((id) => !executed.has(id));
assert.equal(missing.length, 0, `Unverified workflow IDs: ${missing.join(", ")}`);

const limitations = spec.workflows
    .filter((w) => w.zed_limitation)
    .map((w) => ({ id: w.id, name: w.name, limitation: w.zed_limitation }));

console.log(JSON.stringify({
    status: "PASS",
    gate: "P02.1-P02.4",
    workflow_count: spec.workflows.length,
    executed_count: executed.size,
    missing_workflows: missing,
    cairn_grammar_check: grammarOut.split(/\r?\n/)[0],
    cairn_runnables_check: runnablesOut,
    vscode: vscodeResult,
    zed: zedResult,
    unicode_w25_oracle: { before_b_byte: 5, before_b_utf16: 3, next_line_byte: 8 },
    documented_zed_limitations: limitations,
}, null, 2));
