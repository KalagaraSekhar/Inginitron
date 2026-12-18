import { useEffect, useState } from "react";
import { FileCode2, X } from "lucide-react";
import { planRequest } from "../../api/agents";
import { describeTools, specialist } from "../../lib/agents";
import { duration, plural } from "../../lib/format";
import { href } from "../../lib/router";
import { useResource } from "../../lib/useResource";
import { useWorkspace, type Run } from "../../state/workspace";
import { Elapsed, Status } from "../../ui/feedback";

const TYPING_PAUSE_MS = 450;

export function ContextPanel() {
  const { runs, conversationId, draft, setDraft, instructions, project, tree, patches } = useWorkspace();
  const run = runs.find((item) => item.conversationId === conversationId && item.kind === "chat");
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id);
  const files = tree.data?.items.filter((item) => item.kind === "file").length;
  const projectLink = href("projects", project?.id ?? "");

  return (
    <aside className="workspace-panel" aria-label="Context">
      <section>
        <h2>Project</h2>
        <dl className="facts">
          <div><dt>Name</dt><dd><a href={projectLink}>{project?.name}</a></dd></div>
          <div><dt>Files</dt><dd>{files === undefined ? "Loading" : files === 0 ? <a href={projectLink}>None, import a folder</a> : <a href={href("files")}>{files.toLocaleString()}</a>}</dd></div>
          <div><dt>Instructions</dt><dd>{instructions.trim() ? "Added to each message" : "None"}</dd></div>
          {waiting.length > 0 && <div><dt>To review</dt><dd><a href={href("patches", waiting[0].id)}>{plural(waiting.length, "patch", "patches")}</a></dd></div>}
        </dl>
      </section>
      <section>
        <h2>Selected files</h2>
        {draft.files.length ? (
          <ul className="panel-files">{draft.files.map((path) => (
            <li key={path}><FileCode2 size={14} aria-hidden /><a className="mono truncate" title={path} href={href("files", path)}>{path}</a>
              <button type="button" aria-label={`Remove ${path}`} onClick={() => setDraft({ files: draft.files.filter((item) => item !== path) })}><X size={13} aria-hidden /></button></li>
          ))}</ul>
        ) : <p className="muted">Add project files from the composer to point the agent at them.</p>}
      </section>
      <Guidance text={draft.text} />
      {run && <section><h2>Latest request</h2><RunTimeline run={run} /></section>}
    </aside>
  );
}

/** Asks the server's orchestrator who would help, once typing pauses. */
function Guidance({ text }: { text: string }) {
  const [settled, setSettled] = useState("");
  const draft = text.trim();
  useEffect(() => {
    const timer = setTimeout(() => setSettled(draft), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [draft]);
  const plan = useResource(draft && settled && `plan:${settled}`, () => planRequest(settled));
  if (!draft) return null;
  return (
    <section aria-live="polite">
      <h2>Planned guidance</h2>
      {plan.error ? <p className="muted">Planning isn't available right now.</p> : !plan.data ? <p className="muted">Checking</p> : plan.data.length ? (
        <ul className="plan">{plan.data.map(({ agent }) => <li key={agent}><strong>{specialist(agent).name}</strong><small>{specialist(agent).purpose}</small></li>)}</ul>
      ) : <p className="muted">No specialist matches, so general guidance applies.</p>}
    </section>
  );
}

const STATUS = { running: "Waiting for the reply", completed: "Reply received", failed: "Failed", stopped: "Stopped waiting" } as const;

export function RunTimeline({ run }: { run: Run }) {
  const running = run.status === "running";
  const tools = describeTools(run.tools);
  return (
    <ol className="timeline">
      <li className="done"><strong>Request sent</strong><small>{new Date(run.startedAt).toLocaleTimeString([], { timeStyle: "short" })}</small></li>
      {run.specialists.length > 0 && <li className="done"><strong>Guidance prepared</strong><p>{run.specialists.map((id) => specialist(id).name).join(", ")}</p></li>}
      {tools.map((tool) => <li key={tool} className="done"><strong>{tool}</strong></li>)}
      <li className={running ? "now" : run.status === "completed" ? "done" : "failed"}>
        <Status tone={running ? "engineer" : run.status === "completed" ? "success" : run.status === "failed" ? "danger" : "warning"}>{STATUS[run.status]}</Status>
        <small>{running ? <Elapsed since={run.startedAt} /> : duration((run.finishedAt ?? run.startedAt) - run.startedAt)}</small>
        {running && <p>Steps are reported with the reply.</p>}
      </li>
    </ol>
  );
}
