import { useEffect, useRef, useState } from "react";
import { BookMarked, Bug, Code2, FlaskConical, GitPullRequest, GitPullRequestDraft, RotateCw, X } from "lucide-react";
import { getConversation, type Conversation } from "../../api/conversations";
import { findDiffTarget } from "../../lib/compose";
import { fullTime, relativeTime } from "../../lib/format";
import { Markdown } from "../../lib/Markdown";
import { navigate } from "../../lib/router";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { CopyButton } from "../../ui/code";
import { Elapsed, ErrorState, EvidenceMark, Notice, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Mark";
import { MemoryForm } from "../memory/MemoryForm";

type Entry = { key: string; role: "user" | "assistant"; text: string; at: string | number };

const STARTERS = [
  { icon: Code2, title: "Understand this codebase", text: "Explain the architecture of this project with evidence from the source files." },
  { icon: Bug, title: "Investigate a bug", text: "Help me investigate a bug using source evidence. Start by inspecting the relevant files." },
  { icon: GitPullRequest, title: "Review a code change", text: "Review the current project for potential code quality issues and explain the evidence." },
  { icon: FlaskConical, title: "Run diagnostics", text: "Help me run and understand the project tests. Do not modify files without approval." },
];
const LONG_MESSAGE = 900;

export function Thread({ conversation, conversationId, find }: { conversation: Conversation | null; conversationId: string | null; find: string }) {
  const { project, runs, sendMessage, dismissRun, setDraft } = useWorkspace();
  const mine = runs.filter((run) => run.conversationId === conversationId && run.kind === "chat").reverse();
  const detail = useResource(
    project && conversationId && `thread:${conversationId}`,
    () => getConversation(conversationId!, project!.id),
    mine.filter((run) => run.status !== "running").length,
  );
  const end = useRef<HTMLDivElement>(null);

  const saved = detail.data?.messages ?? [];
  const entries: Entry[] = saved.map((message, index) => ({ key: `s${index}`, role: message.role, text: message.content, at: message.created_at }));
  // Show a finished run from memory until the saved copy includes it.
  const unsaved = mine.filter((run) => run.status === "completed" && saved.length < run.baseline + 2);
  for (const run of unsaved) {
    entries.push({ key: `${run.id}q`, role: "user", text: run.prompt, at: run.startedAt }, { key: `${run.id}a`, role: "assistant", text: run.reply, at: run.finishedAt ?? run.startedAt });
  }
  const open = mine.filter((run) => run.status !== "completed");
  const needle = find.trim().toLowerCase();
  const visible = needle ? entries.filter((entry) => entry.text.toLowerCase().includes(needle)) : entries;

  const position = `${entries.length}:${open.length}`;
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [position]);

  if (conversationId && detail.loading && !detail.data && !mine.length) return <div className="thread"><div className="thread-inner"><Skeleton rows={6} label="Loading conversation" /></div></div>;

  if (!entries.length && !open.length && !detail.error) {
    return (
      <div className="thread thread-empty">
        <div className="thread-inner">
          <h2>What should we look at in {project?.name}?</h2>
          <ul className="starters">
            {STARTERS.map((starter) => (
              <li key={starter.title}><button type="button" onClick={() => { setDraft({ text: starter.text }); document.getElementById("composer-input")?.focus(); }}>
                <starter.icon size={17} aria-hidden /><span><strong>{starter.title}</strong><small>{starter.text}</small></span>
              </button></li>
            ))}
          </ul>
        </div>
      </div>
    );
  }

  return (
    <div className="thread" tabIndex={0} role="log" aria-label="Messages" aria-busy={open.some((run) => run.status === "running")}>
      <div className="thread-inner">
        {detail.error && <ErrorState message={detail.error} onRetry={detail.reload} />}
        {visible.map((entry) => entry.role === "user"
          ? <UserEntry key={entry.key} entry={entry} />
          : <AgentEntry key={entry.key} entry={entry} conversation={conversation} />)}
        {needle && !visible.length && <p className="muted">No message contains “{find}”.</p>}
        {open.map((run) => (
          <div key={run.id}>
            <UserEntry entry={{ key: run.id, role: "user", text: run.prompt, at: run.startedAt }} />
            {run.status === "running" ? (
              <div className="entry-running" role="status"><Mark size={20} active /><span>Working. Replies arrive in one piece when the agent finishes.</span><Elapsed since={run.startedAt} /></div>
            ) : (
              <Notice tone="danger" title="No reply was received" action={<>
                <Button size="sm" icon={RotateCw} onClick={() => { dismissRun(run.id); void sendMessage(run.prompt); }}>Send again</Button>
                <Button size="sm" variant="ghost" icon={X} onClick={() => { dismissRun(run.id); detail.reload(); }}>Dismiss</Button>
              </>}>{run.error}</Notice>
            )}
          </div>
        ))}
        <div ref={end} />
      </div>
    </div>
  );
}

function UserEntry({ entry }: { entry: Entry }) {
  const [expanded, setExpanded] = useState(false);
  const long = entry.text.length > LONG_MESSAGE;
  return (
    <article className="entry entry-user">
      <header><strong>You</strong><time title={fullTime(entry.at)}>{relativeTime(entry.at)}</time></header>
      <div className={long && !expanded ? "clamped" : undefined}><Markdown text={entry.text} /></div>
      {long && <Button size="sm" variant="ghost" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? "Show less" : "Show full message"}</Button>}
    </article>
  );
}

function AgentEntry({ entry, conversation }: { entry: Entry; conversation: Conversation | null }) {
  const { setPatchDraft } = useWorkspace();
  const [remembering, setRemembering] = useState(false);
  const diffTarget = findDiffTarget(entry.text);
  return (
    <article className="entry entry-agent">
      <header><Mark size={16} /><strong>INGINITRON</strong><time title={fullTime(entry.at)}>{relativeTime(entry.at)}</time><EvidenceMark level="agent" /></header>
      <Markdown text={entry.text} />
      {diffTarget && (
        <Notice title="This diff is a suggestion and can't be approved from chat" action={
          <Button size="sm" icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: diffTarget, issue: "" }); navigate("patches"); }}>Open patch review</Button>
        }>Patch review generates its own proposal for <code>{diffTarget}</code>, which you can approve or reject.</Notice>
      )}
      <footer>
        <CopyButton text={entry.text} label="Copy reply" />
        {conversation && <Button size="sm" variant="ghost" icon={BookMarked} onClick={() => setRemembering(true)}>Save to memory</Button>}
      </footer>
      {remembering && conversation && (
        <MemoryForm initial={{ content: entry.text.replace(/\s+/g, " ").trim().slice(0, 1200), conversationId: conversation.id, source: "conversation", projectId: conversation.project_id }} onClose={() => setRemembering(false)} />
      )}
    </article>
  );
}
