import { useState, type FormEvent } from "react";
import { MessageSquare, Pencil, Plus, SquareTerminal, Trash2 } from "lucide-react";
import { getConversation, listConversations, type Conversation } from "../../api/conversations";
import { errorMessage } from "../../api/errors";
import { displayTitle, isAnalysis } from "../../lib/analyses";
import { accountName } from "../../lib/identity";
import { fullTime, plainPreview, plural, relativeTime } from "../../lib/format";
import { Markdown } from "../../lib/Markdown";
import { href, navigate, useRoute } from "../../lib/router";
import { useResource } from "../../lib/useResource";
import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, Field, IconButton, Input, SearchInput, Tabs } from "../../ui/controls";
import { ConfirmDialog, Dialog, EmptyState, ErrorState, Notice, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";

type Filter = "chats" | "analyses" | "unassigned";

export function ConversationsPage() {
  const { conversations, openConversation, project, user, renameConversation, deleteConversation, notify } = useWorkspace();
  const openId = useRoute().parts[0] ?? null;
  const [filter, setFilter] = useState<Filter | null>(null);
  const [query, setQuery] = useState("");
  const [renaming, setRenaming] = useState<Conversation | null>(null);
  const [deleting, setDeleting] = useState<Conversation | null>(null);
  const unassigned = useResource(`unassigned:${user.id}`, () => listConversations(null));

  const all = conversations.data ?? [];
  const groups: Record<Filter, Conversation[]> = {
    chats: all.filter((item) => !isAnalysis(item.title)), analyses: all.filter((item) => isAnalysis(item.title)), unassigned: unassigned.data ?? [],
  };
  const opened = [...all, ...groups.unassigned].find((item) => item.id === openId) ?? null;
  const current = filter ?? (opened ? (opened.project_id === null ? "unassigned" : isAnalysis(opened.title) ? "analyses" : "chats") : "chats");
  const source = current === "unassigned" ? unassigned : conversations;
  const visible = groups[current].filter((item) => `${item.title} ${item.preview}`.toLowerCase().includes(query.trim().toLowerCase()));
  const refresh = () => { conversations.reload(); unassigned.reload(); };

  return (
    <Page wide title="Conversations" description={`Chats and AI reports in ${project?.name}. Only you can see them.`}
      actions={<Button variant="primary" icon={Plus} onClick={() => { openConversation(null); navigate("workspace"); }}>New chat</Button>}
      tabs={<Tabs label="Kind" value={current} onChange={(next) => { setFilter(next); navigate("conversations"); }} items={[
        { id: "chats", label: "Chats", count: groups.chats.length }, { id: "analyses", label: "AI reports", count: groups.analyses.length },
        ...(groups.unassigned.length ? [{ id: "unassigned" as const, label: "Without a project", count: groups.unassigned.length }] : []),
      ]} />}>
      {current === "unassigned" && <Notice>These were started before chats belonged to projects. You can read, rename or delete them, but the API only continues chats that have a project.</Notice>}
      <div className="split">
        <section className="split-list" aria-label="Conversation list">
          <SearchInput label="Search titles and latest messages" value={query} onChange={setQuery} />
          {source.error && <ErrorState message={source.error} onRetry={source.reload} />}
          {source.loading && !source.data ? <Skeleton rows={6} /> : visible.length ? (
            <ul className="rows">{visible.map((item) => (
              <li key={item.id}><a href={href("conversations", item.id)} aria-current={item.id === openId || undefined}>
                <span className="truncate row-title">{displayTitle(item.title)}</span><span className="truncate muted">{plainPreview(item.preview) || "No messages"}</span>
                <span className="row-meta"><span title={fullTime(item.updated_at)}>{relativeTime(item.updated_at)}</span><span>{plural(item.message_count, "message")}</span></span>
              </a></li>
            ))}</ul>
          ) : !source.error && <EmptyState icon={MessageSquare} title={query ? "No matches" : "Nothing here yet"}>{query ? "Search covers titles and the latest message." : current === "analyses" ? "Architecture summaries and AI reviews are saved here." : "Start a chat to see it listed here."}</EmptyState>}
        </section>
        <section className="split-detail" aria-label="Conversation">
          {opened ? (
            <Reader key={opened.id} conversation={opened} actions={<>
              {current === "chats" && <Button variant="primary" size="sm" icon={SquareTerminal} onClick={() => { openConversation(opened.id); navigate("workspace"); }}>Continue</Button>}
              <IconButton icon={Pencil} label={isAnalysis(opened.title) ? "AI reports keep their name" : "Rename"} disabled={isAnalysis(opened.title)} onClick={() => setRenaming(opened)} />
              <IconButton icon={Trash2} label="Delete" tip="left" onClick={() => setDeleting(opened)} />
            </>} />
          ) : <p className="muted split-placeholder">Choose a conversation to read it.</p>}
        </section>
      </div>
      {renaming && <RenameDialog title="Rename conversation" value={renaming.title} onClose={() => setRenaming(null)} onSave={async (title) => { await renameConversation(renaming.id, title); refresh(); notify("success", "Conversation renamed."); }} />}
      {deleting && <ConfirmDialog title="Delete this conversation?" confirmLabel="Delete conversation" danger onClose={() => setDeleting(null)} onConfirm={async () => { await deleteConversation(deleting.id); navigate("conversations"); refresh(); notify("success", "Conversation deleted."); }}>
        “{displayTitle(deleting.title)}” and its messages are permanently deleted.
      </ConfirmDialog>}
    </Page>
  );
}

function Reader({ conversation, actions }: { conversation: Conversation; actions: React.ReactNode }) {
  const { user } = useWorkspace();
  const detail = useResource(`reader:${conversation.id}`, () => getConversation(conversation.id, conversation.project_id));
  return (
    <article className="reader">
      <header><h2>{displayTitle(conversation.title)}</h2><div className="reader-actions">{actions}</div></header>
      {detail.error && <ErrorState message={detail.error} onRetry={detail.reload} />}
      {detail.loading && !detail.data ? <Skeleton rows={6} /> : detail.data?.messages.map((message, index) => (
        <div key={index} className={`message message-${message.role === "user" ? "user" : "agent"}`}>
          {message.role === "assistant" && <Mark size={24} />}
          <div className="message-body"><span className="sr-only">{message.role === "user" ? `${accountName(user)}:` : "INGINITRON:"}</span><Markdown text={message.content} /></div>
          <time title={fullTime(message.created_at)}>{relativeTime(message.created_at)}</time>
        </div>
      ))}
      {detail.data && !detail.data.messages.length && <p className="muted">This conversation has no messages.</p>}
    </article>
  );
}

export function RenameDialog({ title, value, onSave, onClose }: { title: string; value: string; onSave: (value: string) => Promise<void>; onClose: () => void }) {
  const [name, setName] = useState(value);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await onSave(name.trim());
      onClose();
    } catch (caught) {
      setError(errorMessage(caught, "The name could not be saved."));
      setBusy(false);
    }
  }
  return (
    <Dialog title={title} onClose={onClose} locked={busy}>
      <form className="form" onSubmit={(event) => void submit(event)}>
        <Field label="Name" error={error}>{(ids) => <Input {...ids} autoFocus required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />}</Field>
        <footer className="form-foot"><Button onClick={onClose} disabled={busy}>Cancel</Button><Button type="submit" variant="primary" busy={busy} disabled={!name.trim() || name.trim() === value}>Save name</Button></footer>
      </form>
    </Dialog>
  );
}
