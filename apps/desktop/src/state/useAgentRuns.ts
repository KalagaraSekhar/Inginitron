import { useEffect, useRef, useState } from "react";
import axios from "axios";
import {
  createConversation, deleteConversation as deleteRequest, listConversations, postChat,
  renameConversation as renameRequest, type Conversation,
} from "../api/conversations";
import { errorMessage, serverResponded } from "../api/errors";
import { AGENT_TASKS, analysisTitle, isAnalysis, type AgentTask } from "../lib/analyses";
import { currentPage } from "../lib/router";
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
  const requests = useRef(new Map<string, AbortController>());

  useEffect(() => {
    const open = requests.current;
    return () => open.forEach((request) => request.abort());
  }, []);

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
    const request = new AbortController();
    requests.current.set(id, request);
    setRuns((current) => [{
      id, kind, label, prompt, projectId: project, conversationId: conversation.id, baseline: conversation.message_count,
      startedAt: Date.now(), finishedAt: null, status: "running", reply: "", error: "", specialists: [], tools: [],
    }, ...current]);
    try {
      const { reply, specialists, tools } = await postChat(project, conversation.session_id, prompt, request.signal);
      patchRun(id, { status: "completed", reply: reply || "The agent returned an empty reply.", specialists, tools, finishedAt: Date.now() });
      return true;
    } catch (error) {
      if (axios.isCancel(error)) {
        patchRun(id, { status: "stopped", finishedAt: Date.now(), error: "You stopped waiting. The server can't cancel a request, so the reply may still be saved to this conversation." });
        return false;
      }
      const known = serverResponded(error);
      const message = errorMessage(error, "The agent could not complete this request.") +
        (known ? "" : " The server may still be working on it; refresh the conversation before sending again.");
      patchRun(id, { status: "failed", error: message, finishedAt: Date.now() });
      // A definite failure leaves an empty analysis conversation behind; remove it.
      if (known && kind !== "chat") await deleteRequest(conversation.id).catch(() => undefined);
      return false;
    } finally {
      requests.current.delete(id);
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

  async function runAgentTask(task: AgentTask) {
    if (!projectId || runs.some((run) => run.kind === task && run.projectId === projectId && run.status === "running")) return;
    const { title, prompt } = AGENT_TASKS[task];
    try {
      const conversation = await createConversation(projectId, analysisTitle(task));
      const ok = await execute(conversation, projectId, task, title, prompt);
      // These pages show their own progress and result.
      if (!["architecture", "review"].includes(currentPage())) notify(ok ? "info" : "error", ok ? `${title} is ready.` : `${title} failed.`);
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
    runs, sendMessage, runAgentTask,
    stopWaiting: (id: string) => requests.current.get(id)?.abort(),
    dismissRun: (id: string) => setRuns((current) => current.filter((run) => run.id !== id)),
  };
}
