import { useState, type FormEvent } from "react";
import { Waypoints } from "lucide-react";
import { parseImpact } from "../../lib/reports";
import { href } from "../../lib/router";
import { useWorkspace } from "../../state/workspace";
import { Button, Input } from "../../ui/controls";
import { Notice } from "../../ui/feedback";
import { AnalysisPanel } from "../analysis/AnalysisPanel";
import { useAnalysis } from "../analysis/useAnalysis";

export function ImpactTab({ initial }: { initial: string }) {
  const { tree } = useWorkspace();
  const analysis = useAnalysis("impact");
  const [target, setTarget] = useState(initial);
  const running = analysis.run?.status === "running";
  const paths = tree.data?.items.filter((item) => item.kind === "file" && item.name.endsWith(".py")) ?? [];

  function submit(event: FormEvent) {
    event.preventDefault();
    analysis.start(target.trim().replace(/"/g, ""));
  }

  return (
    <AnalysisPanel analysis={analysis} intro="Enter a Python file or function to list what imports or calls it, directly and up to three steps away."
      limits="Estimates from source text. Dynamic dispatch, reflection, runtime imports and ambiguous calls may be missing."
      controls={
        <form className="impact-form" onSubmit={submit}>
          <Input aria-label="File or symbol" className="mono" required maxLength={80} list="impact-files" placeholder="app/auth.py or verify_token" spellCheck={false} value={target} onChange={(event) => setTarget(event.target.value)} />
          <datalist id="impact-files">{paths.slice(0, 1000).map((item) => <option key={item.path} value={item.path} />)}</datalist>
          <Button type="submit" variant="primary" icon={Waypoints} busy={running} disabled={!target.trim()}>Analyze impact</Button>
        </form>
      }>
      {(reply) => {
        const report = parseImpact(reply);
        if (!report.found) return null;
        if (!report.matched.length) return <Notice tone="warning" title="Nothing matched that name">Use a path exactly as it appears in Files, or the name of a Python function or class.</Notice>;
        return (
          <div className="impact">
            <ImpactColumn title="Target" items={report.matched} empty="" />
            <ImpactColumn title="Directly affected" items={report.direct} empty="Nothing found that imports or calls it." />
            <ImpactColumn title="Indirectly affected" items={report.transitive} empty="Nothing further found." />
          </div>
        );
      }}
    </AnalysisPanel>
  );
}

function ImpactColumn({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  const { tree } = useWorkspace();
  const known = new Set(tree.data?.items.map((item) => item.path));
  return (
    <section><h3>{title}{items.length > 0 && <span className="count">{items.length}</span>}</h3>
      {items.length ? <ul>{items.map((item) => {
        const path = item.replace(/:\d+.*$/, "");
        return <li key={item} className="mono">{known.has(path) ? <a href={href("repository", "files", path)}>{item}</a> : item}</li>;
      })}</ul> : <p className="muted">{empty}</p>}
    </section>
  );
}
