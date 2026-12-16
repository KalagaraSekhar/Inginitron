import { useState } from "react";
import { PanelRight, PanelLeft, Plus, Search } from "lucide-react";
import { displayTitle, isAnalysis } from "../../lib/analyses";
import { relativeTime } from "../../lib/format";
import { useWorkspace } from "../../state/workspace";
import { Button, IconButton, SearchInput } from "../../ui/controls";
import { ErrorState, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Mark";
import { Composer } from "./Composer";
import { RunPanel } from "./RunPanel";
import { Thread } from "./Thread";

export function WorkspacePage() {
  const { conversations, conversationId, openConversation, project } = useWorkspace();
  const [find, setFind] = useState("");
  const [finding, setFinding] = useState(false);
  const [panel, setPanel] = useState<"list" | "run" | null>(null);
  const active = conversations.data?.find((item) => item.id === conversationId);

  return (
    <div className={`workspace${panel ? ` show-${panel}` : ""}`}>
      <ConversationList onChoose={() => setPanel(null)} />
      <section className="workspace-main" aria-label="Conversation">
        <header className="thread-head">
          <IconButton className="toggle-list" icon={PanelLeft} label="Conversations" pressed={panel === "list"} onClick={() => setPanel(panel === "list" ? null : "list")} />
          <h1 className="truncate">{active ? displayTitle(active.title) : "New chat"}</h1>
          {finding && <SearchInput label="Find in this conversation" value={find} onChange={setFind} />}
          <IconButton icon={Search} label={finding ? "Close find" : "Find in conversation"} pressed={finding} onClick={() => { setFinding(!finding); setFind(""); }} />
          <IconButton icon={Plus} label="New chat" onClick={() => openConversation(null)} />
          <IconButton className="toggle-run" icon={PanelRight} label="Run details" tip="left" pressed={panel === "run"} onClick={() => setPanel(panel === "run" ? null : "run")} />
        </header>
        <Thread key={`${project?.id}:${conversationId}`} conversation={active ?? null} conversationId={conversationId} find={find} />
        <Composer key={project?.id} />
      </section>
      <RunPanel />
    </div>
  );
}

function ConversationList({ onChoose }: { onChoose: () => void }) {
  const { conversations, conversationId, openConversation, runs } = useWorkspace();
  const [query, setQuery] = useState("");
  const chats = (conversations.data ?? []).filter((item) => !isAnalysis(item.title));
  const visible = chats.filter((item) => `${item.title} ${item.preview}`.toLowerCase().includes(query.trim().toLowerCase()));
  const choose = (id: string | null) => { openConversation(id); onChoose(); };
  return (
    <aside className="workspace-list" aria-label="Conversations">
      <Button icon={Plus} onClick={() => choose(null)}>New chat</Button>
      {chats.length > 5 && <SearchInput label="Search conversations" value={query} onChange={setQuery} />}
      {conversations.error && <ErrorState message={conversations.error} onRetry={conversations.reload} />}
      {conversations.loading && !conversations.data ? <Skeleton rows={5} /> : (
        <ul>
          {visible.map((item) => {
            const running = runs.some((run) => run.conversationId === item.id && run.status === "running");
            return (
              <li key={item.id}>
                <button type="button" aria-current={item.id === conversationId || undefined} onClick={() => choose(item.id)}>
                  <span className="truncate">{item.title}</span>
                  <small>{running ? <><Mark size={11} active /> Running</> : relativeTime(item.updated_at)}</small>
                </button>
              </li>
            );
          })}
          {!visible.length && !conversations.error && <li className="muted list-empty">{query ? `Nothing matches “${query}”.` : "Conversations in this project appear here."}</li>}
        </ul>
      )}
    </aside>
  );
}
