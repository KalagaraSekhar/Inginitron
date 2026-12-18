import { createContext, useContext } from "react";
import type { AuthUser } from "../auth";
import type { Conversation } from "../api/conversations";
import type { CheckKind, CheckResults, TestRun } from "../api/analysis";
import type { PatchOutcome } from "../lib/patchOutcome";
import type { AgentTask } from "../lib/analyses";
import type { Resource } from "../lib/useResource";
import type { ImportProgress, ProjectRecord, ProjectTree } from "../projectApi";

/** One request to the agent, tracked in this window from send to reply. */
export type Run = {
  id: string;
  kind: "chat" | AgentTask;
  label: string;
  prompt: string;
  projectId: string;
  conversationId: string;
  /** Saved messages in the conversation when the request was sent. */
  baseline: number;
  startedAt: number;
  finishedAt: number | null;
  /** "stopped" means this window quit waiting; the server may still finish. */
  status: "running" | "completed" | "failed" | "stopped";
  reply: string;
  /** Recorded by the server for this request. */
  specialists: string[];
  tools: string[];
  error: string;
};

/** A static check for one project. Old data stays visible while it reruns. */
export type Check<K extends CheckKind> = { data?: CheckResults[K]; at: number | null; loading: boolean; error: string };
export type TestState = { running: boolean; startedAt: number; result: TestRun | null; at: number | null; error: string };
/** Kept on this device so the activity list survives a restart. Holds no test output. */
export type TestLogEntry = { id: string; projectId: string; status: TestRun["status"]; at: number };

export type PatchStatus = "waiting" | "applying" | "rejecting" | "rejected" | "expired" | PatchOutcome;

export type Patch = {
  id: string;
  projectId: string;
  sessionId: string;
  filePath: string;
  issue: string;
  diff: string;
  createdAt: number;
  expiresAt: number;
  status: PatchStatus;
  approvedAt: number | null;
  resolvedAt: number | null;
  message: string;
};

/** Kept on this device after a decision. Source code is never written to it. */
export type PatchLogEntry = Omit<Patch, "diff" | "sessionId" | "approvedAt">;

export type Attachment = { id: string; name: string; size: number; text: string };
export type Draft = { text: string; files: string[]; attachments: Attachment[] };
export type PatchDraft = { filePath: string; issue: string };

export type Theme = "dark" | "light" | "system";
export type Preferences = {
  theme: Theme;
  sendKey: "enter" | "mod-enter";
  diffView: "unified" | "split";
  sidebarCollapsed: boolean;
  contextPanel: boolean;
  motion: "system" | "full" | "reduced";
};

export type ImportState = { projectName: string; progress: ImportProgress | null } | null;

export type Workspace = {
  user: AuthUser;
  setUser: (user: AuthUser) => void;
  signOut: () => Promise<void>;

  projects: ProjectRecord[];
  projectsLoading: boolean;
  projectsError: string;
  reloadProjects: () => void;
  project: ProjectRecord | null;
  selectProject: (id: string) => void;
  tree: Resource<ProjectTree>;
  createEmptyProject: (name: string, description: string) => Promise<ProjectRecord>;
  importFolder: (files: FileList, target?: ProjectRecord) => Promise<void>;
  importing: ImportState;
  renameProject: (id: string, name: string) => Promise<void>;
  archiveProject: (id: string) => Promise<void>;

  conversations: Resource<Conversation[]>;
  conversationId: string | null;
  openConversation: (id: string | null) => void;
  renameConversation: (id: string, title: string) => Promise<void>;
  deleteConversation: (id: string) => Promise<void>;

  runs: Run[];
  /** `title` names the conversation if this message starts one. */
  sendMessage: (text: string, title?: string) => Promise<void>;
  stopWaiting: (id: string) => void;
  runAgentTask: (task: AgentTask) => Promise<void>;
  dismissRun: (id: string) => void;

  checks: <K extends CheckKind>(kind: K) => Check<K>;
  runCheck: (kind: CheckKind) => Promise<void>;
  tests: TestState;
  testLog: TestLogEntry[];
  runTests: () => Promise<void>;

  patches: Patch[];
  patchLog: PatchLogEntry[];
  proposing: boolean;
  propose: (filePath: string, issue: string) => Promise<Patch>;
  approve: (id: string) => Promise<void>;
  reject: (id: string) => Promise<void>;

  draft: Draft;
  setDraft: (change: Partial<Draft>) => void;
  patchDraft: PatchDraft;
  setPatchDraft: (draft: PatchDraft) => void;

  instructions: string;
  setInstructions: (text: string) => void;
  preferences: Preferences;
  setPreference: <K extends keyof Preferences>(key: K, value: Preferences[K]) => void;

  online: boolean | null;
  checkConnection: () => Promise<void>;
  notify: (tone: ToastTone, text: string) => void;
};

export type ToastTone = "success" | "error" | "info";
export type Toast = { id: string; tone: ToastTone; text: string };

export const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace(): Workspace {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside WorkspaceProvider.");
  return value;
}
