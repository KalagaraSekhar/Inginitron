import type { Finding } from "../../api/analysis";
import { plural } from "../../lib/format";
import { href } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { ErrorState, EvidenceMark, Skeleton } from "../../ui/feedback";
import { AgentReport } from "../analysis/AgentReport";
import { EmptyProject } from "../analysis/CheckFrame";
import { useCheck } from "../analysis/useCheck";

const WEIGHT = { critical: 8, high: 5, medium: 2, low: 1, info: 0 } as const;

export function ReviewPage() {
  const { project, tree } = useWorkspace();
  return (
    <Page wide title="Engineering review" description="Where the static checks agree, and a second opinion from the model.">
      {tree.data && !tree.data.items.length ? <EmptyProject /> : (
        <div className="columns" key={project?.id}>
          <Section title="AI review"><AgentReport task="ai-review" intro="The agent inspects the source and writes up risks in order of severity, with the file and line for each." /></Section>
          <Section title="Static checks together" aside={<EvidenceMark level="static" />}><StaticSummary /></Section>
        </div>
      )}
    </Page>
  );
}

function StaticSummary() {
  const quality = useCheck("quality");
  const security = useCheck("security");
  const tests = useCheck("tests");
  const failed = [quality, security, tests].find((check) => check.error);
  if (failed) return <ErrorState message={failed.error} onRetry={failed.refresh} />;
  if (!quality.data || !security.data || !tests.data) return <Skeleton rows={6} />;

  const untested = new Set(tests.data.unmatched_source_files);
  const files = new Map<string, Finding[]>();
  for (const finding of [...quality.data.findings, ...security.data.findings]) {
    if (finding.severity !== "info") files.set(finding.file, [...(files.get(finding.file) ?? []), finding]);
  }
  const score = (findings: Finding[]) => findings.reduce((sum, finding) => sum + WEIGHT[finding.severity], 0);
  const ranked = [...files].sort((a, b) => score(b[1]) - score(a[1]) || a[0].localeCompare(b[0])).slice(0, 8);

  return (
    <>
      <dl className="facts">
        <div><dt>Quality</dt><dd><a href={href("quality")}>{plural(quality.data.findings.length, "finding")}</a></dd></div>
        <div><dt>Security</dt><dd><a href={href("security")}>{plural(security.data.findings.length, "finding")}</a></dd></div>
        <div><dt>Tests</dt><dd><a href={href("tests")}>{untested.size ? `${untested.size} of ${plural(tests.data.source_files, "module")} without a matching test file` : "Every module has a matching test file"}</a></dd></div>
      </dl>
      {ranked.length > 0 && (
        <>
          <h3>Look here first</h3>
          <ol className="hotspots">{ranked.map(([file, findings]) => (
            <li key={file}><a href={href("files", file)}><span className="mono truncate">{file}</span><small>{plural(findings.length, "finding")}{untested.has(file) ? ", no matching test file" : ""}</small></a></li>
          ))}</ol>
        </>
      )}
    </>
  );
}
