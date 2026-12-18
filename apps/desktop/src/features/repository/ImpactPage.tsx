import { useState, type FormEvent } from "react";
import { Radius } from "lucide-react";
import { analyzeImpact, type Impact } from "../../api/analysis";
import { plural } from "../../lib/format";
import { href, navigate, useRoute } from "../../lib/router";
import { namesakes } from "../../lib/tree";
import { useResource } from "../../lib/useResource";
import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, Input } from "../../ui/controls";
import { EmptyState, ErrorState, EvidenceMark, Notice, Skeleton } from "../../ui/feedback";
import { EmptyProject } from "../analysis/CheckFrame";

const TEST_FILE = /(^|\/)(test_[^/]*|[^/]*_test)\.py$/;
const fileOf = (item: string) => item.replace(/:\d+.*$/, "");

export function ImpactPage() {
  const { project, tree } = useWorkspace();
  const target = useRoute().parts[0] ?? "";
  const impact = useResource(project && target && `impact:${project.id}:${target}`, () => analyzeImpact(project!.id, target));
  const python = tree.data?.items.filter((item) => item.kind === "file" && item.name.endsWith(".py")) ?? [];
  return (
    <Page wide title="Change impact" description="What could be affected if you change a Python file, function or class.">
      {tree.data && !tree.data.items.length ? <EmptyProject /> : (
        <>
          <TargetForm key={target} initial={target} busy={impact.loading} paths={python.map((item) => item.path)} />
          {impact.error ? <ErrorState message={impact.error} onRetry={impact.reload} /> : !target ? (
            <EmptyState icon={Radius} title="Pick something to change">Enter a file path or a name such as <code>verify_token</code>. You'll see what imports or calls it, up to three steps away.</EmptyState>
          ) : impact.data ? <Report data={impact.data} /> : <Skeleton rows={5} label="Tracing what depends on it" />}
        </>
      )}
    </Page>
  );
}

function TargetForm({ initial, busy, paths }: { initial: string; busy: boolean; paths: string[] }) {
  const [target, setTarget] = useState(initial);
  const submit = (event: FormEvent) => { event.preventDefault(); if (target.trim()) navigate("impact", target.trim()); };
  return (
    <form className="impact-form" onSubmit={submit}>
      <Input aria-label="File or symbol" className="mono" required maxLength={500} list="impact-files" placeholder="app/auth.py or verify_token" spellCheck={false} autoComplete="off" value={target} onChange={(event) => setTarget(event.target.value)} />
      <datalist id="impact-files">{paths.slice(0, 1000).map((path) => <option key={path} value={path} />)}</datalist>
      <Button type="submit" variant="primary" icon={Radius} busy={busy} disabled={!target.trim()}>Analyze impact</Button>
    </form>
  );
}

function Report({ data }: { data: Impact }) {
  const { tree } = useWorkspace();
  const matched = [...data.matched_files, ...data.matched_symbols];
  if (!matched.length) return <Notice tone="warning" title="Nothing matched that name">Use a path exactly as it appears in the explorer, or the name of a Python function or class.</Notice>;
  const affected = [...data.directly_affected, ...data.transitively_affected];
  const byName = data.matched_files.flatMap((path) => namesakes(tree.data?.items ?? [], path));
  const tests = [...new Set([...affected.map(fileOf), ...byName])].filter((path) => TEST_FILE.test(path));
  const notTest = (item: string) => !TEST_FILE.test(fileOf(item));
  return (
    <div className="check">
      <div className="check-bar"><EvidenceMark level="static" label="Estimated from static analysis" /></div>
      <div className="impact">
        <ImpactColumn title="Changing" items={matched} empty="" />
        <ImpactColumn title="Directly affected" items={data.directly_affected.filter(notTest)} empty="Nothing found that imports or calls it." />
        <ImpactColumn title="Possibly affected" items={data.transitively_affected.filter(notTest)} empty="Nothing further found." />
        <ImpactColumn title="Tests to run" items={tests} empty="No test file imports it or shares its name." />
      </div>
      <p className="limits"><strong>Limits.</strong> Read from source text, not from a running program. Dynamic calls, reflection and dependency injection can be missed{data.unresolved_calls.length > 0 && `; ${plural(data.unresolved_calls.length, "call")}${data.unresolved_calls.length === 100 ? " or more" : ""} couldn't be resolved`}. The test list is not coverage.</p>
    </div>
  );
}

function ImpactColumn({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  const { tree } = useWorkspace();
  const known = new Set(tree.data?.items.map((item) => item.path));
  return (
    <section><h2>{title}{items.length > 0 && <span className="count">{items.length}</span>}</h2>
      {items.length ? <ul>{items.map((item) => <li key={item} className="mono">{known.has(fileOf(item)) ? <a href={href("files", fileOf(item))}>{item}</a> : item}</li>)}</ul> : <p className="muted">{empty}</p>}
    </section>
  );
}
