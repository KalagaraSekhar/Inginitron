import assert from "node:assert/strict";
import { test } from "node:test";
import { predictRouting } from "./agents.ts";
import { composeMessage, findDiffTarget } from "./compose.ts";

test("sends only the text when there is no context", () => {
  assert.equal(composeMessage({ text: " hello ", files: [], attachments: [] }, " "), "hello");
});

test("adds files, attachments and instructions after the request", () => {
  const message = composeMessage({ text: "Explain", files: ["app/a.py"], attachments: [{ name: "log.md", text: "```\nx\n```" }] }, "Be brief.");
  assert.match(message, /^Explain\n\nRead these project files first:\n- `app\/a\.py`/);
  assert.match(message, /````md\n```\nx\n```\n````/);
  assert.match(message, /Project instructions:\nBe brief\.$/);
});

test("finds the file a suggested diff belongs to", () => {
  assert.equal(findDiffTarget("text\n--- a/app/x.py\n+++ b/app/x.py (proposed)"), "app/x.py");
  assert.equal(findDiffTarget("no diff"), null);
});

test("predicts several specialists for a compound request", () => {
  assert.deepEqual(predictRouting("Debug the login and review the fix").map((match) => match.agent.id), ["debug_agent", "review_agent"]);
  assert.deepEqual(predictRouting("hello"), []);
});
