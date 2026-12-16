import { useState, type FormEvent } from "react";
import { Archive, ArrowRightLeft, BookMarked, Check, Pencil, Plus, Search } from "lucide-react";
import {
  archiveMemory, getMemory, listMemories, MEMORY_PAGE_SIZE, MEMORY_TYPES, promoteMemory, searchMemories, supersedeMemory,
  type Memory, type MemoryStatus, type MemoryType,
} from "../../api/memories";
import { fullTime, plural, relativeTime } from "../../lib/format";
import { href, navigate, useRoute } from "../../lib/router";
import { useResource } from "../../lib/useResource";
import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, SearchInput, Segmented, Select, Tabs } from "../../ui/controls";
import { Badge, ConfirmDialog, Dialog, EmptyState, ErrorState, EvidenceMark, Notice, Skeleton, Status } from "../../ui/feedback";
import { MemoryForm } from "./MemoryForm";
import { STATUS_LABELS, STATUS_TONES, TYPE_LABELS } from "./labels";

type StatusFilter = MemoryStatus | "all";
const FILTERS: { id: StatusFilter; label: string }[] = [
  { id: "active", label: "Active" }, { id: "candidate", label: "Candidates" }, { id: "superseded", label: "Superseded" },
  { id: "archived", label: "Archived" }, { id: "all", label: "All" },
];

export function MemoryPage() {
  const { project } = useWorkspace();
  const selectedId = useRoute().parts[0] ?? null;
  const [scope, setScope] = useState<"project" | "user">("project");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [type, setType] = useState<MemoryType | "">("");
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const [pages, setPages] = useState(1);
  const [creating, setCreating] = useState(false);
  const [version, setVersion] = useState(0);

  const projectId = scope === "project" ? project?.id ?? null : null;
  const list = useResource(`memories:${projectId}:${status}:${type}:${pages}`, async () => {
    const filters = { projectId, status: status === "all" ? undefined : status, type: type || undefined };
    const batches = await Promise.all(Array.from({ length: pages }, (_, page) => listMemories({ ...filters, offset: page * MEMORY_PAGE_SIZE })));
    return batches.flat();
  }, version);
  const search = useResource(query && `memory-search:${projectId}:${query}`, () => searchMemories(query, projectId, true), version);
  const changed = () => setVersion((value) => value + 1);

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    setQuery(typed.trim());
  }

  return (
    <Page wide title="Engineering memory" description="Facts worth keeping about your code, each with its evidence. For your reference: the agent doesn't read them during chat yet."
      actions={<Button variant="primary" icon={Plus} onClick={() => setCreating(true)}>Add memory</Button>}>
      <div className="toolbar">
        {project && <Segmented label="Scope" value={scope} onChange={(next) => { setScope(next); setPages(1); }} items={[{ id: "project", label: project.name }, { id: "user", label: "All my projects" }]} />}
        <form className="toolbar-search" onSubmit={submitSearch}>
          <SearchInput label="Search by meaning or keyword" value={typed} onChange={(value) => { setTyped(value); if (!value) setQuery(""); }} />
          <Button type="submit" icon={Search} disabled={!typed.trim()}>Search</Button>
        </form>
      </div>
      <div className="split">
        <section className="split-list" aria-label={query ? "Search results" : "Memories"}>
          {query ? (
            <>
              <p className="muted">Ranked matches for “{query}”, active and candidate{scope === "project" ? ", including facts for all your projects" : ""}.</p>
              {search.error && <ErrorState message={search.error} onRetry={search.reload} />}
              {search.loading && !search.data ? <Skeleton rows={5} /> : search.data?.length ? (
                <ul className="rows">{search.data.map((match) => (
                  <MemoryRow key={match.id} memory={match} active={match.id === selectedId} detail={`${Math.round(match.score * 100)}% match`} />
                ))}</ul>
              ) : !search.error && <EmptyState icon={Search} title="No matches">Try other words, or clear the search to browse everything.</EmptyState>}
            </>
          ) : (
            <>
              <Tabs label="Status" value={status} onChange={(next) => { setStatus(next); setPages(1); }} items={FILTERS} />
              <Select aria-label="Type" value={type} onChange={(event) => { setType(event.target.value as MemoryType | ""); setPages(1); }}>
                <option value="">All types</option>{MEMORY_TYPES.map((item) => <option key={item} value={item}>{TYPE_LABELS[item]}</option>)}
              </Select>
              {list.error && <ErrorState message={list.error} onRetry={list.reload} />}
              {list.loading && !list.data ? <Skeleton rows={6} /> : list.data?.length ? (
                <>
                  <ul className="rows">{list.data.map((memory) => <MemoryRow key={memory.id} memory={memory} active={memory.id === selectedId} detail={relativeTime(memory.updated_at)} />)}</ul>
                  {list.data.length === pages * MEMORY_PAGE_SIZE && <Button busy={list.loading} onClick={() => setPages(pages + 1)}>Load more</Button>}
                </>
              ) : !list.error && (
                <EmptyState icon={BookMarked} title={status === "all" && !type ? "No memories here yet" : "Nothing with these filters"}>
                  {status === "all" && !type ? "Save a fact from an agent reply, or add one yourself." : "Choose another status or type."}
                </EmptyState>
              )}
            </>
          )}
        </section>
        <section className="split-detail" aria-label="Memory details">
          {selectedId ? <MemoryDetail key={selectedId} id={selectedId} version={version} onChanged={changed} /> : <p className="muted split-placeholder">Choose a memory to see its evidence and status.</p>}
        </section>
      </div>
      {creating && <MemoryForm initial={{ projectId }} onClose={() => setCreating(false)} onSaved={(memory) => { changed(); setScope(memory.project_id ? "project" : "user"); setStatus("all"); navigate("memory", memory.id); }} />}
    </Page>
  );
}

function MemoryRow({ memory, active, detail }: { memory: Pick<Memory, "id" | "content" | "status" | "memory_type">; active: boolean; detail: string }) {
  return (
    <li><a href={href("memory", memory.id)} aria-current={active || undefined}>
      <span className="clamp-2">{memory.content}</span>
      <span className="row-meta"><Status tone={STATUS_TONES[memory.status]}>{STATUS_LABELS[memory.status]}</Status><span>{TYPE_LABELS[memory.memory_type]}</span><span>{detail}</span></span>
    </a></li>
  );
}

function MemoryDetail({ id, version, onChanged }: { id: string; version: number; onChanged: () => void }) {
  const { projects, notify } = useWorkspace();
  const record = useResource(`memory:${id}`, () => getMemory(id), version);
  const [dialog, setDialog] = useState<"edit" | "archive" | "promote" | "supersede" | null>(null);
  const memory = record.data;
  if (record.error && !memory) return <ErrorState message={record.error} onRetry={record.reload} />;
  if (!memory) return <Skeleton rows={6} />;

  const evidence = memory.evidence ?? {};
  const validation = evidence.validation;
  const blocked = validation?.review_required === true;
  const extra = Object.entries(evidence).filter(([key]) => !["source", "support", "source_ref", "validation"].includes(key));
  const close = () => setDialog(null);

  return (
    <article className="memory">
      <header><Status tone={STATUS_TONES[memory.status]}>{STATUS_LABELS[memory.status]}</Status><Badge>{TYPE_LABELS[memory.memory_type]}</Badge><EvidenceMark level="record" /></header>
      <p className="memory-content">{memory.content}</p>
      {blocked && (
        <Notice tone="warning" title="May contradict an active memory">
          The server found similar wording with the opposite meaning, so this candidate can't be activated. Compare it with {validation?.conflicts_with?.map((other, index) => <span key={other}>{index > 0 && ", "}<a href={href("memory", other)}>the other memory</a></span>)}, then edit or archive one of them.
        </Notice>
      )}
      <div className="memory-actions">
        {memory.status === "candidate" && <Button variant="primary" icon={Check} disabled={blocked} onClick={() => setDialog("promote")}>Activate</Button>}
        {memory.status === "candidate" && <Button icon={Pencil} onClick={() => setDialog("edit")}>Edit</Button>}
        {memory.status === "active" && <Button icon={ArrowRightLeft} onClick={() => setDialog("supersede")}>Replace with a candidate</Button>}
        {(memory.status === "candidate" || memory.status === "active") && <Button icon={Archive} onClick={() => setDialog("archive")}>Archive</Button>}
      </div>
      <dl className="facts">
        <div><dt>Applies to</dt><dd>{memory.project_id ? projects.find((item) => item.id === memory.project_id)?.name ?? "Another project" : "All my projects"}</dd></div>
        <div><dt>Confidence</dt><dd>{Math.round(memory.confidence * 100)}%, as stated when saved</dd></div>
        <div><dt>Evidence</dt><dd>{evidence.source ? evidence.source.replace("_", " ") : "Not recorded"}{evidence.support && <>: {evidence.support}</>}{evidence.source_ref && <> ({evidence.source_ref})</>}</dd></div>
        {extra.length > 0 && <div><dt>More evidence</dt><dd><code>{JSON.stringify(Object.fromEntries(extra))}</code></dd></div>}
        <div><dt>Contradiction check</dt><dd>{blocked ? "Needs review" : "No conflict recorded"}</dd></div>
        {memory.superseded_by && <div><dt>Replaced by</dt><dd><a href={href("memory", memory.superseded_by)}>Newer memory</a></dd></div>}
        <div><dt>Created</dt><dd>{fullTime(memory.created_at)}</dd></div>
        <div><dt>Updated</dt><dd>{fullTime(memory.updated_at)}</dd></div>
      </dl>
      {dialog === "edit" && <MemoryForm memory={memory} onClose={close} onSaved={onChanged} />}
      {dialog === "promote" && <ConfirmDialog title="Activate this memory?" confirmLabel="Activate" onClose={close} onConfirm={async () => { await promoteMemory(id); notify("success", "Memory activated."); onChanged(); }}>This marks it as checked by you. An active memory can't be edited, only replaced or archived.</ConfirmDialog>}
      {dialog === "archive" && <ConfirmDialog title="Archive this memory?" confirmLabel="Archive" danger onClose={close} onConfirm={async () => { await archiveMemory(id); notify("success", "Memory archived."); onChanged(); }}>It stops appearing in search. There is no way to restore it from here.</ConfirmDialog>}
      {dialog === "supersede" && <SupersedeDialog memory={memory} onClose={close} onDone={onChanged} />}
    </article>
  );
}

function SupersedeDialog({ memory, onClose, onDone }: { memory: Memory; onClose: () => void; onDone: () => void }) {
  const { notify } = useWorkspace();
  const candidates = useResource(`candidates:${memory.project_id}`, () => listMemories({ projectId: memory.project_id, status: "candidate", limit: 100 }));
  const [choice, setChoice] = useState<Memory | null>(null);
  const usable = candidates.data?.filter((item) => !item.evidence?.validation?.review_required) ?? [];
  if (choice) {
    return <ConfirmDialog title="Replace this memory?" confirmLabel="Replace" onClose={onClose} onConfirm={async () => { await supersedeMemory(memory.id, choice.id); notify("success", "Memory replaced."); onDone(); }}>
      “{choice.content}” becomes active. The current memory is kept as superseded.
    </ConfirmDialog>;
  }
  return (
    <Dialog title="Choose the replacement" onClose={onClose} description="Only candidates with the same scope can replace an active memory.">
      {candidates.error && <ErrorState message={candidates.error} onRetry={candidates.reload} />}
      {candidates.loading ? <Skeleton rows={3} /> : usable.length ? (
        <ul className="choices">{usable.map((item) => <li key={item.id}><button type="button" onClick={() => setChoice(item)}><span>{item.content}</span><small>{TYPE_LABELS[item.memory_type]}</small></button></li>)}</ul>
      ) : !candidates.error && <EmptyState icon={BookMarked} title="No candidates available">Add the updated fact as a candidate first ({plural(candidates.data?.length ?? 0, "candidate")} in this scope can't be used).</EmptyState>}
    </Dialog>
  );
}
