import assert from "node:assert/strict";
import { test } from "node:test";
import { parseUnifiedDiff, toSplitRows } from "./diff.ts";
import { layoutGraph } from "./graph.ts";
import { classifyApproval, parseDependencies, parseFindings, parseImpact, parseSandbox, parseTestMapping, readCount } from "./reports.ts";

// Sample lines follow the formatters in app/quality_intelligence and app/repo_intelligence.
test("reads quality and security findings", () => {
  const [quality, security] = parseFindings([
    "- [MEDIUM] app/a.py:12 build — high_complexity: Estimated complexity is 14 (threshold 10).",
    "- [HIGH] app/b.py:3 eval() — dynamic_code_execution (confidence=high_pattern; context=production_code; user_input=not_established; evidence=ast): Executable dynamic-code call.",
    "The code looks fine overall.",
  ].join("\n"));
  assert.equal(quality.rule, "high_complexity");
  assert.equal(quality.line, 12);
  assert.equal(quality.message, "Estimated complexity is 14 (threshold 10).");
  assert.equal(security.severity, "high");
  assert.equal(security.context, "production_code");
});

test("never invents findings from prose", () => {
  assert.deepEqual(parseFindings("I found a HIGH risk in app/a.py line 3."), []);
});

test("separates local links from external imports", () => {
  const report = parseDependencies("Local dependency edges: 1\n- app/a.py:2 -> app/b.py (from-import)\nExternal/unresolved imports: 1\n- app/a.py:1 -> os");
  assert.deepEqual(report.edges, [{ source: "app/a.py", line: 2, target: "app/b.py", kind: "from-import" }]);
  assert.deepEqual(report.external, [{ source: "app/a.py", line: 1, target: "os" }]);
  assert.equal(report.reportedEdges, 1);
});

test("reads impact sections and reports a missing match", () => {
  const report = parseImpact("Matched files: app/b.py\nMatched symbols: none\nDirectly affected:\n- app/a.py\nTransitively affected:\n- app/main.py\nUnresolved calls recorded: 4\n- not a path");
  assert.deepEqual([report.matched, report.direct, report.transitive], [["app/b.py"], ["app/a.py"], ["app/main.py"]]);
  assert.equal(parseImpact("No idea.").found, false);
});

test("reads test mapping, counters and sandbox status", () => {
  assert.deepEqual(parseTestMapping("- app/a.py: tests/test_a.py\n- app/b.py: no conventional matching test filename found"), [
    { source: "app/a.py", tests: ["tests/test_a.py"] }, { source: "app/b.py", tests: [] },
  ]);
  assert.equal(readCount("Findings (including informational): 7", "Findings (including informational)"), 7);
  assert.equal(readCount("nothing", "Findings"), null);
  assert.deepEqual(parseSandbox("Sandbox status: PASSED\nMessage: ok"), { status: "passed", message: "ok" });
});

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
  assert.equal(rows[3].right?.newNumber, 7);
});

test("lays out cyclic imports without looping", () => {
  const edge = (source: string, target: string) => ({ source, target, line: 1, kind: "import" });
  const graph = layoutGraph([edge("a", "b"), edge("b", "c"), edge("c", "a"), edge("a", "a")]);
  assert.equal(graph.nodes.length, 3);
  assert.equal(graph.links.length, 3);
  assert.equal(layoutGraph([edge("a", "b"), edge("c", "d"), edge("a", "d")], 2).hidden, 2);
});
