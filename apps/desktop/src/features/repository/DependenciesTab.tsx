import { useState } from "react";
import { plural } from "../../lib/format";
import { parseDependencies } from "../../lib/reports";
import { href } from "../../lib/router";
import { Section } from "../../shell/Page";
import { Button } from "../../ui/controls";
import { Notice } from "../../ui/feedback";
import { AnalysisPanel } from "../analysis/AnalysisPanel";
import { useAnalysis } from "../analysis/useAnalysis";
import { DependencyGraph } from "./DependencyGraph";

export function DependenciesTab() {
  const analysis = useAnalysis("dependencies");
  return (
    <AnalysisPanel analysis={analysis} intro="Maps which Python files import each other, with the line of each import."
      limits="Python imports read from source. Imports made at run time aren't resolved, other languages aren't covered, and the tool lists at most 100 links.">
      {(reply) => <DependencyResult reply={reply} />}
    </AnalysisPanel>
  );
}

function DependencyResult({ reply }: { reply: string }) {
  const [selected, setSelected] = useState<string | null>(null);
  const { edges, external, reportedEdges } = parseDependencies(reply);
  if (!edges.length) {
    return reportedEdges === null && !external.length ? (
      <Notice tone="warning" title="No dependency links could be read from this reply">The agent may have reworded the report. Read the full reply below, or run it again.</Notice>
    ) : <Notice title="No local links found">The tool reported no Python files importing each other{external.length ? `, and ${plural(external.length, "external or unresolved import")}` : ""}.</Notice>;
  }
  const shown = selected ? edges.filter((edge) => edge.source === selected || edge.target === selected) : edges;
  return (
    <>
      {reportedEdges !== null && reportedEdges > edges.length && <Notice tone="warning">The tool counted {plural(reportedEdges, "link")}, but this reply lists {edges.length}. The graph is incomplete.</Notice>}
      <DependencyGraph edges={edges} selected={selected} onSelect={setSelected} />
      <Section title={selected ? `Links of ${selected}` : `All links (${edges.length})`} aside={selected && <span className="inline-actions"><a href={href("repository", "files", selected)}>Open file</a><Button size="sm" variant="ghost" onClick={() => setSelected(null)}>Show all</Button></span>}>
        <div className="table-scroll table-tall"><table className="table">
          <thead><tr><th>File</th><th>Line</th><th>Imports</th></tr></thead>
          <tbody>{shown.map((edge, index) => <tr key={index}><td className="mono">{edge.source}</td><td className="tabular">{edge.line}</td><td className="mono">{edge.target}</td></tr>)}</tbody>
        </table></div>
      </Section>
      {external.length > 0 && <details className="reply"><summary>External or unresolved imports ({external.length} listed)</summary>
        <ul className="plain-list">{external.map((item, index) => <li key={index} className="mono">{item.target} <span className="muted">{item.source}:{item.line}</span></li>)}</ul>
      </details>}
    </>
  );
}
