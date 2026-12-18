import { createElement, useMemo, useState, type KeyboardEvent } from "react";
import { ChevronRight, Folder, FolderOpen, GitPullRequestDraft, MessageSquare, Radius } from "lucide-react";
import { readProjectFile } from "../../api/analysis";
import { baseName, dirName, extensionOf, formatBytes, plural } from "../../lib/format";
import { href, navigate, useRoute } from "../../lib/router";
import { namesakes, visibleRows } from "../../lib/tree";
import { useResource } from "../../lib/useResource";
import type { ProjectTreeEntry } from "../../projectApi";
import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, SearchInput, Tabs } from "../../ui/controls";
import { CopyButton, SourceView } from "../../ui/code";
import { ErrorState, Notice, Skeleton } from "../../ui/feedback";
import { EmptyProject } from "../analysis/CheckFrame";
import { useCheck } from "../analysis/useCheck";
import { fileIcon } from "./fileIcon";

const ROW_LIMIT = 600;
const ancestors = (path: string | null) => (path ? path.split("/").slice(0, -1).map((_, index, parts) => parts.slice(0, index + 1).join("/")) : []);

export function ExplorerPage() {
  const { tree, project } = useWorkspace();
  const path = useRoute().parts[0] ?? null;
  const items = tree.data?.items;
  const selected = items?.find((item) => item.path === path && item.kind === "file") ?? null;
  return (
    <Page wide title="Repository explorer" description={items?.length ? `${plural(items.filter((item) => item.kind === "file").length, "file")} in ${project?.name}` : undefined}>
      {tree.error && !items ? <ErrorState message={tree.error} onRetry={tree.reload} /> : !items ? <Skeleton rows={8} label="Loading files" /> : !items.length ? <EmptyProject /> : (
        <div className="split split-tree" key={project?.id}>
          <FileTree items={items} path={path} truncated={tree.data?.truncated ?? false} />
          <section className="split-detail" aria-label="File details">
            {selected ? <FileDetail key={selected.path} entry={selected} items={items} /> : <p className="muted split-placeholder">{path ? "That path isn't in this project." : "Choose a file to read it and see what it connects to."}</p>}
          </section>
        </div>
      )}
    </Page>
  );
}

function FileTree({ items, path, truncated }: { items: ProjectTreeEntry[]; path: string | null; truncated: boolean }) {
  const [query, setQuery] = useState("");
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  // Folders leading to the selected file start open; an explicit toggle always wins.
  const open = useMemo(() => {
    const set = new Set(ancestors(path));
    for (const [folder, value] of Object.entries(toggled)) if (value) set.add(folder); else set.delete(folder);
    return set;
  }, [path, toggled]);
  const rows = useMemo(() => visibleRows(items, open, query), [items, open, query]);
  const focusPath = rows.some((row) => row.entry.path === path) ? path : rows[0]?.entry.path;

  const activate = (entry: ProjectTreeEntry) => entry.kind === "directory"
    ? setToggled((current) => ({ ...current, [entry.path]: !open.has(entry.path) }))
    : navigate("files", entry.path);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("[role=treeitem]")];
    const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
    const row = rows[index];
    if (!row) return;
    const folder = row.entry.kind === "directory";
    let next = -1;
    if (event.key === "ArrowDown") next = index + 1;
    else if (event.key === "ArrowUp") next = index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = buttons.length - 1;
    else if (event.key === "ArrowRight" && folder) { if (open.has(row.entry.path)) next = index + 1; else activate(row.entry); }
    else if (event.key === "ArrowLeft") { if (folder && open.has(row.entry.path)) activate(row.entry); else next = rows.findIndex((item) => item.entry.path === dirName(row.entry.path)); }
    else return;
    event.preventDefault();
    buttons[next]?.focus();
  }

  return (
    <section className="split-list" aria-label="Files">
      <SearchInput label="Filter files" value={query} onChange={setQuery} />
      {truncated && <Notice tone="warning">Only the first 5,000 entries of this project are listed.</Notice>}
      <div className="tree" role="tree" aria-label="Project files" onKeyDown={onKeyDown}>
        {rows.slice(0, ROW_LIMIT).map(({ entry, depth }) => {
          const folder = entry.kind === "directory";
          const isOpen = folder && open.has(entry.path);
          return (
            <button type="button" role="treeitem" key={entry.path} aria-level={depth + 1} aria-expanded={folder ? isOpen : undefined} aria-selected={entry.path === path}
              tabIndex={entry.path === focusPath ? 0 : -1} style={{ paddingInlineStart: 8 + depth * 16 }} title={entry.path} onClick={() => activate(entry)}>
              {folder ? <ChevronRight className={isOpen ? "chevron open" : "chevron"} size={13} aria-hidden /> : <span className="chevron" />}
              {createElement(folder ? (isOpen ? FolderOpen : Folder) : fileIcon(entry.name), { size: 15, "aria-hidden": true })}
              <span className="truncate">{query ? entry.path : entry.name}</span>
            </button>
          );
        })}
        {!rows.length && <p className="muted">No file matches “{query}”.</p>}
        {rows.length > ROW_LIMIT && <p className="muted">Showing {ROW_LIMIT} of {rows.length.toLocaleString()} rows. Filter to narrow the list.</p>}
      </div>
    </section>
  );
}

type DetailTab = "source" | "relations";

function FileDetail({ entry, items }: { entry: ProjectTreeEntry; items: ProjectTreeEntry[] }) {
  const { project, draft, setDraft, openConversation, setPatchDraft } = useWorkspace();
  const [tab, setTab] = useState<DetailTab>("source");
  const python = entry.name.endsWith(".py");
  const dependencies = useCheck("dependencies", python);
  const edges = dependencies.data?.edges ?? [];
  const imports = [...new Set(edges.filter((edge) => edge.source_file === entry.path).map((edge) => edge.target_file))];
  const importedBy = [...new Set(edges.filter((edge) => edge.target_file === entry.path).map((edge) => edge.source_file))];
  const similar = namesakes(items, entry.path);

  return (
    <article className="file-detail">
      <header>
        <div><h2 className="mono">{baseName(entry.path)}</h2><p className="muted mono">{dirName(entry.path) || "Project root"}{entry.size !== undefined && <span className="file-size">{formatBytes(entry.size)}</span>}</p></div>
        <CopyButton text={entry.path} label="Copy path" />
      </header>
      <div className="actions">
        <Button variant="primary" icon={MessageSquare} onClick={() => { openConversation(null); setDraft({ text: `Explain what \`${entry.path}\` does and how it is used.`, files: [...new Set([...draft.files, entry.path])] }); navigate("workspace"); }}>Ask about this file</Button>
        {python && <Button icon={Radius} onClick={() => navigate("impact", entry.path)}>Change impact</Button>}
        <Button icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: entry.path, issue: "" }); navigate("patches"); }}>Propose a patch</Button>
      </div>
      <Tabs label="File views" value={tab} onChange={setTab} items={[{ id: "source", label: "Source" }, { id: "relations", label: "Relationships", count: python ? imports.length + importedBy.length : undefined }]} />
      {tab === "source" ? <Source projectId={project!.id} path={entry.path} /> : (
        <div className="relations">
          {!python ? <p className="muted">Import links are only resolved for Python files.</p> : dependencies.error ? <ErrorState message={dependencies.error} onRetry={dependencies.refresh} /> : !dependencies.data ? <Skeleton rows={3} /> : (
            <>
              <RelatedList title="Imports" paths={imports} empty="No local imports." />
              <RelatedList title="Imported by" paths={importedBy} empty="No other file imports this one." />
            </>
          )}
          {similar.length > 0 && <RelatedList title="Same name elsewhere" paths={similar} empty="" />}
        </div>
      )}
    </article>
  );
}

function Source({ projectId, path }: { projectId: string; path: string }) {
  const file = useResource(`file:${projectId}:${path}`, () => readProjectFile(projectId, path));
  if (file.error) return <Notice title="No preview">{file.error}</Notice>;
  if (!file.data) return <Skeleton rows={8} label="Loading source" />;
  if (!file.data.content) return <p className="muted">This file is empty.</p>;
  return <SourceView code={file.data.content} language={extensionOf(path)} />;
}

function RelatedList({ title, paths, empty }: { title: string; paths: string[]; empty: string }) {
  return <div className="related"><h3>{title}</h3>{paths.length ? <ul>{paths.map((path) => <li key={path}><a className="mono" href={href("files", path)}>{path}</a></li>)}</ul> : <p className="muted">{empty}</p>}</div>;
}
