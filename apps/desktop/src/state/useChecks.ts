import { useState } from "react";
import { runCheck as requestCheck, runProjectTests, type CheckKind, type CheckResults } from "../api/analysis";
import { errorMessage } from "../api/errors";
import { currentPage } from "../lib/router";
import { readStored, writeStored } from "../lib/storage";
import type { Check, TestLogEntry, TestState, ToastTone } from "./workspace";

type AnyCheck = { data?: CheckResults[CheckKind]; at: number | null; loading: boolean; error: string };

const IDLE: AnyCheck = { at: null, loading: false, error: "" };
const NO_TESTS: TestState = { running: false, startedAt: 0, result: null, at: null, error: "" };
const LOG_LIMIT = 30;

/** Static checks and sandbox test runs, kept per project until the window closes. */
export function useChecks(userId: string, projectId: string | null, notify: (tone: ToastTone, text: string) => void) {
  const logKey = `inginitron-test-log:${userId}`;
  const [results, setResults] = useState<Record<string, AnyCheck>>({});
  const [testRuns, setTestRuns] = useState<Record<string, TestState>>({});
  const [testLog, setTestLog] = useState<TestLogEntry[]>(() => {
    const stored = readStored<TestLogEntry[]>(logKey, []);
    return Array.isArray(stored) ? stored : [];
  });

  async function runCheck(kind: CheckKind) {
    if (!projectId) return;
    const key = `${projectId}:${kind}`;
    const update = (change: Partial<AnyCheck>) => setResults((current) => ({ ...current, [key]: { ...(current[key] ?? IDLE), ...change } }));
    update({ loading: true, error: "" });
    try {
      update({ data: await requestCheck(projectId, kind), at: Date.now(), loading: false });
    } catch (error) {
      update({ loading: false, error: errorMessage(error, "The check could not be completed.") });
    }
  }

  async function runTests() {
    if (!projectId || testRuns[projectId]?.running) return;
    const owner = projectId;
    const update = (change: Partial<TestState>) => setTestRuns((current) => ({ ...current, [owner]: { ...(current[owner] ?? NO_TESTS), ...change } }));
    update({ running: true, startedAt: Date.now(), error: "" });
    try {
      const result = await runProjectTests(owner);
      const at = Date.now();
      update({ running: false, result, at });
      const next = [{ id: crypto.randomUUID(), projectId: owner, status: result.status, at }, ...testLog].slice(0, LOG_LIMIT);
      setTestLog(next);
      writeStored(logKey, next);
      if (currentPage() !== "tests") notify(result.status === "passed" ? "success" : "error", result.message);
    } catch (error) {
      update({ running: false, error: errorMessage(error, "The test run did not finish.") });
    }
  }

  return {
    checks: <K extends CheckKind>(kind: K) => (results[`${projectId}:${kind}`] ?? IDLE) as Check<K>,
    runCheck,
    tests: (projectId && testRuns[projectId]) || NO_TESTS,
    testLog,
    runTests,
    /** Results describe the code as it was, so an applied patch makes them stale. */
    clearChecks: () => {
      setResults((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(`${projectId}:`))));
      setTestRuns((current) => Object.fromEntries(Object.entries(current).filter(([key]) => key !== projectId)));
    },
  };
}
