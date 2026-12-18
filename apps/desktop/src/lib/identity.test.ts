import assert from "node:assert/strict";
import { test } from "node:test";
import { accountName, initials, passwordRules, usernameProblem } from "./identity.ts";

test("prefers the username and falls back to the email name", () => {
  assert.equal(accountName({ email: "maya@example.com", username: "maya-dev" }), "maya-dev");
  assert.equal(accountName({ email: "maya@example.com" }), "maya");
});

test("builds initials from the full name, then the username", () => {
  assert.equal(initials({ email: "a@b.co", username: "maya", full_name: "Maya Devi Rao" }), "MR");
  assert.equal(initials({ email: "a@b.co", username: "maya_dev" }), "MD");
  assert.equal(initials({ email: "a@b.co", username: "maya" }), "MA");
});

test("explains username problems the server would reject", () => {
  for (const good of ["maya", "Maya_Dev", "a-1"]) assert.equal(usernameProblem(good), "");
  for (const bad of ["ab", "1maya", "maya rao", "x".repeat(31)]) assert.notEqual(usernameProblem(bad), "");
});

test("checks passwords against the account's own details", () => {
  const met = (password: string) => passwordRules(password, "maya", "maya.rao@example.com").map((rule) => rule.met);
  assert.deepEqual(met("correct-horse-1"), [true, true, true]);
  assert.deepEqual(met("my-maya-secret"), [true, true, false]);
  assert.deepEqual(met("aaaaaaaaaaaa"), [true, false, true]);
  assert.deepEqual(met(""), [false, false, false]);
});
