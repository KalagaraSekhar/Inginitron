import { useEffect, useRef, useState } from "react";
import { BookMarked, Boxes, Bug, FlaskConical, GitPullRequestDraft, RotateCw, ScanSearch, X } from "lucide-react";
import { getConversation, type Conversation } from "../../api/conversations";
import { describeTools, specialist } from "../../lib/agents";
import { findDiffTarget } from "../../lib/compose";
import { fullTime, relativeTime } from "../../lib/format";
import { Markdown } from "../../lib/Markdown";
import { navigate } from "../../lib/router";
import { useResource } from "../../lib/useResource";
import { useWorkspace, type Run } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { CopyButton } from "../../ui/code";
import { Elapsed, ErrorState, EvidenceMark, Notice, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";
import { MemoryForm } from "../memory/MemoryForm";

type Entry = { key: string; role: "user" | "assistant"; text: string; at: string | number; run?: Run };

const STARTERS = [
  { icon: Boxes, title: "Explain the architecture", text: "Explain the architecture of this project with evidence from the source files." },
  { icon: Bug, title: "Investigate a bug", text: "Help me investigate a bug using source evidence. Start by inspecting the relevant files." },
  { icon: ScanSearch, title: "Review the code", text: "Review the current project for potential code quality issues and explain the evidence." },
  { icon: FlaskConical, title: "Run the tests", text: "Help me run and understand the project tests. Do not modify files without approval." },
];
const LONG_MESSAGE = 700;

export function Thread({ conversation, conversationId, find }: { conversation: Conversation | null; conversationId: string | null; find: string }) {
  const { project, runs, sendMessage, stopWaiting, dismissRun, setDraft } = useWorkspace();
  const mine = runs.filter((run) => run.conversationId === conversationId && run.kind === "chat").reverse();
  const detail = useResource(
    project && conversationId && `thread:${conversationId}`,
    () => getConversation(conversationId!, project!.id),
    mine.filter((run) => run.status !== "running").length,
  );
  const end = useRef<HTMLDivElement>(null);

  const saved = detail.data?.messages ?? [];
  const entries: Entry[] = saved.map((message, index) => ({
    key: `m${index}`, role: message.role, text: message.content, at: message.created_at,
    run: message.role === "assistant" ? mine.find((run) => run.status === "completed" && run.reply === message.content) : undefined,
  }));
  // Show a finished run from memory until the saved copy includes it.
  for (const run of mine.filter((item) => item.status === "completed" && saved.length < item.baseline + 2)) {
    entries.push({ key: `m${entries.length}`, role: "user", text: run.prompt, at: run.startedAt }, { key: `m${entries.length + 1}`, role: "assistant", text: run.reply, at: run.finishedAt ?? run.startedAt, run });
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
          <Mark size={52} motion="enter" />
          <h2>What should we work on in {project?.name}?</h2>
          <ul className="starters">
            {STARTERS.map((starter) => (
              <li key={starter.title}><button type="button" onClick={() => { setDraft({ text: starter.text }); document.getElementById("composer-input")?.focus(); }}>
                <starter.icon size={17} aria-hidden />{starter.title}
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
          ? <UserMessage key={entry.key} text={entry.text} at={entry.at} />
          : <AgentMessage key={entry.key} entry={entry} conversation={conversation} />)}
        {needle && !visible.length && <p className="muted">No message contains “{find}”.</p>}
        {open.map((run) => (
          <div key={run.id} className="pending">
            <UserMessage text={run.prompt} at={run.startedAt} />
            {run.status === "running" ? (
              <article className="message message-agent" role="status" aria-label="INGINITRON is working">
                <Mark size={26} motion="busy" />
                <div className="message-body message-working"><span>Working on it. The reply arrives in one piece.</span><Elapsed since={run.startedAt} /><Button size="sm" onClick={() => stopWaiting(run.id)}>Stop waiting</Button></div>
              </article>
            ) : (
              <Notice tone={run.status === "failed" ? "danger" : "warning"} title={run.status === "failed" ? "No reply was received" : "Stopped"} action={<>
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

function UserMessage({ text, at }: { text: string; at: string | number }) {
  const [expanded, setExpanded] = useState(false);
  const long = text.length > LONG_MESSAGE;
  return (
    <article className="message message-user" aria-label="Your message">
      <div className="message-body">
        <div className={long && !expanded ? "clamped" : undefined}><Markdown text={text} /></div>
        {long && <button type="button" className="text-link" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? "Show less" : "Show full message"}</button>}
      </div>
      <time title={fullTime(at)}>{relativeTime(at)}</time>
    </article>
  );
}

function AgentMessage({ entry, conversation }: { entry: Entry; conversation: Conversation | null }) {
  const { setPatchDraft } = useWorkspace();
  const [remembering, setRemembering] = useState(false);
  const diffTarget = findDiffTarget(entry.text);
  const { run } = entry;
  const facts = run ? [
    run.specialists.length ? `Guided by ${run.specialists.map((id) => specialist(id).name.toLowerCase()).join(" and ")}` : "",
    ...describeTools(run.tools),
  ].filter(Boolean) : [];
  return (
    <article className="message message-agent" aria-label="INGINITRON's reply">
      <Mark size={26} />
      <div className="message-body">
        <Markdown text={entry.text} />
        {diffTarget && (
          <Notice title="This diff is a suggestion and can't be approved from chat" action={
            <Button size="sm" icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: diffTarget, issue: "" }); navigate("patches"); }}>Open patch review</Button>
          }>Patch review creates its own proposal for <code>{diffTarget}</code>, which you can approve or reject.</Notice>
        )}
        {facts.length > 0 && <ul className="message-facts" aria-label="What the agent did">{facts.map((fact) => <li key={fact}>{fact}</li>)}</ul>}
        <footer>
          <CopyButton text={entry.text} label="Copy reply" />
          {conversation && <Button size="sm" variant="ghost" icon={BookMarked} onClick={() => setRemembering(true)}>Save to memory</Button>}
          <EvidenceMark level="agent" />
          <time title={fullTime(entry.at)}>{relativeTime(entry.at)}</time>
        </footer>
      </div>
      {remembering && conversation && (
        <MemoryForm initial={{ content: entry.text.replace(/\s+/g, " ").trim().slice(0, 1200), conversationId: conversation.id, source: "conversation", projectId: conversation.project_id }} onClose={() => setRemembering(false)} />
      )}
    </article>
  );
}
