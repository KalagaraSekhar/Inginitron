import { useState } from "react";
import type { CheckResults } from "../../api/analysis";
import { plural } from "../../lib/format";
import { href } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { EmptyState } from "../../ui/feedback";
import { Waypoints } from "lucide-react";
import { CheckFrame } from "../analysis/CheckFrame";
import { useCheck } from "../analysis/useCheck";
import { DependencyGraph } from "./DependencyGraph";

export function DependenciesPage() {
  const { project } = useWorkspace();
  const check = useCheck("dependencies");
  return (
    <Page wide title="Dependencies" description="Which Python files import each other.">
      <CheckFrame key={project?.id} check={check} limits="Python imports read from source. Imports made at run time aren't resolved, and other languages aren't covered.">
        {(data) => <Report data={data} />}
      </CheckFrame>
    </Page>
  );
}

function Report({ data }: { data: CheckResults["dependencies"] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const { edges, external_or_unresolved_imports: external } = data;
  if (!edges.length) {
    return <EmptyState icon={Waypoints} title="No local imports found">{plural(data.files_analyzed.length, "Python file")} read. None imports another file in this project.</EmptyState>;
  }
  const shown = selected ? edges.filter((edge) => edge.source_file === selected || edge.target_file === selected) : edges;
  return (
    <>
      <DependencyGraph edges={edges} selected={selected} onSelect={setSelected} />
      <Section title={selected ? `Links of ${selected}` : plural(edges.length, "link")} aside={selected && <span className="inline-actions"><a href={href("files", selected)}>Open file</a><a href={href("impact", selected)}>Change impact</a><Button size="sm" variant="ghost" onClick={() => setSelected(null)}>Show all</Button></span>}>
        <div className="table-scroll table-tall" tabIndex={0} role="region" aria-label="Dependency links"><table className="table">
          <thead><tr><th>File</th><th>Line</th><th>Imports</th></tr></thead>
          <tbody>{shown.map((edge, index) => <tr key={index}><td className="mono"><a href={href("files", edge.source_file)}>{edge.source_file}</a></td><td className="tabular">{edge.line}</td><td className="mono"><a href={href("files", edge.target_file)}>{edge.target_file}</a></td></tr>)}</tbody>
        </table></div>
      </Section>
      {external.length > 0 && <details className="disclosure"><summary>{plural(external.length, "external or unresolved import")}</summary>
        <ul className="plain-list">{external.map((item, index) => <li key={index} className="mono">{item.target} <span className="muted">{item.source_file}:{item.line}</span></li>)}</ul>
      </details>}
    </>
  );
}
