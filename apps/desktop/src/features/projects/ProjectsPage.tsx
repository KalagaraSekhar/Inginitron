import { useRef, useState, type FormEvent } from "react";
import { Archive, FolderKanban, FolderUp, Pencil, Plus } from "lucide-react";
import { errorMessage } from "../../api/errors";
import { formatBytes, fullTime, plural, relativeTime } from "../../lib/format";
import { href, navigate, useRoute } from "../../lib/router";
import { languageShares } from "../../lib/tree";
import type { ProjectRecord } from "../../projectApi";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, Field, Input, SearchInput, Textarea } from "../../ui/controls";
import { Badge, ConfirmDialog, Dialog, EmptyState, ErrorState, Notice, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Mark";
import { ActivityFeed } from "../activity/ActivityFeed";
import { useActivity } from "../activity/useActivity";
import { RenameDialog } from "../conversations/ConversationsPage";
import { InstructionsDialog } from "../workspace/Composer";

export function ProjectsPage() {
  const { projects, project: active, selectProject, projectsLoading, projectsError } = useWorkspace();
  const id = useRoute().parts[0];
  const project = projects.find((item) => item.id === id);
  if (!id) return <ProjectList />;
  if (projectsLoading) return <Page title="Project"><Skeleton rows={6} /></Page>;
  if (!project) return <Page title="Project not found"><EmptyState icon={FolderKanban} title="This project isn't available" action={<Button onClick={() => navigate("projects")}>All projects</Button>}>{projectsError || "It may have been archived, or it belongs to another account."}</EmptyState></Page>;
  if (project.id !== active?.id) {
    return <Page title={project.name}><EmptyState icon={FolderKanban} title="Switch to this project to open it" action={<Button variant="primary" onClick={() => selectProject(project.id)}>Switch to {project.name}</Button>}>You are working in {active?.name}. Files, chats and memory always belong to one project.</EmptyState></Page>;
  }
  return <ProjectDetail project={project} />;
}

function ImportButton({ target, variant = "secondary" }: { target?: ProjectRecord; variant?: "primary" | "secondary" }) {
  const { importFolder, importing } = useWorkspace();
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button variant={variant} icon={FolderUp} busy={importing !== null} onClick={() => input.current?.click()}>{importing ? "Importing" : "Import folder"}</Button>
      <input ref={input} type="file" multiple hidden {...{ webkitdirectory: "" }} onChange={(event) => {
        const files = event.target.files;
        if (files?.length) void importFolder(files, target).finally(() => { if (input.current) input.current.value = ""; });
      }} />
    </>
  );
}

function ImportProgressBar() {
  const { importing } = useWorkspace();
  if (!importing) return null;
  const { progress, projectName } = importing;
  const stage = !progress ? "Creating the project" : { reading: "Reading files", compressing: "Compressing", uploading: progress.percent === 100 ? "Unpacking on the server" : "Uploading" }[progress.stage];
  return (
    <div className="analysis-running" role="status"><Mark size={22} active /><div><strong>Importing {projectName}</strong><p>{stage}{progress?.percent ? `, ${progress.percent}%` : ""}</p>
      <progress max={100} value={progress?.percent ?? undefined} aria-label={stage} /></div></div>
  );
}

function ProjectList() {
  const { projects, project: active, selectProject, projectsLoading, projectsError, reloadProjects } = useWorkspace();
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");
  const visible = projects.filter((item) => `${item.name} ${item.description ?? ""}`.toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <Page title="Projects" description="Each project keeps its own files, conversations and memory. Only you can see yours."
      actions={<><Button icon={Plus} onClick={() => setCreating(true)}>New empty project</Button><ImportButton variant="primary" /></>}>
      <ImportProgressBar />
      {projectsError && <ErrorState message={projectsError} onRetry={reloadProjects} />}
      {projectsLoading ? <Skeleton rows={5} /> : projects.length ? (
        <>
          {projects.length > 6 && <SearchInput label="Find a project" value={query} onChange={setQuery} />}
          <ul className="project-list">{visible.map((item) => (
            <li key={item.id}><a href={href("projects", item.id)} onClick={() => selectProject(item.id)}>
              <FolderKanban size={18} aria-hidden />
              <span className="project-text"><strong>{item.name}</strong>{item.description && <span className="truncate muted">{item.description}</span>}</span>
              {item.id === active?.id && <Badge tone="engineer">Current</Badge>}
              <time title={fullTime(item.updated_at ?? "")}>Updated {relativeTime(item.updated_at ?? "")}</time>
            </a></li>
          ))}</ul>
          {!visible.length && <p className="muted">No project matches “{query}”.</p>}
        </>
      ) : !projectsError && (
        <EmptyState icon={FolderUp} title="Import a folder to get started">
          Dependencies, build output and files that usually hold secrets, such as .env and private keys, are left out. Up to 5,000 files and 50 MB compressed.
        </EmptyState>
      )}
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </Page>
  );
}

function CreateDialog({ onClose }: { onClose: () => void }) {
  const { createEmptyProject } = useWorkspace();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await createEmptyProject(name, description);
      onClose();
      navigate("projects");
    } catch (caught) {
      setError(errorMessage(caught, "The project could not be created."));
      setBusy(false);
    }
  }
  return (
    <Dialog title="New empty project" onClose={onClose} locked={busy} description="You can import a folder into it later, once.">
      <form className="form" onSubmit={(event) => void submit(event)}>
        <Field label="Name" error={error}>{(ids) => <Input {...ids} autoFocus required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />}</Field>
        <Field label="Description (optional)">{(ids) => <Textarea {...ids} rows={3} maxLength={2000} value={description} onChange={(event) => setDescription(event.target.value)} />}</Field>
        <footer className="form-foot"><Button onClick={onClose} disabled={busy}>Cancel</Button><Button type="submit" variant="primary" busy={busy} disabled={!name.trim()}>Create project</Button></footer>
      </form>
    </Dialog>
  );
}

function ProjectDetail({ project }: { project: ProjectRecord }) {
  const { tree, conversations, instructions, renameProject, archiveProject, openConversation } = useWorkspace();
  const { events, loading, error, reload } = useActivity();
  const [dialog, setDialog] = useState<"rename" | "archive" | "instructions" | null>(null);
  const files = tree.data?.items.filter((item) => item.kind === "file") ?? [];
  const languages = languageShares(files);
  const empty = tree.data !== undefined && !files.length;
  const close = () => setDialog(null);

  return (
    <Page title={project.name} description={project.description || undefined}
      actions={<><Button icon={Pencil} onClick={() => setDialog("rename")}>Rename</Button><Button variant="primary" onClick={() => { openConversation(null); navigate("workspace"); }}>Start a chat</Button></>}>
      <ImportProgressBar />
      {tree.error && <ErrorState message={tree.error} onRetry={tree.reload} />}
      {empty && <EmptyState icon={FolderUp} title="No files yet" action={<ImportButton target={project} variant="primary" />}>Import a folder so the agent has something to read. A project accepts one import.</EmptyState>}
      {files.length > 0 && (
        <Section title="Repository" aside={<a href={href("repository")}>Browse files</a>}>
          <p>{plural(files.length, "file")}{tree.data?.truncated ? " or more" : ""}, {formatBytes(files.reduce((sum, item) => sum + (item.size ?? 0), 0))}.</p>
          {languages.length > 0 && (
            <div className="languages">
              <div className="language-bar" aria-hidden="true">{languages.slice(0, 5).map((item, index) => <span key={item.name} data-series={index} style={{ flexGrow: Math.max(item.share, 0.01) }} />)}</div>
              <ul>{languages.slice(0, 5).map((item, index) => <li key={item.name}><i data-series={index} aria-hidden /><strong>{item.name}</strong><span className="muted">{Math.max(1, Math.round(item.share * 100))}%, {plural(item.files, "file")}</span></li>)}</ul>
            </div>
          )}
        </Section>
      )}
      <div className="columns">
        <Section title="Activity" aside={<a href={href("activity")}>All activity</a>}>
          {error && <ErrorState message={error} onRetry={reload} />}
          {loading ? <Skeleton rows={4} /> : <ActivityFeed events={events.slice(0, 6)} />}
        </Section>
        <Section title="Configuration">
          <dl className="facts">
            <div><dt>Created</dt><dd>{fullTime(project.created_at ?? "")}</dd></div>
            <div><dt>Conversations</dt><dd><a href={href("conversations")}>{conversations.data?.length ?? "Loading"}</a></dd></div>
            <div><dt>Access</dt><dd>Only your account</dd></div>
            <div><dt>Instructions</dt><dd>{instructions.trim() ? <span className="clamp-2">{instructions}</span> : "None"} <button type="button" className="text-link" onClick={() => setDialog("instructions")}>{instructions.trim() ? "Edit" : "Add"}</button></dd></div>
          </dl>
          <Button variant="danger" icon={Archive} onClick={() => setDialog("archive")}>Archive project</Button>
        </Section>
      </div>
      {files.length > 0 && <Notice>Files can't be re-imported or synced: the API accepts one import per project. To analyze newer code, import it as a new project.</Notice>}
      {dialog === "rename" && <RenameDialog title="Rename project" value={project.name} onClose={close} onSave={(name) => renameProject(project.id, name)} />}
      {dialog === "instructions" && <InstructionsDialog onClose={close} />}
      {dialog === "archive" && <ConfirmDialog title={`Archive ${project.name}?`} confirmLabel="Archive project" danger onClose={close} onConfirm={async () => { await archiveProject(project.id); navigate("projects"); }}>
        The project, its chats and its memory disappear from INGINITRON. There is no way to restore it from here, and its name can't be used again.
      </ConfirmDialog>}
    </Page>
  );
}
