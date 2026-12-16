import { useState } from "react";
import {
  createConversation, deleteConversation as deleteRequest, listConversations, postChat,
  renameConversation as renameRequest, type Conversation,
} from "../api/conversations";
import { errorMessage, serverResponded } from "../api/errors";
import { ANALYSES, analysisTitle, isAnalysis, type AnalysisKind } from "../lib/analyses";
import { parseRoute } from "../lib/router";
import { readString, writeString } from "../lib/storage";
import { useResource } from "../lib/useResource";
import type { Run, ToastTone } from "./workspace";

/** Conversations in the selected project, and every request sent to the agent. */
export function useAgentRuns(userId: string, projectId: string | null, notify: (tone: ToastTone, text: string) => void) {
  const sessionKey = `devpilot-session:${userId}`;
  const conversations = useResource(projectId && `conversations:${projectId}`, () => listConversations(projectId));
  const [savedSession] = useState(() => readString(sessionKey));
  // undefined: nothing chosen yet, fall back to the last one. null: a new, unsent chat.
  const [chosen, setChosen] = useState<Record<string, string | null>>({});
  const [runs, setRuns] = useState<Run[]>([]);

  const items = conversations.data ?? [];
  const chats = items.filter((item) => !isAnalysis(item.title));
  const choice = projectId ? chosen[projectId] : null;
  const conversationId = choice !== undefined
    ? choice
    : (chats.find((item) => item.session_id === savedSession) ?? chats[0])?.id ?? null;

  const patchRun = (id: string, change: Partial<Run>) =>
    setRuns((current) => current.map((run) => (run.id === id ? { ...run, ...change } : run)));

  function openConversation(id: string | null) {
    if (!projectId) return;
    setChosen((current) => ({ ...current, [projectId]: id }));
    const session = items.find((item) => item.id === id)?.session_id;
    if (session) writeString(sessionKey, session);
  }

  async function execute(conversation: Conversation, project: string, kind: Run["kind"], label: string, prompt: string) {
    const id = crypto.randomUUID();
    setRuns((current) => [{
      id, kind, label, prompt, projectId: project, conversationId: conversation.id, baseline: conversation.message_count,
      startedAt: Date.now(), finishedAt: null, status: "running", reply: "", error: "",
    }, ...current]);
    try {
      const reply = await postChat(project, conversation.session_id, prompt);
      patchRun(id, { status: "completed", reply: reply || "The agent returned an empty reply.", finishedAt: Date.now() });
      return true;
    } catch (error) {
      const known = serverResponded(error);
      const message = errorMessage(error, "The agent could not complete this request.") +
        (known ? "" : " The server may still be working on it; refresh the conversation before sending again.");
      patchRun(id, { status: "failed", error: message, finishedAt: Date.now() });
      // A definite failure leaves an empty analysis conversation behind; remove it.
      if (known && kind !== "chat") await deleteRequest(conversation.id).catch(() => undefined);
      return false;
    } finally {
      conversations.reload();
    }
  }

  async function sendMessage(text: string, title = text) {
    const name = title.trim().replace(/\s+/g, " ").slice(0, 120);
    if (!projectId) return;
    let conversation = items.find((item) => item.id === conversationId);
    if (!conversation) {
      conversation = await createConversation(projectId, name || undefined);
      const created = conversation;
      setChosen((current) => ({ ...current, [projectId]: created.id }));
    }
    writeString(sessionKey, conversation.session_id);
    void execute(conversation, projectId, "chat", name, text);
  }

  async function runAnalysis(kind: AnalysisKind, target = "") {
    if (!projectId || runs.some((run) => run.kind === kind && run.projectId === projectId && run.status === "running")) return;
    const { title, prompt } = ANALYSES[kind];
    try {
      const conversation = await createConversation(projectId, analysisTitle(kind, target));
      const label = target ? `${title}: ${target}` : title;
      const ok = await execute(conversation, projectId, kind, label, prompt(target));
      // The analysis pages show their own progress and result.
      if (!["repository", "quality"].includes(parseRoute(window.location.hash).page)) {
        notify(ok ? "info" : "error", ok ? `${label}: reply received.` : `${label} failed. Open the page for details.`);
      }
    } catch (error) {
      notify("error", errorMessage(error, `${title} could not be started.`));
    }
  }

  async function renameConversation(id: string, title: string) {
    await renameRequest(id, title);
    conversations.reload();
  }

  async function deleteConversation(id: string) {
    await deleteRequest(id);
    setRuns((current) => current.filter((run) => run.conversationId !== id));
    if (projectId && id === conversationId) {
      setChosen((current) => ({ ...current, [projectId]: chats.find((item) => item.id !== id)?.id ?? null }));
    }
    conversations.reload();
  }

  return {
    conversations, conversationId, openConversation, renameConversation, deleteConversation,
    runs, sendMessage, runAnalysis,
    dismissRun: (id: string) => setRuns((current) => current.filter((run) => run.id !== id)),
  };
}
