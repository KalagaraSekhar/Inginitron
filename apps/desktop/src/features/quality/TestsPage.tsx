import { FlaskConical, Play } from "lucide-react";
import type { TestRun } from "../../api/analysis";
import { fullTime, plural, relativeTime } from "../../lib/format";
import { href } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { CopyButton } from "../../ui/code";
import { Elapsed, EmptyState, ErrorState, EvidenceMark, Status, type Tone } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";
import { CheckFrame, EmptyProject } from "../analysis/CheckFrame";
import { useCheck } from "../analysis/useCheck";

const RESULTS: Record<TestRun["status"], { label: string; tone: Tone; help?: string }> = {
  passed: { label: "Tests passed", tone: "success" },
  failed: { label: "Tests did not pass", tone: "danger" },
  timeout: { label: "Timed out, no result", tone: "warning" },
  unavailable: { label: "Not run, sandbox unavailable", tone: "warning", help: "Start Docker on the computer that runs the backend, then try again." },
  error: { label: "Not run, sandbox error", tone: "warning" },
};

export function TestsPage() {
  const { project, tree } = useWorkspace();
  const mapping = useCheck("tests");
  return (
    <Page wide title="Test diagnostics" description="Run the project's tests in an isolated sandbox, and see which modules have none.">
      {tree.data && !tree.data.items.length ? <EmptyProject /> : (
        <>
          <SandboxRun />
          <Section title="Test files by name">
            <CheckFrame key={project?.id} check={mapping} limits="This compares file names. It isn't coverage, and a module without a match may still be tested elsewhere.">
              {(data) => {
                const rows = data.mappings.toSorted((a, b) => a.matching_test_files.length - b.matching_test_files.length || a.source_file.localeCompare(b.source_file));
                if (!rows.length) return <p className="muted">No Python modules found.</p>;
                const missing = data.unmatched_source_files.length;
                return (
                  <>
                    <p>{missing ? `${missing} of ${plural(rows.length, "module")} ${missing === 1 ? "has" : "have"} no test file with a matching name.` : `All ${plural(rows.length, "module")} have a test file with a matching name.`} {plural(data.test_functions, "test function")} found in {plural(data.test_files, "test file")}.</p>
                    <div className="table-scroll table-tall" tabIndex={0} role="region" aria-label="Modules and matching tests"><table className="table">
                      <thead><tr><th>Module</th><th>Matching test files</th></tr></thead>
                      <tbody>{rows.map((row) => (
                        <tr key={row.source_file}><td className="mono"><a href={href("files", row.source_file)}>{row.source_file}</a></td>
                          <td className="mono">{row.matching_test_files.length ? row.matching_test_files.map((path, index) => <span key={path}>{index > 0 && ", "}<a href={href("files", path)}>{path}</a></span>) : <span className="muted">None by name</span>}</td></tr>
                      ))}</tbody>
                    </table></div>
                  </>
                );
              }}
            </CheckFrame>
          </Section>
        </>
      )}
    </Page>
  );
}

function SandboxRun() {
  const { tests, runTests } = useWorkspace();
  const { running, startedAt, result, at, error } = tests;
  const view = result && RESULTS[result.status];
  return (
    <Section title="Sandbox run" aside={<Button variant="primary" icon={Play} busy={running} onClick={() => void runTests()}>{running ? "Running" : result ? "Run again" : "Run tests"}</Button>}>
      {running && <div className="working" role="status"><Mark size={26} motion="busy" /><div><strong>Running pytest in the sandbox</strong><p><Elapsed since={startedAt} /> elapsed. The sandbox stops after 150 seconds.</p></div></div>}
      {error && !running && <ErrorState message={error} onRetry={() => void runTests()} />}
      {result && view && !running && (
        <div className={`test-result tone-${view.tone}`}>
          <header>
            <Status tone={view.tone}>{view.label}</Status>
            <span className="muted" title={at ? fullTime(at) : undefined}>{at && relativeTime(at)}, {result.duration_seconds} s</span>
            {(result.status === "passed" || result.status === "failed") && <EvidenceMark level="verified" label="Reported by the sandbox" />}
          </header>
          <p>{result.message} {view.help}</p>
          {result.output.trim() && <details className="disclosure" open={result.status === "failed"}><summary>Test output</summary><div className="output"><CopyButton text={result.output} label="Copy output" /><pre tabIndex={0}>{result.output.trim()}</pre></div></details>}
        </div>
      )}
      {!result && !running && !error && <EmptyState icon={FlaskConical} title="Not run in this window">Tests run with pytest in Docker, without network access and with your files read-only.</EmptyState>}
    </Section>
  );
}
