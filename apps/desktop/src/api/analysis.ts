import { authApi } from "../auth";
import type { Profile } from "../lib/codebase";

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

export type Finding = {
  rule: string;
  severity: Severity;
  file: string;
  line: number;
  symbol: string;
  message: string;
  confidence?: string;
  context?: string;
  user_input?: string;
  evidence?: string;
};

export type DependencyEdge = { source_file: string; target_file: string; line: number; kind: string };

export type CheckResults = {
  profile: Profile;
  dependencies: { files_analyzed: string[]; edges: DependencyEdge[]; external_or_unresolved_imports: { source_file: string; target: string; line: number }[]; errors: string[] };
  quality: { files_analyzed: number; functions_analyzed: number; findings: Finding[]; errors: string[] };
  security: { files_analyzed: number; findings: Finding[]; errors: string[] };
  tests: { source_files: number; test_files: number; test_functions: number; mappings: { source_file: string; matching_test_files: string[] }[]; unmatched_source_files: string[]; errors: string[] };
};
export type CheckKind = keyof CheckResults;

export type Impact = {
  target: string;
  matched_files: string[];
  matched_symbols: string[];
  directly_affected: string[];
  transitively_affected: string[];
  unresolved_calls: { file: string; line: number; target_name: string }[];
};

export type TestRun = { status: "passed" | "failed" | "timeout" | "unavailable" | "error"; message: string; output: string; duration_seconds: number };

const ANALYSIS_TIMEOUT_MS = 180_000;
/** The sandbox stops a run after 150 seconds. */
const TEST_RUN_TIMEOUT_MS = 240_000;

export async function runCheck<K extends CheckKind>(projectId: string, kind: K): Promise<CheckResults[K]> {
  const { data } = await authApi.get<CheckResults[K]>(`/api/projects/${projectId}/analysis/${kind}`, { timeout: ANALYSIS_TIMEOUT_MS });
  return data;
}

export async function analyzeImpact(projectId: string, target: string): Promise<Impact> {
  const { data } = await authApi.get<Impact>(`/api/projects/${projectId}/analysis/impact`, { params: { target }, timeout: ANALYSIS_TIMEOUT_MS });
  return data;
}

export async function runProjectTests(projectId: string): Promise<TestRun> {
  return (await authApi.post<TestRun>(`/api/projects/${projectId}/test-runs`, {}, { timeout: TEST_RUN_TIMEOUT_MS })).data;
}

export async function readProjectFile(projectId: string, path: string): Promise<{ path: string; size: number; content: string }> {
  return (await authApi.get(`/api/projects/${projectId}/files/content`, { params: { path } })).data;
}
