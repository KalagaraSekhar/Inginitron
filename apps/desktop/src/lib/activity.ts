import type { Conversation } from "../api/conversations";
import type { Memory } from "../api/memories";
import type { ProjectRecord } from "../projectApi";
import type { PatchLogEntry, TestLogEntry } from "../state/workspace";
import { displayTitle, isAnalysis } from "./analyses";
import { parseTime } from "./format";

export type ActivityEvent = { id: string; at: number; kind: "project" | "chat" | "analysis" | "memory" | "patch" | "test"; title: string; detail: string; target: string[] };

const PATCH_VERBS: Record<PatchLogEntry["status"], string> = {
  waiting: "Patch proposed", applying: "Patch approved", rejecting: "Patch rejected", applied: "Patch applied", rolled_back: "Patch rolled back",
  critical: "Patch needs manual recovery", not_applied: "Patch not applied", unknown: "Patch outcome unknown", rejected: "Patch rejected", expired: "Patch expired",
};

const TEST_TITLES: Record<TestLogEntry["status"], string> = {
  passed: "Tests passed", failed: "Tests did not pass", timeout: "Test run timed out", unavailable: "Tests not run", error: "Tests not run",
};

/** The API has no activity log, so the timeline is derived from timestamps on saved records. */
export function buildActivity(input: { project: ProjectRecord | null; conversations: Conversation[]; memories: Memory[]; patchLog: PatchLogEntry[]; testLog: TestLogEntry[] }): ActivityEvent[] {
  const { project, conversations, memories, patchLog, testLog } = input;
  const events: ActivityEvent[] = [];
  if (project?.created_at) {
    events.push({ id: `p${project.id}`, at: parseTime(project.created_at), kind: "project", title: "Project created", detail: project.name, target: ["projects", project.id] });
  }
  for (const item of conversations) {
    if (!item.message_count) continue;
    const analysis = isAnalysis(item.title);
    events.push({ id: `c${item.id}`, at: parseTime(item.updated_at), kind: analysis ? "analysis" : "chat", title: analysis ? "AI report finished" : "Conversation updated", detail: displayTitle(item.title), target: ["conversations", item.id] });
  }
  for (const item of memories) {
    events.push({ id: `m${item.id}`, at: parseTime(item.updated_at), kind: "memory", title: `Memory ${item.status === "candidate" ? "saved" : item.status === "active" ? "activated" : item.status}`, detail: item.content, target: ["memory", item.id] });
  }
  for (const item of patchLog) {
    if (item.projectId !== project?.id) continue;
    events.push({ id: `x${item.id}`, at: item.resolvedAt ?? item.createdAt, kind: "patch", title: PATCH_VERBS[item.status], detail: item.filePath, target: ["patches"] });
  }
  for (const item of testLog) {
    if (item.projectId !== project?.id) continue;
    events.push({ id: `t${item.id}`, at: item.at, kind: "test", title: TEST_TITLES[item.status], detail: "Sandbox run", target: ["tests"] });
  }
  return events.filter((event) => Number.isFinite(event.at)).sort((a, b) => b.at - a.at);
}
