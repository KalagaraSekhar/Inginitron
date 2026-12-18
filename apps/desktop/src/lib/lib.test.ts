import assert from "node:assert/strict";
import { test } from "node:test";
import { describeTools } from "./agents.ts";
import { composeMessage, findDiffTarget } from "./compose.ts";
import { parseUnifiedDiff, toSplitRows } from "./diff.ts";
import { layoutGraph } from "./graph.ts";
import { classifyApproval } from "./patchOutcome.ts";
import { parseRoute } from "./routes.ts";

test("classifies approval outcomes without overstating success", () => {
  assert.equal(classifyApproval("SUCCESS: patch applied and all tests passed.", true, true), "applied");
  assert.equal(classifyApproval("Patch processing completed.", true, true), "unknown");
  assert.equal(classifyApproval("Tests failed: x. Original restored; backup retained at a.bak.", false, true, 500), "rolled_back");
  assert.equal(classifyApproval("CRITICAL: sandbox tests failed and rollback failed", false, true, 500), "critical");
  assert.equal(classifyApproval("Proposal expired. Generate a new proposal.", false, true, 400), "not_applied");
  assert.equal(classifyApproval("timed out", false, false), "unknown");
});

test("numbers diff lines and pairs them for the split view", () => {
  const diff = parseUnifiedDiff("--- a/x.py\n+++ b/x.py (proposed)\n@@ -4,3 +4,4 @@\n keep\n-old\n+new\n+more\n end\n");
  assert.deepEqual([diff.added, diff.removed], [2, 1]);
  const rows = toSplitRows(diff.hunks[0].lines);
  assert.equal(rows.length, 4);
  assert.deepEqual([rows[1].left?.oldNumber, rows[1].right?.newNumber], [5, 5]);
  assert.equal(rows[2].left, null);
});

test("lays out cyclic imports without looping", () => {
  const edge = (source_file: string, target_file: string) => ({ source_file, target_file, line: 1, kind: "import" });
  const graph = layoutGraph([edge("a", "b"), edge("b", "c"), edge("c", "a"), edge("a", "a")]);
  assert.equal(graph.nodes.length, 3);
  assert.equal(graph.links.length, 3);
  assert.equal(layoutGraph([edge("a", "b"), edge("c", "d"), edge("a", "d")], 2).hidden, 2);
});

test("adds files, attachments and instructions after the request", () => {
  assert.equal(composeMessage({ text: " hello ", files: [], attachments: [] }, " "), "hello");
  const message = composeMessage({ text: "Explain", files: ["app/a.py"], attachments: [{ name: "log.md", text: "```\nx\n```" }] }, "Be brief.");
  assert.match(message, /^Explain\n\nRead these project files first:\n- `app\/a\.py`/);
  assert.match(message, /````md\n```\nx\n```\n````/);
  assert.match(message, /Project instructions:\nBe brief\.$/);
});

test("finds the file a suggested diff belongs to", () => {
  assert.equal(findDiffTarget("text\n--- a/app/x.py\n+++ b/app/x.py (proposed)"), "app/x.py");
  assert.equal(findDiffTarget("no diff"), null);
});

test("summarises recorded tool calls", () => {
  assert.deepEqual(describeTools(["read_file", "search_code", "read_file", "custom_tool"]), ["Read a file, 2 times", "Searched code", "custom"]);
});

test("reads routes, keeps old links working, and falls back to the overview", () => {
  assert.deepEqual(parseRoute("#/files/app%2Fa.py"), { page: "files", parts: ["app/a.py"] });
  assert.deepEqual(parseRoute("#/repository/files/app%2Fa.py"), { page: "files", parts: ["app/a.py"] });
  assert.equal(parseRoute("#/quality/security").page, "security");
  assert.equal(parseRoute("#/nowhere").page, "overview");
  assert.equal(parseRoute("").page, "overview");
});
