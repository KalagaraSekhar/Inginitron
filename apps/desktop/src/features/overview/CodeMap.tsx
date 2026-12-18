import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { GitPullRequestDraft, MessageSquare, Radius, X } from "lucide-react";
import { KINDS, partOf, type Codebase, type CodeFile, type Kind } from "../../lib/codebase";
import { baseName, dirName, formatBytes, plural } from "../../lib/format";
import { href, navigate } from "../../lib/router";
import { squarify, type Box } from "../../lib/treemap";
import { useWorkspace } from "../../state/workspace";
import { Button, IconButton, SearchInput, Segmented } from "../../ui/controls";
import { useAskAbout } from "./useAskAbout";

type Lens = "kind" | "complexity" | "usedBy" | "findings";
const LENSES: { id: Lens; label: string }[] = [
  { id: "kind", label: "Kind" }, { id: "complexity", label: "Complexity" }, { id: "usedBy", label: "Used by" }, { id: "findings", label: "Findings" },
];
/** Upper bound of each step; the last step is open-ended. */
const STEPS: Record<Exclude<Lens, "kind">, { bounds: number[]; names: string[]; unit: string }> = {
  complexity: { bounds: [5, 10, 20, 40], names: ["0–5", "6–10", "11–20", "21–40", "41+"], unit: "Most complex function in each file" },
  usedBy: { bounds: [0, 2, 5, 10], names: ["0", "1–2", "3–5", "6–10", "11+"], unit: "Files that import it" },
  findings: { bounds: [0, 2, 5, 10], names: ["0", "1–2", "3–5", "6–10", "11+"], unit: "Quality and security findings" },
};
const HEADER = 20;
const MAX_TILES = 700;

/** Lines once the server has counted them. Binary files, and the first paint, use file size. */
const weight = (file: CodeFile, kind: Kind | null, measured: boolean) => (measured && kind !== "assets" ? file.lines ?? 0 : file.size);
const reading = (file: CodeFile, lens: Exclude<Lens, "kind">) => (file.complexity === null ? null : lens === "usedBy" ? file.usedBy.length : file[lens] ?? 0);
function step(file: CodeFile, lens: Lens): string {
  if (lens === "kind") return file.kind;
  const value = reading(file, lens);
  if (value === null) return "none";
  const index = STEPS[lens].bounds.findIndex((bound) => value <= bound);
  return `s${index < 0 ? 4 : index}`;
}

export function CodeMap({ code, measured }: { code: Codebase; measured: boolean }) {
  const [kind, setKind] = useState<Kind | null>(null);
  const [lens, setLens] = useState<Lens>("kind");
  const [view, setView] = useState<"map" | "list">("map");
  const [selected, setSelected] = useState<string | null>(null);
  const file = selected ? code.byPath.get(selected) ?? null : null;
  const shown = useMemo(() => code.files.filter((item) => (kind ? item.kind === kind : !KINDS.find((entry) => entry.id === item.kind)!.offMap)), [code, kind]);
  function choose(next: Kind | null) {
    setKind(next);
    if (next && file && file.kind !== next) setSelected(null);
  }
  const mapped = code.kinds.filter((item) => !item.offMap), aside = code.kinds.filter((item) => item.offMap);
  const row = (item: Codebase["kinds"][number]) => (
    <li key={item.id}>
      <button type="button" aria-pressed={kind === item.id} title={item.about} onClick={() => choose(kind === item.id ? null : item.id)}>
        <i data-fill={item.id} aria-hidden /><span>{item.label}</span><span>{item.files.toLocaleString()}</span><span>{item.id === "assets" ? formatBytes(item.size) : measured ? item.lines.toLocaleString() : ""}</span>
      </button>
    </li>
  );

  return (
    <div className="code-map">
      <nav className="kinds" aria-label="Kinds of file">
        <p className="kinds-head" aria-hidden><span>Kind</span><span>Files</span><span>{measured ? "Lines" : ""}</span></p>
        <ul>{mapped.map(row)}</ul>
        {aside.length > 0 && <><p className="kinds-note">Kept off the map</p><ul>{aside.map(row)}</ul></>}
      </nav>
      <div className="map-main">
        <div className="toolbar map-toolbar">
          <Segmented label="View" value={view} onChange={setView} items={[{ id: "map", label: "Map" }, { id: "list", label: "List" }]} />
          {view === "map" && measured && <div className="map-lens"><span className="muted">Colour by</span><Segmented label="Colour by" value={lens} onChange={setLens} items={LENSES} /></div>}
          {kind && <Button size="sm" variant="ghost" icon={X} onClick={() => choose(null)}>Show every kind</Button>}
        </div>
        {view === "map" ? <Treemap files={shown} kind={kind} measured={measured} lens={measured ? lens : "kind"} selected={selected} onSelect={setSelected} onKind={choose} /> : <FileList files={shown} measured={measured} selected={selected} onSelect={setSelected} />}
        {view === "map" && <Legend lens={measured ? lens : "kind"} measured={measured} kind={kind} />}
        {file && <FileCard key={file.path} file={file} onClose={() => setSelected(null)} />}
      </div>
    </div>
  );
}

function Legend({ lens, measured, kind }: { lens: Lens; measured: boolean; kind: Kind | null }) {
  const size = kind === "assets" || !measured ? "Bigger boxes are bigger files." : "Bigger boxes have more lines.";
  if (lens === "kind") return <p className="map-legend muted">{size} {measured ? "Select one to see what it connects to." : "Select one to open it or ask about it."}</p>;
  return (
    <div className="map-legend">
      <span className="muted">{STEPS[lens].unit}</span>
      <ul>{STEPS[lens].names.map((name, index) => <li key={name}><i data-fill={`s${index}`} aria-hidden />{name}</li>)}<li><i data-fill="none" aria-hidden />Not Python</li></ul>
    </div>
  );
}

type Tile = Box & { file: CodeFile };
type Group = Box & { id: string; label: string; kind: Kind | null; tiles: Tile[]; hidden: number };

/** Blocks for each kind, or for each folder once one kind is chosen, with the files inside. */
function layout(files: CodeFile[], kind: Kind | null, measured: boolean, width: number, height: number): Group[] {
  const groups = new Map<string, CodeFile[]>();
  for (const file of files) {
    const id = kind ? partOf(file.path) : file.kind;
    const group = groups.get(id);
    if (group) group.push(file); else groups.set(id, [file]);
  }
  const total = files.reduce((sum, file) => sum + weight(file, kind, measured), 0) || 1;
  const sized = [...groups].map(([id, list]) => ({ id, list: list.sort((a, b) => weight(b, kind, measured) - weight(a, kind, measured)), weight: list.reduce((sum, file) => sum + Math.max(weight(file, kind, measured), total / 4000), 0) })).sort((a, b) => b.weight - a.weight);
  const boxes = squarify(sized.map((group) => group.weight), { x: 0, y: 0, width, height });
  return sized.map((group, index) => {
    const box = boxes[index];
    const titled = box.width > 46 && box.height > HEADER * 2;
    const inner = { x: box.x + 1, y: box.y + (titled ? HEADER : 1), width: Math.max(0, box.width - 2), height: Math.max(0, box.height - (titled ? HEADER + 1 : 2)) };
    const limit = Math.max(12, Math.round((MAX_TILES * group.list.length) / files.length));
    const kept = group.list.slice(0, limit);
    const tiles = squarify(kept.map((file) => Math.max(weight(file, kind, measured), total / 4000)), inner).map((tile, at) => ({ ...tile, file: kept[at] }));
    return { ...box, id: group.id, kind: kind ? null : (group.id as Kind), label: titled ? (kind ? group.id : KINDS.find((item) => item.id === group.id)!.label) : "", tiles, hidden: group.list.length - kept.length };
  });
}

function Treemap({ files, kind, measured, lens, selected, onSelect, onKind }: {
  files: CodeFile[]; kind: Kind | null; measured: boolean; lens: Lens; selected: string | null; onSelect: (path: string) => void; onKind: (kind: Kind) => void;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [tip, setTip] = useState<{ file: CodeFile; x: number; y: number } | null>(null);
  useEffect(() => {
    const element = frame.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: Math.round(entry.contentRect.width), height: Math.round(entry.contentRect.height) }));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const groups = useMemo(() => layout(files, kind, measured, size.width, size.height), [files, kind, measured, size]);
  const byPath = useMemo(() => new Map(files.map((file) => [file.path, file])), [files]);
  const hidden = groups.reduce((total, group) => total + group.hidden, 0);

  const fileAt = (event: { target: EventTarget }) => byPath.get((event.target as HTMLElement).closest<HTMLElement>("[data-path]")?.dataset.path ?? "");
  function move(event: PointerEvent<HTMLDivElement>) {
    const file = event.pointerType === "touch" ? undefined : fileAt(event);
    const box = frame.current!.getBoundingClientRect();
    setTip(file ? { file, x: event.clientX - box.left, y: event.clientY - box.top } : null);
  }

  const tiles = useMemo(() => groups.map((group) => (
    <div key={group.id} className="map-group">
      {group.label && (group.kind
        ? <button type="button" tabIndex={-1} className="map-title" style={{ left: group.x + 2, top: group.y, width: group.width - 4 }} onClick={() => onKind(group.kind!)}>{group.label}</button>
        : <span className="map-title mono" style={{ left: group.x + 2, top: group.y, width: group.width - 4 }}>{group.label}</span>)}
      {group.tiles.map((tile) => (
        <div key={tile.file.path} className="tile" data-path={tile.file.path} data-fill={step(tile.file, lens)} data-selected={tile.file.path === selected || undefined}
          style={{ left: tile.x, top: tile.y, width: Math.max(1, tile.width - 2), height: Math.max(1, tile.height - 2) }}>
          {tile.width > 54 && tile.height > 22 && <span>{tile.file.name}</span>}
          {tile.width > 70 && tile.height > 42 && lens !== "kind" && reading(tile.file, lens) !== null && <small>{reading(tile.file, lens)}</small>}
        </div>
      ))}
    </div>
  )), [groups, lens, selected, onKind]);

  return (
    <>
      <div className="treemap" ref={frame} role="img" aria-label={`Map of ${plural(files.length, "file")}. The list view shows the same files as a table.`}
        onPointerMove={move} onPointerLeave={() => setTip(null)} onClick={(event) => { const file = fileAt(event); if (file) onSelect(file.path); }}>
        {tiles}
        {tip && <MapTip {...tip} width={size.width} height={size.height} />}
      </div>
      {hidden > 0 && <p className="muted map-legend">The {plural(hidden, "smallest file")} {hidden === 1 ? "is" : "are"} left off the map. The list has every file.</p>}
    </>
  );
}

const TIP_WIDTH = 264;
function MapTip({ file, x, y, width, height }: { file: CodeFile; x: number; y: number; width: number; height: number }) {
  const left = x + 16 + TIP_WIDTH > width ? Math.max(0, x - TIP_WIDTH - 12) : x + 16;
  const below = y < height * 0.6;
  return (
    <div className="map-tip" style={{ left, width: TIP_WIDTH, ...(below ? { top: y + 14 } : { bottom: height - y + 10 }) }} aria-hidden>
      <strong>{file.name}</strong>
      <span className="mono">{dirName(file.path) || "Project root"}</span>
      <dl>
        <div><dt>{file.lines === null ? "Size" : "Lines"}</dt><dd>{file.lines === null ? formatBytes(file.size) : file.lines.toLocaleString()}</dd></div>
        {file.complexity !== null && <><div><dt>Complexity</dt><dd>{file.complexity}</dd></div><div><dt>Used by</dt><dd>{file.usedBy.length}</dd></div><div><dt>Findings</dt><dd>{file.findings}</dd></div></>}
      </dl>
    </div>
  );
}

/** What one file connects to, and what can be done with it. */
function FileCard({ file, onClose }: { file: CodeFile; onClose: () => void }) {
  const { setPatchDraft } = useWorkspace();
  const ask = useAskAbout();
  const python = file.complexity !== null;
  const card = useRef<HTMLElement>(null);
  useEffect(() => { void card.current?.scrollIntoView({ block: "nearest" }); }, []);
  return (
    <article className="file-card" ref={card} aria-label={`Details of ${file.name}`}>
      <header>
        <i data-fill={file.kind} aria-hidden />
        <div><h3><a className="mono" href={href("files", file.path)}>{file.path}</a></h3><p className="muted">{KINDS.find((item) => item.id === file.kind)!.label}, {file.lines === null ? formatBytes(file.size) : plural(file.lines, "line")}{python && `, ${plural(file.functions, "function")}`}</p></div>
        <IconButton icon={X} label="Close details" tip="left" onClick={onClose} />
      </header>
      {python && (
        <dl className="file-facts">
          <div><dt>Most complex function</dt><dd>{file.symbol ? <><span className="mono">{file.symbol}</span> scores {file.complexity}</> : "No functions"}</dd></div>
          <div><dt>Used by</dt><dd><PathList paths={file.usedBy} empty="No other file" /></dd></div>
          <div><dt>Uses</dt><dd><PathList paths={file.uses} empty="No other file" /></dd></div>
          {file.kind !== "tests" && <div><dt>Tests</dt><dd><PathList paths={file.tests} empty="None import it or share its name" /></dd></div>}
          <div><dt>Findings</dt><dd>{file.findings ? `${file.findings}${file.severe ? `, ${file.severe} high severity` : ""}` : "None"}</dd></div>
        </dl>
      )}
      <div className="actions">
        <Button size="sm" variant="primary" icon={MessageSquare} onClick={() => ask(file.path)}>Ask about this file</Button>
        {python && <Button size="sm" icon={Radius} onClick={() => navigate("impact", file.path)}>Change impact</Button>}
        {file.kind !== "copies" && file.kind !== "assets" && file.kind !== "generated" && <Button size="sm" icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: file.path, issue: "" }); navigate("patches"); }}>Propose a patch</Button>}
      </div>
    </article>
  );
}

function PathList({ paths, empty }: { paths: string[]; empty: string }) {
  if (!paths.length) return empty;
  return <>{paths.slice(0, 4).map((path) => <a key={path} className="mono" href={href("files", path)} title={path}>{baseName(path) === "__init__.py" ? path : baseName(path)}</a>)}{paths.length > 4 && <span className="muted">and {paths.length - 4} more</span>}</>;
}

type Column = "path" | "lines" | "complexity" | "usedBy" | "findings";
const COLUMNS: { id: Column; label: string }[] = [{ id: "path", label: "File" }, { id: "lines", label: "Lines" }, { id: "complexity", label: "Complexity" }, { id: "usedBy", label: "Used by" }, { id: "findings", label: "Findings" }];
const ROWS = 150;

function FileList({ files, measured, selected, onSelect }: { files: CodeFile[]; measured: boolean; selected: string | null; onSelect: (path: string) => void }) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Column>(measured ? "lines" : "path");
  const rows = useMemo(() => {
    const value = (file: CodeFile) => (sort === "usedBy" ? (file.complexity === null ? -1 : file.usedBy.length) : sort === "path" ? 0 : file[sort] ?? -1);
    const needle = query.trim().toLowerCase();
    return files.filter((file) => file.path.toLowerCase().includes(needle)).sort((a, b) => value(b) - value(a) || a.path.localeCompare(b.path));
  }, [files, sort, query]);
  const columns = measured ? COLUMNS : COLUMNS.slice(0, 1);
  return (
    <div className="map-list">
      <SearchInput label="Filter files by path" value={query} onChange={setQuery} />
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Files">
        <table className="table">
          <thead><tr>{columns.map((column) => <th key={column.id} aria-sort={sort === column.id ? (column.id === "path" ? "ascending" : "descending") : undefined}><button type="button" onClick={() => setSort(column.id)}>{column.label}</button></th>)}</tr></thead>
          <tbody>{rows.slice(0, ROWS).map((file) => (
            <tr key={file.path} data-selected={file.path === selected || undefined}>
              <td className="mono"><button type="button" onClick={() => onSelect(file.path)}><i data-fill={file.kind} aria-hidden />{file.path}</button></td>
              {measured && <><td className="tabular">{file.lines?.toLocaleString() ?? "–"}</td><td className="tabular">{file.complexity ?? "–"}</td><td className="tabular">{file.complexity === null ? "–" : file.usedBy.length}</td><td className="tabular">{file.findings ?? "–"}</td></>}
            </tr>
          ))}</tbody>
        </table>
      </div>
      <p className="muted map-legend">{rows.length > ROWS ? `Showing ${ROWS} of ${rows.length.toLocaleString()} files. Filter to narrow the list.` : plural(rows.length, "file")}</p>
    </div>
  );
}
