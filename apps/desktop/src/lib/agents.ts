/**
 * Mirrors the specialists in `app/agents`. Keep the phrases in step with each
 * agent's KEYWORDS: the API does not report routing, so the interface can only
 * predict it, and always says so.
 */
export type Specialist = { id: string; name: string; purpose: string; guidance: string; keywords: string[] };

export const ORCHESTRATOR = {
  id: "orchestrator", name: "Orchestrator",
  purpose: "Reads each request, matches it to specialists and prepares their combined guidance for the model.",
};

/** Listed in the order the orchestrator checks them. */
export const SPECIALISTS: Specialist[] = [
  {
    id: "debug_agent", name: "Debug agent", purpose: "Traces failures and separates confirmed causes from hypotheses.",
    guidance: "Inspect source, reproduce when practical, use test results as evidence.",
    keywords: ["debug", "bug", "error", "exception", "traceback", "crash", "failing test", "test failure", "not working", "doesn't work", "does not work"],
  },
  {
    id: "review_agent", name: "Review agent", purpose: "Checks findings and proposed fixes for correctness, risk and regressions.",
    guidance: "Separate verified findings from assumptions; never claim tests passed without evidence.",
    keywords: ["review", "check the proposed fix", "check for risks", "validate the solution", "verify the fix"],
  },
  {
    id: "research_agent", name: "Research agent", purpose: "Finds relevant repository context and documentation.",
    guidance: "Retrieve context, verify important claims against source, name the gaps.",
    keywords: ["search the repository", "search the codebase", "find documentation", "research the project", "according to the code", "according to the repository", "what does the project say", "project documentation", "where is this documented", "find relevant context", "find in the codebase", "find in the repository", "search for", "locate the function", "locate the class", "in the codebase"],
  },
  {
    id: "code_analyst", name: "Code analyst", purpose: "Explains how code is structured and how it behaves.",
    guidance: "Inspect files and search results before explaining; do not invent source.",
    keywords: ["explain code", "understand code", "analyze code", "analyse code", "code structure", "how does", "where is", "find the function", "inspect code"],
  },
];

export function predictRouting(task: string): { agent: Specialist; keyword: string }[] {
  const text = task.toLowerCase();
  return SPECIALISTS.flatMap((agent) => {
    const keyword = agent.keywords.find((phrase) => text.includes(phrase));
    return keyword ? [{ agent, keyword }] : [];
  });
}
