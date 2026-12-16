import { authApi } from "../auth";

export type PatchProposal = {
  proposal_id: string;
  file_path: string;
  diff: string;
  expires_in_seconds: number;
};

type Scope = { proposalId: string; sessionId: string; projectId: string };

export async function proposePatch(input: {
  filePath: string; issue: string; sessionId: string; projectId: string;
}): Promise<PatchProposal> {
  const { data } = await authApi.post<PatchProposal>("/api/patch/propose", {
    file_path: input.filePath,
    issue: input.issue,
    session_id: input.sessionId,
    project_id: input.projectId,
  });
  return data;
}

const body = (scope: Scope) => ({
  proposal_id: scope.proposalId, session_id: scope.sessionId, project_id: scope.projectId,
});

export async function approvePatch(scope: Scope): Promise<string> {
  const { data } = await authApi.post<{ message?: string }>("/api/patch/approve", body(scope));
  return data?.message ?? "Patch processing completed.";
}

export async function cancelPatch(scope: Scope): Promise<void> {
  await authApi.post("/api/patch/cancel", body(scope));
}
