/**
 * Work that needs the model. It runs as a chat request in a conversation of its
 * own, so the result is saved on the server. Static checks don't go through
 * here; they have their own endpoints (see api/analysis.ts).
 */
export type AgentTask = "architecture" | "ai-review";

export const AGENT_TASKS: Record<AgentTask, { title: string; prompt: string }> = {
  architecture: {
    title: "Repository summary",
    prompt: "Give me a repository overview: its purpose, main modules, entry points and how they connect. Cite source paths for each claim and state what the evidence does not show.",
  },
  "ai-review": {
    title: "AI review",
    prompt: "Review this project for correctness, risk and maintainability. Inspect the source before making a claim, cite the file and line for each point, order points by severity, and separate confirmed problems from suspicions. Do not claim tests passed unless you ran them.",
  },
};

/** Conversations with this prefix are listed as analyses instead of chats. */
const PREFIX = "Analysis: ";

export const analysisTitle = (task: AgentTask) => `${PREFIX}${AGENT_TASKS[task].title}`;
export const isAnalysis = (title: string) => title.startsWith(PREFIX);
export const displayTitle = (title: string) => (isAnalysis(title) ? title.slice(PREFIX.length) : title);
export const matchesAnalysis = (title: string, task: AgentTask) => title === analysisTitle(task);
