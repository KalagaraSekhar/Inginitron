/** Display text for the specialists in `app/agents`. The roster itself comes from the API. */
const SPECIALISTS: Record<string, { name: string; purpose: string }> = {
  debug_agent: { name: "Debug specialist", purpose: "Traces failures and separates confirmed causes from guesses." },
  review_agent: { name: "Review specialist", purpose: "Checks findings and fixes for correctness, risk and regressions." },
  research_agent: { name: "Research specialist", purpose: "Finds relevant code and documentation in the repository." },
  code_analyst: { name: "Code analyst", purpose: "Explains how code is structured and how it behaves." },
};

export function specialist(id: string): { name: string; purpose: string } {
  return SPECIALISTS[id] ?? { name: id.replace(/_/g, " ").replace(/^./, (letter) => letter.toUpperCase()), purpose: "" };
}

const TOOLS: Record<string, string> = {
  list_project_files: "Listed files", read_file: "Read a file", search_code: "Searched code", run_tests: "Ran tests",
  analyze_project: "Read project overview", debug_project: "Collected debugging evidence", ask_project: "Searched the index",
  get_exact_variable_value: "Looked up a value", create_patch_proposal: "Drafted a patch", map_dependencies: "Mapped dependencies",
  analyze_change_impact: "Analyzed change impact", analyze_code_quality: "Checked code quality", scan_security_patterns: "Scanned security patterns",
  analyze_test_mapping: "Mapped tests", run_quality_review: "Ran an engineering review",
};

/** Groups repeated calls: ["read_file", "read_file"] becomes "Read a file, 2 times". */
export function describeTools(tools: string[]): string[] {
  const counts = new Map<string, number>();
  for (const tool of tools) {
    const name = tool.replace(/_tool$/, "");
    counts.set(name, (counts.get(name) ?? 0) + 1);
  }
  return [...counts].map(([name, count]) => `${TOOLS[name] ?? name}${count > 1 ? `, ${count} times` : ""}`);
}
