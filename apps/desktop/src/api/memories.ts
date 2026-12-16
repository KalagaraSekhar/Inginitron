import { authApi } from "../auth";

export const MEMORY_TYPES = [
  "architecture", "convention", "debugging", "patch_rationale", "configuration", "workflow", "other",
] as const;
export type MemoryType = (typeof MEMORY_TYPES)[number];
export type MemoryStatus = "candidate" | "active" | "superseded" | "archived";
export type EvidenceSource = "conversation" | "tool_result" | "repository" | "manual";

export type MemoryEvidence = {
  source?: string;
  support?: string;
  source_ref?: string;
  validation?: { review_required?: boolean; reason?: string; conflicts_with?: string[]; detector?: string };
  [key: string]: unknown;
};

export type Memory = {
  id: string;
  project_id: string | null;
  memory_type: MemoryType;
  content: string;
  evidence: MemoryEvidence | null;
  confidence: number;
  status: MemoryStatus;
  source_conversation_id: string | null;
  superseded_by: string | null;
  created_at: string;
  updated_at: string;
};

export type MemoryMatch = {
  id: string;
  project_id: string | null;
  memory_type: MemoryType;
  content: string;
  status: MemoryStatus;
  confidence: number;
  score: number;
  semantic_score: number;
  keyword_score: number;
  trust_note: string;
};

export const MEMORY_PAGE_SIZE = 50;

export async function listMemories(input: {
  projectId: string | null; status?: MemoryStatus; type?: MemoryType; offset?: number; limit?: number;
}): Promise<Memory[]> {
  const { data } = await authApi.get<{ items: Memory[] }>("/api/memories", {
    params: {
      scope: input.projectId ? "project" : "user",
      project_id: input.projectId ?? undefined,
      status: input.status,
      memory_type: input.type,
      offset: input.offset ?? 0,
      limit: input.limit ?? MEMORY_PAGE_SIZE,
    },
  });
  return Array.isArray(data?.items) ? data.items : [];
}

export async function searchMemories(q: string, projectId: string | null, includeCandidates: boolean): Promise<MemoryMatch[]> {
  const { data } = await authApi.get<{ items: MemoryMatch[] }>("/api/memories/search", {
    params: { q, project_id: projectId ?? undefined, top_k: 20, include_candidates: includeCandidates },
  });
  return Array.isArray(data?.items) ? data.items : [];
}

export async function getMemory(id: string): Promise<Memory> {
  return (await authApi.get<Memory>(`/api/memories/${id}`)).data;
}

export async function createMemory(input: {
  type: MemoryType; content: string; confidence: number; source: EvidenceSource; support: string;
  projectId: string | null; conversationId: string | null;
}): Promise<{ memory: Memory; disposition: string }> {
  const { data } = await authApi.post<{ memory: Memory; disposition: string }>("/api/memories", {
    memory_type: input.type,
    content: input.content,
    confidence: input.confidence,
    evidence: { source: input.source, ...(input.support ? { support: input.support } : {}) },
    project_id: input.projectId,
    source_conversation_id: input.conversationId,
  });
  return data;
}

export async function updateMemory(id: string, changes: { content?: string; memory_type?: MemoryType; confidence?: number }) {
  return (await authApi.patch<Memory>(`/api/memories/${id}`, changes)).data;
}

export async function promoteMemory(id: string) {
  return (await authApi.post<Memory>(`/api/memories/${id}/promote`)).data;
}

export async function archiveMemory(id: string) {
  return (await authApi.post<Memory>(`/api/memories/${id}/archive`)).data;
}

export async function supersedeMemory(id: string, replacementId: string) {
  await authApi.post(`/api/memories/${id}/supersede`, { replacement_memory_id: replacementId });
}
