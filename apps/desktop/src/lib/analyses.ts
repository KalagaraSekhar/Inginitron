/**
 * Analysis tools that exist in the backend agent but have no REST endpoint.
 * They are run by asking the agent, in a project conversation of their own, so
 * the result is saved on the server and can be reopened later.
 */
export type AnalysisKind =
  | "dependencies" | "impact" | "summary" | "quality" | "security" | "review" | "test-mapping" | "test-run";

type Definition = { title: string; tool: string; prompt: (target: string) => string };

const VERBATIM =
  "Reply with the tool's report lines exactly as returned, one per line, including every file path and line number. " +
  "Do not add findings of your own. If the tool cannot be run, say so and stop.";

export const ANALYSES: Record<AnalysisKind, Definition> = {
  dependencies: {
    title: "Dependency map", tool: "map_dependencies",
    prompt: () => `Call the map_dependencies tool for this project. ${VERBATIM}`,
  },
  impact: {
    title: "Change impact", tool: "analyze_change_impact",
    prompt: (target) => `Call the analyze_change_impact tool with target "${target}" and max_depth 3. ${VERBATIM}`,
  },
  summary: {
    title: "Repository summary", tool: "analyze_project",
    prompt: () => "Give me a repository overview: its purpose, main modules, entry points and how they connect. Cite source paths for each claim and state what the evidence does not show.",
  },
  quality: {
    title: "Code quality", tool: "analyze_code_quality",
    prompt: () => `Call the analyze_code_quality tool for this project. ${VERBATIM}`,
  },
  security: {
    title: "Security scan", tool: "scan_security_patterns",
    prompt: () => `Call the scan_security_patterns tool for this project. ${VERBATIM}`,
  },
  review: {
    title: "Engineering review", tool: "run_quality_review",
    prompt: () => `Call the run_quality_review tool for this project. ${VERBATIM}`,
  },
  "test-mapping": {
    title: "Test mapping", tool: "analyze_test_mapping",
    prompt: () => `Call the analyze_test_mapping tool for this project. ${VERBATIM}`,
  },
  "test-run": {
    title: "Test run", tool: "run_tests",
    prompt: () => `Call the run_tests tool to run this project's test suite in the sandbox. ${VERBATIM}`,
  },
};

const PREFIX = "Analysis: ";

export function analysisTitle(kind: AnalysisKind, target = ""): string {
  const title = `${PREFIX}${ANALYSES[kind].title}${target ? `: ${target}` : ""}`;
  return title.slice(0, 120);
}

export function isAnalysis(title: string): boolean {
  return title.startsWith(PREFIX);
}

export function displayTitle(title: string): string {
  return isAnalysis(title) ? title.slice(PREFIX.length) : title;
}

export function matchesAnalysis(title: string, kind: AnalysisKind): boolean {
  const base = `${PREFIX}${ANALYSES[kind].title}`;
  return title === base || title.startsWith(`${base}: `);
}
