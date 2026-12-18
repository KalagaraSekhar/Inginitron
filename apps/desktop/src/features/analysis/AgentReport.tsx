import { useState } from "react";
import { Play, RotateCw, Sparkles } from "lucide-react";
import { getConversation } from "../../api/conversations";
import { AGENT_TASKS, matchesAnalysis, type AgentTask } from "../../lib/analyses";
import { describeTools } from "../../lib/agents";
import { fullTime, relativeTime } from "../../lib/format";
import { Markdown } from "../../lib/Markdown";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../state/workspace";
import { Button, Select } from "../../ui/controls";
import { CopyButton } from "../../ui/code";
import { Elapsed, EmptyState, ErrorState, EvidenceMark, Notice, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";
import { EmptyProject } from "./CheckFrame";

/** A report written by the model. Results are saved as conversations, so they outlive the window. */
export function AgentReport({ task, intro }: { task: AgentTask; intro: string }) {
  const { conversations, runs, runAgentTask, stopWaiting, project, tree } = useWorkspace();
  const [chosenId, setChosenId] = useState<string | null>(null);
  const { title } = AGENT_TASKS[task];

  const history = (conversations.data ?? []).filter((item) => matchesAnalysis(item.title, task) && item.message_count > 0);
  const selected = history.find((item) => item.id === chosenId) ?? history[0] ?? null;
  const detail = useResource(project && selected && `analysis:${selected.id}`, () => getConversation(selected!.id, project!.id));
  const run = runs.find((item) => item.kind === task && item.projectId === project?.id) ?? null;
  const running = run?.status === "running";
  const saved = detail.data?.messages.findLast((message) => message.role === "assistant") ?? null;
  // Shows a fresh reply while the saved copy is still loading.
  const fresh = run?.status === "completed" && (!selected || (selected.id === run.conversationId && !saved)) ? run : null;
  const reply = fresh?.reply ?? saved?.content ?? null;
  const at = fresh?.finishedAt ?? saved?.created_at ?? null;
  const tools = run?.status === "completed" && (fresh || selected?.id === run.conversationId) ? describeTools(run.tools) : [];
  const error = conversations.error || detail.error;
  const start = () => { setChosenId(null); void runAgentTask(task); };

  if (tree.data && !tree.data.items.length) return <EmptyProject />;
  return (
    <div className="check">
      {(reply !== null || running) && (
        <div className="check-bar">
          <EvidenceMark level="agent" />
          {at !== null && <span className="muted" title={fullTime(at)}>Written {relativeTime(at)}</span>}
          {history.length > 1 && selected && (
            <Select aria-label="Earlier results" value={selected.id} onChange={(event) => setChosenId(event.target.value)}>
              {history.map((item) => <option key={item.id} value={item.id}>{fullTime(item.updated_at)}</option>)}
            </Select>
          )}
          {running && run ? <Button size="sm" onClick={() => stopWaiting(run.id)}>Stop waiting</Button> : <Button size="sm" icon={RotateCw} onClick={start}>Run again</Button>}
        </div>
      )}
      {running && run && (
        <div className="working" role="status"><Mark size={26} motion="busy" /><div><strong>{title} in progress</strong><p><Elapsed since={run.startedAt} /> elapsed. You can leave this page.</p></div></div>
      )}
      {(run?.status === "failed" || run?.status === "stopped") && <Notice tone={run.status === "failed" ? "danger" : "warning"} title={run.status === "failed" ? `${title} failed` : `${title} stopped`}>{run.error}</Notice>}
      {error && <ErrorState message={error} onRetry={() => { conversations.reload(); detail.reload(); }} />}
      {reply !== null ? (
        <article className="report"><CopyButton text={reply} label="Copy report" /><Markdown text={reply} />{tools.length > 0 && <p className="fine">Tools used: {tools.join("; ")}.</p>}</article>
      ) : detail.loading || (conversations.loading && !conversations.data) ? <Skeleton rows={6} /> : !running && !error && (
        <EmptyState icon={Sparkles} title={`No ${title === "AI review" ? "AI review" : title.toLowerCase()} yet`} action={<Button variant="primary" icon={Play} onClick={start}>Run {title === "AI review" ? "AI review" : title.toLowerCase()}</Button>}>{intro}</EmptyState>
      )}
    </div>
  );
}
