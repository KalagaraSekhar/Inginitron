import { predictRouting } from "../../lib/agents";
import { duration, plural } from "../../lib/format";
import { href } from "../../lib/router";
import { useWorkspace, type Run } from "../../state/workspace";
import { Elapsed, Status } from "../../ui/feedback";

/** What this window knows about the current request, and what the API leaves out. */
export function RunPanel() {
  const { runs, conversationId, draft, instructions, project, tree, patches } = useWorkspace();
  const run = runs.find((item) => item.conversationId === conversationId && item.kind === "chat");
  const routing = predictRouting(draft.text.trim() || run?.prompt || "");
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id);
  const files = tree.data?.items.filter((item) => item.kind === "file").length;

  return (
    <aside className="workspace-run" aria-label="Run details">
      <section>
        <h2>Latest run</h2>
        {run ? <RunTimeline run={run} /> : <p className="muted">Send a message to follow its progress here.</p>}
      </section>
      <section>
        <h2>Likely specialists</h2>
        {routing.length ? (
          <ul className="routing">{routing.map(({ agent, keyword }) => <li key={agent.id}><strong>{agent.name}</strong><small>matches “{keyword}”</small></li>)}</ul>
        ) : <p className="muted">{draft.text.trim() || run ? "No specialist phrase matched, so general guidance applies." : "Start typing to see who would be consulted."}</p>}
        <p className="fine">Predicted from the orchestrator's phrase rules. The API doesn't report the actual assignment. <a href={href("agents")}>About agents</a></p>
      </section>
      <section>
        <h2>Context</h2>
        <dl className="facts">
          <div><dt>Project</dt><dd><a href={href("projects", project?.id ?? "")}>{project?.name}</a></dd></div>
          <div><dt>Files</dt><dd>{files === undefined ? "Loading" : files === 0 ? <a href={href("projects", project?.id ?? "")}>None, import a folder</a> : files.toLocaleString()}</dd></div>
          <div><dt>Pointed at</dt><dd>{plural(draft.files.length + draft.attachments.length, "file")}</dd></div>
          <div><dt>Instructions</dt><dd>{instructions.trim() ? "On" : "None"}</dd></div>
          {waiting.length > 0 && <div><dt>Waiting for you</dt><dd><a href={href("patches", waiting[0].id)}>{plural(waiting.length, "patch", "patches")}</a></dd></div>}
        </dl>
      </section>
    </aside>
  );
}

export function RunTimeline({ run }: { run: Run }) {
  return (
    <ol className="timeline">
      <li className="done"><strong>Request sent</strong><small>{new Date(run.startedAt).toLocaleTimeString([], { timeStyle: "short" })}</small></li>
      <li className={run.status === "running" ? "now" : "done"}>
        <strong>Agent processing</strong>
        <small>{run.status === "running" ? <Elapsed since={run.startedAt} /> : duration((run.finishedAt ?? run.startedAt) - run.startedAt)}</small>
        {run.status === "running" && <p>Tool calls aren't reported until the reply arrives.</p>}
      </li>
      <li className={run.status === "running" ? "next" : run.status === "failed" ? "failed" : "done"}>
        {run.status === "running" ? <strong>Reply</strong> : <Status tone={run.status === "failed" ? "danger" : "success"}>{run.status === "failed" ? "Failed" : "Reply received"}</Status>}
      </li>
    </ol>
  );
}
