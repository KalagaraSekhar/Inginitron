import { authApi } from "../auth";

export type Conversation = {
  id: string;
  session_id: string;
  project_id: string | null;
  title: string;
  preview: string;
  updated_at: string;
  message_count: number;
};

export type ChatMessage = {
  role: "assistant" | "user";
  content: string;
  created_at: string;
};

export type ConversationDetail = Conversation & { messages: ChatMessage[] };

/** `projectId: null` lists conversations saved without a project. */
export async function listConversations(projectId: string | null): Promise<Conversation[]> {
  const { data } = await authApi.get<Conversation[]>("/api/conversations", {
    params: projectId ? { project_id: projectId } : undefined,
  });
  return Array.isArray(data) ? data : [];
}

export async function createConversation(projectId: string, title = "New chat"): Promise<Conversation> {
  const { data } = await authApi.post<Conversation>("/api/conversations", {
    title: title.slice(0, 120),
    project_id: projectId,
  });
  return data;
}

export async function getConversation(id: string, projectId: string | null): Promise<ConversationDetail> {
  const { data } = await authApi.get<ConversationDetail>(`/api/conversations/${id}`, {
    params: projectId ? { project_id: projectId } : undefined,
  });
  return data;
}

export async function renameConversation(id: string, title: string): Promise<void> {
  await authApi.patch(`/api/conversations/${id}`, { title });
}

export async function deleteConversation(id: string): Promise<void> {
  await authApi.delete(`/api/conversations/${id}`);
}

export const MAX_MESSAGE_CHARS = 12_000;
const CHAT_TIMEOUT_MS = 600_000;

/** `specialists` and `tools` are recorded by the server while it handles the request. */
export type ChatReply = { reply: string; specialists: string[]; tools: string[] };

export async function postChat(projectId: string, sessionId: string, message: string, signal: AbortSignal): Promise<ChatReply> {
  const { data } = await authApi.post<Partial<ChatReply>>(
    "/api/chat",
    { message, session_id: sessionId, project_id: projectId },
    { timeout: CHAT_TIMEOUT_MS, signal },
  );
  return { reply: String(data?.reply ?? ""), specialists: data?.specialists ?? [], tools: data?.tools ?? [] };
}
