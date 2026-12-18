import { authApi } from "../auth";

export type Assignment = { agent: string; guidance: string };

export async function listSpecialists(): Promise<string[]> {
  const { data } = await authApi.get<{ specialists: string[] }>("/api/agents");
  return data.specialists;
}

/** Asks the orchestrator who would contribute to a request. No model runs. */
export async function planRequest(task: string): Promise<Assignment[]> {
  const { data } = await authApi.post<{ assignments: Assignment[] }>("/api/agents/plan", { task });
  return data.assignments;
}
