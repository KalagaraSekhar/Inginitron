import { useMemo, useState, type KeyboardEvent } from "react";
import { ChevronRight, File, FileCode2, Folder, FolderOpen, FolderUp, GitPullRequestDraft, MessageSquare, Waypoints } from "lucide-react";
import { baseName, dirName, formatBytes, plural } from "../../lib/format";
import { parseDependencies } from "../../lib/reports";
import { href, navigate } from "../../lib/router";
import { namesakes, visibleRows } from "../../lib/tree";
import type { ProjectTreeEntry } from "../../projectApi";
import { useWorkspace } from "../../state/workspace";
import { Button, SearchInput } from "../../ui/controls";
import { CopyButton } from "../../ui/code";
import { EmptyState, ErrorState, EvidenceMark, Notice, Skeleton } from "../../ui/feedback";
import { useAnalysis } from "../analysis/useAnalysis";

const ROW_LIMIT = 600;
const ancestors = (path: string | null) => path ? path.split("/").slice(0, -1).map((_, index, parts) => parts.slice(0, index + 1).join("/")) : [];

export function ExplorerTab({ path }: { path: string | null }) {
  const { tree, project } = useWorkspace();
  const [query, setQuery] = useState("");
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  const items = useMemo(() => tree.data?.items ?? [], [tree.data]);
  // Folders leading to the selected file start open; an explicit toggle always wins.
  const open = useMemo(() => {
    const set = new Set(ancestors(path));
    for (const [folder, value] of Object.entries(toggled)) if (value) set.add(folder); else set.delete(folder);
    return set;
  }, [path, toggled]);
  const rows = useMemo(() => visibleRows(items, open, query), [items, open, query]);
  const selected = items.find((item) => item.path === path) ?? null;
  const focusPath = rows.some((row) => row.entry.path === path) ? path : rows[0]?.entry.path;

  if (tree.error && !tree.data) return <ErrorState message={tree.error} onRetry={tree.reload} />;
  if (!tree.data) return <Skeleton rows={8} label="Loading files" />;
  if (!items.length) return <EmptyState icon={FolderUp} title="This project is empty" action={<Button variant="primary" onClick={() => navigate("projects", project!.id)}>Import a folder</Button>}>Import a folder to browse it here.</EmptyState>;

  const activate = (entry: ProjectTreeEntry) => entry.kind === "directory"
    ? setToggled((current) => ({ ...current, [entry.path]: !open.has(entry.path) }))
    : navigate("repository", "files", entry.path);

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
    <div className="split split-tree">
      <section className="split-list" aria-label="Files">
        <SearchInput label="Filter files" value={query} onChange={setQuery} />
        {tree.data.truncated && <Notice tone="warning">This project is large. The API lists its first 5,000 entries.</Notice>}
        <div className="tree" role="tree" aria-label="Project files" onKeyDown={onKeyDown}>
          {rows.slice(0, ROW_LIMIT).map(({ entry, depth }) => {
            const folder = entry.kind === "directory";
            const isOpen = folder && open.has(entry.path);
            return (
              <button type="button" role="treeitem" key={entry.path} aria-level={depth + 1} aria-expanded={folder ? isOpen : undefined} aria-selected={entry.path === path}
                tabIndex={entry.path === focusPath ? 0 : -1} style={{ paddingInlineStart: 8 + depth * 16 }} title={entry.path} onClick={() => activate(entry)}>
                {folder ? <ChevronRight className={isOpen ? "chevron open" : "chevron"} size={13} aria-hidden /> : <span className="chevron" />}
                {folder ? (isOpen ? <FolderOpen size={15} aria-hidden /> : <Folder size={15} aria-hidden />) : /\.(md|txt|log|csv|lock)$/i.test(entry.name) ? <File size={15} aria-hidden /> : <FileCode2 size={15} aria-hidden />}
                <span className="truncate">{query ? entry.path : entry.name}</span>
              </button>
            );
          })}
          {!rows.length && <p className="muted">No file matches “{query}”.</p>}
          {rows.length > ROW_LIMIT && <p className="muted">Showing {ROW_LIMIT} of {rows.length.toLocaleString()} rows. Filter to narrow the list.</p>}
        </div>
      </section>
      <section className="split-detail" aria-label="File details">
        {selected ? <FileDetail key={selected.path} entry={selected} items={items} /> : <p className="muted split-placeholder">{path ? "That path isn't in this project." : `Choose a file to see what it connects to. ${plural(items.filter((item) => item.kind === "file").length, "file")} in total.`}</p>}
      </section>
    </div>
  );
}

function FileDetail({ entry, items }: { entry: ProjectTreeEntry; items: ProjectTreeEntry[] }) {
  const { draft, setDraft, openConversation, setPatchDraft } = useWorkspace();
  const dependencies = useAnalysis("dependencies");
  const report = useMemo(() => dependencies.reply ? parseDependencies(dependencies.reply) : null, [dependencies.reply]);
  const imports = [...new Set(report?.edges.filter((edge) => edge.source === entry.path).map((edge) => edge.target))];
  const importedBy = [...new Set(report?.edges.filter((edge) => edge.target === entry.path).map((edge) => edge.source))];
  const similar = namesakes(items, entry.path);

  return (
    <article className="file-detail">
      <header><h2 className="mono">{baseName(entry.path)}</h2><CopyButton text={entry.path} label="Copy path" /></header>
      <p className="muted mono">{entry.path}</p>
      <div className="memory-actions">
        <Button variant="primary" icon={MessageSquare} onClick={() => { openConversation(null); setDraft({ text: `Explain what \`${entry.path}\` does and how it is used.`, files: [...new Set([...draft.files, entry.path])] }); navigate("workspace"); }}>Ask about this file</Button>
        {entry.name.endsWith(".py") && <Button icon={Waypoints} onClick={() => navigate("repository", "impact", entry.path)}>Change impact</Button>}
        <Button icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: entry.path, issue: "" }); navigate("patches"); }}>Propose a patch</Button>
      </div>
      <dl className="facts">
        <div><dt>Size</dt><dd>{entry.size === undefined ? "Unknown" : formatBytes(entry.size)}</dd></div>
        <div><dt>Folder</dt><dd className="mono">{dirName(entry.path) || "Project root"}</dd></div>
      </dl>
      <h3>Related files</h3>
      {report ? (
        <>
          <RelatedList title="Imports" paths={imports} empty="No local imports in the last dependency map." />
          <RelatedList title="Imported by" paths={importedBy} empty="No importers in the last dependency map." />
          <EvidenceMark level="static" />
        </>
      ) : <p className="muted">Import links appear after you <a href={href("repository", "dependencies")}>run the dependency map</a>. It covers Python files.</p>}
      {similar.length > 0 && <RelatedList title="Same name elsewhere" paths={similar} empty="" />}
      <Notice>File contents can't be shown: the API lists files but has no endpoint to read one. Ask the agent about the file instead.</Notice>
    </article>
  );
}

function RelatedList({ title, paths, empty }: { title: string; paths: string[]; empty: string }) {
  return <div className="related"><h4>{title}</h4>{paths.length ? <ul>{paths.map((path) => <li key={path}><a className="mono" href={href("repository", "files", path)}>{path}</a></li>)}</ul> : <p className="muted">{empty}</p>}</div>;
}
