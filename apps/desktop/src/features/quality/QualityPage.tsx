import type { AnalysisKind } from "../../lib/analyses";
import { plural } from "../../lib/format";
import { parseFindings, parseSandbox, parseTestMapping, readCount } from "../../lib/reports";
import { href, navigate, useRoute } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Tabs } from "../../ui/controls";
import { Notice, Status } from "../../ui/feedback";
import { AnalysisPanel } from "../analysis/AnalysisPanel";
import { useAnalysis } from "../analysis/useAnalysis";
import { FindingsTable } from "./FindingsTable";

const TABS = [
  { id: "quality", label: "Code quality" }, { id: "security", label: "Security" }, { id: "review", label: "Engineering review" }, { id: "test-mapping", label: "Testing" },
] as const;
type Tab = (typeof TABS)[number]["id"];

const COPY: Record<"quality" | "security" | "review", { intro: string; limits: string }> = {
  quality: {
    intro: "Looks for long functions, high complexity and duplicated function bodies in Python files.",
    limits: "Python only. Complexity is an approximation and duplicates are exact structural matches, so each finding is a prompt to look, not a defect.",
  },
  security: {
    intro: "Looks for risky patterns in Python files, such as eval, shell commands, SQL built from strings and hardcoded secrets.",
    limits: "Pattern matching only. It doesn't trace data flow, prove that something can be exploited, or show that code without findings is safe.",
  },
  review: {
    intro: "Combines the quality, security and test checks into one report.",
    limits: "A static review of Python files. Nothing is executed, security results are indicators, and test mapping is not coverage.",
  },
};

export function QualityPage() {
  const { project } = useWorkspace();
  const part = useRoute().parts[0];
  const tab: Tab = TABS.find((item) => item.id === part)?.id ?? "quality";
  return (
    <Page wide title="Quality and security" description="Read-only checks. They point at code worth a look; only a sandbox test run shows behavior."
      tabs={<Tabs label="Checks" panelId="quality-panel" value={tab} onChange={(next) => navigate("quality", next)} items={[...TABS]} />}>
      <div id="quality-panel" role="tabpanel" key={`${project?.id}:${tab}`}>{tab === "test-mapping" ? <TestingTab /> : <FindingsTab kind={tab} />}</div>
    </Page>
  );
}

function FindingsTab({ kind }: { kind: "quality" | "security" | "review" }) {
  const analysis = useAnalysis(kind satisfies AnalysisKind);
  return (
    <AnalysisPanel analysis={analysis} {...COPY[kind]}>
      {(reply) => {
        const findings = parseFindings(reply);
        const files = readCount(reply, "Files analyzed");
        const reported = readCount(reply, "Findings") ?? readCount(reply, "Findings (including informational)");
        if (!findings.length && reported !== 0) return null;
        return (
          <>
            {reported !== null && reported > findings.length && <Notice tone="warning">The tool counted {plural(reported, "finding")}, but this reply lists {findings.length}. Run it again for the rest.</Notice>}
            {findings.length ? <FindingsTable findings={findings} filesAnalyzed={files} /> : <Notice tone="success" title="No findings reported">{files === null ? "The tool reported none." : `${plural(files, "Python file")} checked.`} That doesn't rule out problems these checks can't see.</Notice>}
          </>
        );
      }}
    </AnalysisPanel>
  );
}

function TestingTab() {
  const run = useAnalysis("test-run");
  const mapping = useAnalysis("test-mapping");
  return (
    <>
      <Section title="Sandbox test run">
        <AnalysisPanel analysis={run} evidence="agent" intro="Asks the agent to run the project's pytest suite in an isolated container."
          limits="The tests run on the server, but the result reaches you through the agent's reply. Only patch approval returns a test result directly.">
          {(reply) => {
            const result = parseSandbox(reply);
            return result && <p className="sandbox-line"><Status tone={result.status === "passed" ? "success" : "danger"}>Sandbox reported: {result.status}</Status><span className="muted">{result.message}</span></p>;
          }}
        </AnalysisPanel>
      </Section>
      <Section title="Test files by name">
        <AnalysisPanel analysis={mapping} intro="Pairs each Python module with a test file that follows the usual naming."
          limits="This compares file names. It isn't coverage, and a module without a match may still be tested elsewhere.">
          {(reply) => {
            const rows = parseTestMapping(reply).toSorted((a, b) => a.tests.length - b.tests.length || a.source.localeCompare(b.source));
            if (!rows.length) return null;
            const missing = rows.filter((row) => !row.tests.length).length;
            return (
              <>
                <p>{missing ? `${missing} of ${plural(rows.length, "module")} ${missing === 1 ? "has" : "have"} no test file with a matching name.` : `All ${plural(rows.length, "module")} have a test file with a matching name.`}</p>
                <div className="table-scroll table-tall"><table className="table">
                  <thead><tr><th>Module</th><th>Matching test files</th></tr></thead>
                  <tbody>{rows.map((row) => <tr key={row.source}><td className="mono"><a href={href("repository", "files", row.source)}>{row.source}</a></td><td className="mono">{row.tests.length ? row.tests.join(", ") : <span className="muted">None by name</span>}</td></tr>)}</tbody>
                </table></div>
              </>
            );
          }}
        </AnalysisPanel>
      </Section>
    </>
  );
}
