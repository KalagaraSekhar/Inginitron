import { useState } from "react";
import { Bot, Network, SquareTerminal, Trash2 } from "lucide-react";
import { listSpecialists, planRequest, type Assignment } from "../../api/agents";
import { errorMessage } from "../../api/errors";
import { describeTools, specialist } from "../../lib/agents";
import { duration, relativeTime } from "../../lib/format";
import { navigate } from "../../lib/router";
import { useResource } from "../../lib/useResource";
import { Page, Section } from "../../shell/Page";
import { useWorkspace, type Run } from "../../state/workspace";
import { Button, Field, IconButton, Textarea } from "../../ui/controls";
import { Elapsed, EmptyState, ErrorState, Notice, Skeleton, Status, type Tone } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";

const RUN_STATUS: Record<Run["status"], { label: string; tone: Tone }> = {
  running: { label: "Running", tone: "engineer" }, completed: { label: "Completed", tone: "success" },
  failed: { label: "Failed", tone: "danger" }, stopped: { label: "Stopped waiting", tone: "warning" },
};
type Plan = { task: string; assignments: Assignment[] };

export function AgentsPage() {
  const { runs, project, openConversation, setDraft } = useWorkspace();
  const roster = useResource("specialists", listSpecialists);
  const [task, setTask] = useState("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const planned = new Set(plan?.assignments.map((item) => item.agent));
  const active = runs.some((run) => run.status === "running");

  async function prepare() {
    const text = task.trim();
    if (!text) return;
    setBusy(true);
    setError("");
    try {
      setPlan({ task: text, assignments: await planRequest(text) });
    } catch (caught) {
      setError(errorMessage(caught, "The plan could not be prepared."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page wide title="Agent orchestration" description="The orchestrator picks specialists for a request and combines their guidance. One model then does the work; specialists don't run separately.">
      <div className="orchestration">
        <section className="orchestration-request" aria-label="Request">
          <Field label="Describe a task">{(ids) => <Textarea {...ids} rows={5} maxLength={12000} value={task} onChange={(event) => setTask(event.target.value)} placeholder="Debug the login error and review the fix" />}</Field>
          <div className="actions">
            <Button variant="primary" icon={Network} busy={busy} disabled={!task.trim()} onClick={() => void prepare()}>Plan it</Button>
            <Button icon={SquareTerminal} disabled={!task.trim() || !project} onClick={() => { openConversation(null); setDraft({ text: task.trim() }); navigate("workspace"); }}>Open in workspace</Button>
          </div>
          {error && <Notice tone="danger">{error}</Notice>}
        </section>
        <section className="orchestration-map" aria-label="Specialists">
          <div className="orchestrator"><Mark size={34} motion={busy || active ? "busy" : "none"} /><div><strong>Orchestrator</strong><small>{busy ? "Planning" : active ? "A request is running" : plan ? `${plan.assignments.length ? "Plan ready" : "No specialist matched"}` : "Idle"}</small></div></div>
          {roster.error ? <ErrorState message={roster.error} onRetry={roster.reload} /> : !roster.data ? <Skeleton rows={4} /> : (
            <ul className="specialists">{roster.data.map((id) => (
              <li key={id} className={planned.has(id) ? "planned" : undefined}>
                <strong>{specialist(id).name}</strong>{planned.has(id) && <Status tone="engineer">Planned</Status>}
                <p>{specialist(id).purpose}</p>
              </li>
            ))}</ul>
          )}
        </section>
      </div>

      {plan && (
        <Section title="Plan" aside={<span className="muted">Prepared by the server. Nothing has run.</span>}>
          {plan.assignments.length ? (
            <ol className="plan-steps">{plan.assignments.map((item) => <li key={item.agent}><strong>{specialist(item.agent).name}</strong><p>{item.guidance}</p></li>)}</ol>
          ) : <p className="muted">No specialist phrase matches “{plan.task.length > 80 ? `${plan.task.slice(0, 80)}…` : plan.task}”. The model would work with general guidance.</p>}
        </Section>
      )}

      <Section title="Requests in this window">
        {runs.length ? <RunTable /> : <EmptyState icon={Bot} title="No requests yet" action={<Button icon={SquareTerminal} onClick={() => navigate("workspace")}>Open workspace</Button>}>Each chat or AI report you start is listed with the specialists consulted and the tools that ran.</EmptyState>}
      </Section>
    </Page>
  );
}

function RunTable() {
  const { runs, project, projects, dismissRun, openConversation, selectProject } = useWorkspace();
  function openRun(run: Run) {
    if (run.projectId !== project?.id) selectProject(run.projectId);
    else if (run.kind === "chat") openConversation(run.conversationId);
    navigate(run.kind === "chat" ? "workspace" : run.kind === "architecture" ? "architecture" : "review");
  }
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Requests"><table className="table">
      <thead><tr><th>Request</th><th>Status</th><th>Consulted</th><th>Tools used</th><th>Duration</th><th><span className="sr-only">Actions</span></th></tr></thead>
      <tbody>{runs.map((run) => {
        const done = run.status === "completed";
        return (
          <tr key={run.id}>
            <td className="cell-main">
              <button type="button" className="text-link" onClick={() => openRun(run)}>{run.label}</button>
              <small className={run.status === "failed" ? "over" : "muted"}>{run.status === "failed" ? run.error : `${projects.find((item) => item.id === run.projectId)?.name ?? "Archived project"}, ${relativeTime(run.startedAt)}`}</small>
            </td>
            <td><Status tone={RUN_STATUS[run.status].tone} pulse={run.status === "running"}>{RUN_STATUS[run.status].label}</Status></td>
            <td>{done ? run.specialists.map((id) => specialist(id).name).join(", ") || "General guidance" : <span className="muted">Not reported</span>}</td>
            <td>{done ? describeTools(run.tools).join("; ") || "None" : <span className="muted">Not reported</span>}</td>
            <td className="tabular">{run.finishedAt ? duration(run.finishedAt - run.startedAt) : <Elapsed since={run.startedAt} />}</td>
            <td>{run.status !== "running" && <IconButton icon={Trash2} label="Remove from this list" tip="left" onClick={() => dismissRun(run.id)} />}</td>
          </tr>
        );
      })}</tbody>
    </table></div>
  );
}
