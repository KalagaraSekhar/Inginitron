import { useState } from "react";
import { PanelLeft, PanelRightClose, PanelRightOpen, Plus, Search } from "lucide-react";
import { displayTitle, isAnalysis } from "../../lib/analyses";
import { relativeTime } from "../../lib/format";
import { useWorkspace } from "../../state/workspace";
import { Button, IconButton, SearchInput } from "../../ui/controls";
import { ErrorState, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";
import { Composer } from "./Composer";
import { ContextPanel } from "./ContextPanel";
import { Thread } from "./Thread";

export function WorkspacePage() {
  const { conversations, conversationId, openConversation, project, preferences, setPreference } = useWorkspace();
  const [find, setFind] = useState("");
  const [finding, setFinding] = useState(false);
  // On narrow windows the side panels open over the chat, so they start closed there.
  const [overlay, setOverlay] = useState<"list" | "context" | null>(null);
  const active = conversations.data?.find((item) => item.id === conversationId);
  const docked = preferences.contextPanel;

  return (
    <div className={`workspace${docked ? " workspace-context" : ""}${overlay ? ` show-${overlay}` : ""}`}>
      <ConversationList onChoose={() => setOverlay(null)} />
      <section className="workspace-main" aria-label="Conversation">
        <header className="thread-head">
          <IconButton className="toggle-list" icon={PanelLeft} label="Conversations" pressed={overlay === "list"} onClick={() => setOverlay(overlay === "list" ? null : "list")} />
          <h1 className="truncate">{active ? displayTitle(active.title) : "New chat"}</h1>
          {finding && <SearchInput label="Find in this conversation" value={find} onChange={setFind} />}
          <IconButton icon={Search} label={finding ? "Close find" : "Find in conversation"} pressed={finding} onClick={() => { setFinding(!finding); setFind(""); }} />
          <IconButton icon={Plus} label="New chat" onClick={() => openConversation(null)} />
          <IconButton className="toggle-context-docked" icon={docked ? PanelRightClose : PanelRightOpen} label={docked ? "Hide context" : "Show context"} tip="left" aria-expanded={docked} onClick={() => setPreference("contextPanel", !docked)} />
          <IconButton className="toggle-context-overlay" icon={PanelRightOpen} label="Context" tip="left" pressed={overlay === "context"} onClick={() => setOverlay(overlay === "context" ? null : "context")} />
        </header>
        <Thread key={`${project?.id}:${conversationId}`} conversation={active ?? null} conversationId={conversationId} find={find} />
        <Composer key={project?.id} />
      </section>
      <ContextPanel />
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
      <SearchInput label="Search conversations" value={query} onChange={setQuery} />
      {conversations.error && <ErrorState message={conversations.error} onRetry={conversations.reload} />}
      {conversations.loading && !conversations.data ? <Skeleton rows={5} /> : (
        <ul>
          {visible.map((item) => {
            const running = runs.some((run) => run.conversationId === item.id && run.status === "running");
            return (
              <li key={item.id}>
                <button type="button" aria-current={item.id === conversationId || undefined} onClick={() => choose(item.id)}>
                  <span className="truncate">{item.title}</span>
                  <small>{running ? <><Mark size={13} motion="busy" /> Running</> : relativeTime(item.updated_at)}</small>
                </button>
              </li>
            );
          })}
          {!visible.length && !conversations.error && <li className="muted list-empty">{query ? `Nothing matches “${query}”.` : "No conversations in this project yet."}</li>}
        </ul>
      )}
    </aside>
  );
}
