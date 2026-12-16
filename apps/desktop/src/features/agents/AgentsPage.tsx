import { useState } from "react";
import { Bot, SquareTerminal, Trash2 } from "lucide-react";
import { ORCHESTRATOR, predictRouting, SPECIALISTS } from "../../lib/agents";
import { duration, plural, relativeTime } from "../../lib/format";
import { href, navigate } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, Field, IconButton, Textarea } from "../../ui/controls";
import { Elapsed, EmptyState, Notice, Status } from "../../ui/feedback";

export function AgentsPage() {
  const { runs, patches, projects, project, dismissRun, openConversation, selectProject, setDraft } = useWorkspace();
  const [task, setTask] = useState("");
  const matches = predictRouting(task);
  const running = runs.some((run) => run.status === "running");
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id);

  return (
    <Page wide title="Agents" description="One orchestrator prepares guidance from four specialists. The model then works through the request with that guidance.">
      <Notice title="Specialists plan; they don't run on their own">
        Each one contributes instructions, not separate work. The API returns a single reply and doesn't say which specialists were consulted, so no individual status is shown.
      </Notice>

      <Section title="Requests in this window">
        {waiting.length > 0 && <a className="next-action" href={href("patches", waiting[0].id)}><Status tone="warning">Waiting for approval</Status><span>{plural(waiting.length, "patch", "patches")} in {project?.name}</span></a>}
        {runs.length ? (
          <div className="table-scroll"><table className="table">
            <thead><tr><th>Request</th><th>Project</th><th>Status</th><th>Duration</th><th>Started</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>{runs.map((run) => (
              <tr key={run.id}>
                <td className="cell-main">
                  <button type="button" className="text-link" onClick={() => {
                    selectProject(run.projectId);
                    if (run.kind === "chat" && run.projectId === project?.id) { openConversation(run.conversationId); navigate("workspace"); }
                    else if (run.kind === "chat") navigate("workspace");
                    else if (run.kind === "dependencies" || run.kind === "impact" || run.kind === "summary") navigate("repository", run.kind);
                    else navigate("quality", run.kind === "test-run" ? "test-mapping" : run.kind);
                  }}>{run.label}</button>
                  {run.error && <small className="over">{run.error}</small>}
                </td>
                <td>{projects.find((item) => item.id === run.projectId)?.name ?? "Archived project"}</td>
                <td><Status tone={run.status === "running" ? "engineer" : run.status === "failed" ? "danger" : "success"} pulse={run.status === "running"}>{run.status === "running" ? "Running" : run.status === "failed" ? "Failed" : "Completed"}</Status></td>
                <td className="tabular">{run.finishedAt ? duration(run.finishedAt - run.startedAt) : <Elapsed since={run.startedAt} />}</td>
                <td>{relativeTime(run.startedAt)}</td>
                <td>{run.status !== "running" && <IconButton icon={Trash2} label="Remove from this list" tip="left" onClick={() => dismissRun(run.id)} />}</td>
              </tr>
            ))}</tbody>
          </table></div>
        ) : <EmptyState icon={Bot} title="No requests yet" action={<Button icon={SquareTerminal} onClick={() => navigate("workspace")}>Open workspace</Button>}>Chats and analyses you start are tracked here until you close or reload the window.</EmptyState>}
      </Section>

      <div className="columns">
        <Section title="Roster">
          <div className="roster">
            <article className="roster-lead">
              <header><h3>{ORCHESTRATOR.name}</h3><Status tone={running ? "engineer" : "neutral"} pulse={running}>{running ? "Request in progress" : "Idle"}</Status></header>
              <p>{ORCHESTRATOR.purpose}</p>
            </article>
            <div className="roster-team">
              {SPECIALISTS.map((agent) => (
                <article key={agent.id} className={matches.some((match) => match.agent.id === agent.id) ? "matched" : undefined}>
                  <h3>{agent.name}</h3><p>{agent.purpose}</p><p className="fine">{agent.guidance}</p>
                </article>
              ))}
            </div>
          </div>
        </Section>
        <Section title="Try a request">
          <Field label="Request text" hint="Predicts who would be consulted, using the orchestrator's phrase rules. Nothing is sent.">
            {(ids) => <Textarea {...ids} rows={4} value={task} onChange={(event) => setTask(event.target.value)} placeholder="Example: Debug the login error and review the fix" />}
          </Field>
          {task.trim() && (matches.length ? (
            <ol className="routing" aria-live="polite">{matches.map(({ agent, keyword }) => <li key={agent.id}><strong>{agent.name}</strong><small>matches “{keyword}”</small></li>)}</ol>
          ) : <p className="muted" aria-live="polite">No phrase matches. The model would work with general guidance.</p>)}
          <Button disabled={!task.trim() || !project} onClick={() => { openConversation(null); setDraft({ text: task }); navigate("workspace"); }}>Use in a new chat</Button>
        </Section>
      </div>
    </Page>
  );
}
