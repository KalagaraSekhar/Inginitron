import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { Maximize, Minus, Plus } from "lucide-react";
import type { DependencyEdge } from "../../api/analysis";
import { baseName, dirName, plural } from "../../lib/format";
import { layoutGraph } from "../../lib/graph";
import { IconButton, SearchInput } from "../../ui/controls";

const WIDTH = 176, HEIGHT = 42, GAP_X = 72, GAP_Y = 14, PAD = 20;
const MIN_FRAME = 320, MAX_FRAME = 560;
const clip = (text: string, length: number) => (text.length > length ? `${text.slice(0, length - 1)}…` : text);
type View = { x: number; y: number; zoom: number };
const limitZoom = (zoom: number) => Math.min(2.5, Math.max(0.3, zoom));

export function DependencyGraph({ edges, selected, onSelect }: { edges: DependencyEdge[]; selected: string | null; onSelect: (path: string | null) => void }) {
  const [moved, setMoved] = useState<View | null>(null);
  const [size, setSize] = useState({ width: 900, height: MIN_FRAME });
  const [query, setQuery] = useState("");
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const frame = useRef<HTMLDivElement>(null);
  const graph = useMemo(() => layoutGraph(edges), [edges]);

  useEffect(() => {
    const element = frame.current;
    if (!element) return;
    const observer = new ResizeObserver(() => setSize({ width: element.clientWidth, height: element.clientHeight }));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const width = PAD * 2 + graph.layers * WIDTH + Math.max(0, graph.layers - 1) * GAP_X;
  const height = PAD * 2 + graph.rows * HEIGHT + Math.max(0, graph.rows - 1) * GAP_Y;
  const places = useMemo(() => {
    const columns = new Map<number, number>();
    for (const node of graph.nodes) columns.set(node.layer, (columns.get(node.layer) ?? 0) + 1);
    return new Map(graph.nodes.map((node) => [node.id, {
      x: PAD + node.layer * (WIDTH + GAP_X),
      y: PAD + ((graph.rows - columns.get(node.layer)!) * (HEIGHT + GAP_Y)) / 2 + node.row * (HEIGHT + GAP_Y),
    }]));
  }, [graph]);

  const needle = query.trim().toLowerCase();
  const found = needle ? new Set(graph.nodes.filter((node) => node.id.toLowerCase().includes(needle)).map((node) => node.id)) : null;
  const near = selected ? new Set(graph.links.filter((link) => link.source === selected || link.target === selected).flatMap((link) => [link.source, link.target])) : null;
  const dimmed = (id: string) => id !== selected && ((near && !near.has(id)) || (found && !found.has(id)));

  // Until someone moves it, the graph stays fitted to the frame, whatever the frame's size.
  const fitted = limitZoom(Math.min(size.width / width, size.height / height, 1));
  const view = moved ?? { zoom: fitted, x: Math.max(0, (size.width - width * fitted) / 2), y: Math.max(0, (size.height - height * fitted) / 2) };

  const zoomBy = (factor: number) => {
    const zoom = limitZoom(view.zoom * factor);
    const ratio = zoom / view.zoom;
    const center = { x: size.width / 2, y: size.height / 2 };
    setMoved({ zoom, x: center.x - (center.x - view.x) * ratio, y: center.y - (center.y - view.y) * ratio });
  };
  const bring = (id: string) => {
    const at = places.get(id)!;
    setMoved({ zoom: view.zoom, x: size.width / 2 - (at.x + WIDTH / 2) * view.zoom, y: size.height / 2 - (at.y + HEIGHT / 2) * view.zoom });
    onSelect(id);
  };

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button === 0) drag.current = { x: event.clientX - view.x, y: event.clientY - view.y, moved: false };
  }
  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (!start) return;
    const x = event.clientX - start.x, y = event.clientY - start.y;
    if (!start.moved && Math.hypot(x - view.x, y - view.y) < 4) return;
    start.moved = true;
    event.currentTarget.setPointerCapture(event.pointerId);
    setMoved({ zoom: view.zoom, x, y });
  }
  /** A drag that ends over a file must not also select it. */
  const clicked = (action: () => void) => { if (!drag.current?.moved) action(); drag.current = null; };

  return (
    <figure className="graph">
      <div className="graph-tools">
        <form onSubmit={(event) => { event.preventDefault(); const first = found && [...found][0]; if (first) bring(first); }}>
          <SearchInput label="Find a file in the graph" value={query} onChange={setQuery} />
        </form>
        {found && <span className="muted" role="status">{found.size ? `${plural(found.size, "match", "matches")}, Enter to jump` : "No match"}</span>}
        <span className="push" />
        <IconButton icon={Minus} label="Zoom out" disabled={view.zoom <= 0.3} onClick={() => zoomBy(0.8)} />
        <IconButton icon={Plus} label="Zoom in" disabled={view.zoom >= 2.5} onClick={() => zoomBy(1.25)} />
        <IconButton icon={Maximize} label="Fit to view" tip="left" onClick={() => setMoved(null)} />
      </div>
      <div className="graph-view" ref={frame} style={{ height: Math.min(MAX_FRAME, Math.max(MIN_FRAME, height + 24)) }} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={() => { if (!drag.current?.moved) drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>
        <svg width="100%" height="100%" role="group" aria-label="Dependency graph" onClick={() => clicked(() => onSelect(null))}>
          <defs>
            <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path className="arrow" d="M0 0 8 4 0 8z" /></marker>
            <marker id="arrow-lit" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse"><path className="arrow lit" d="M0 0 8 4 0 8z" /></marker>
          </defs>
          <g className="graph-world" transform={`translate(${view.x} ${view.y}) scale(${view.zoom})`}>
            {graph.links.map(({ source, target }) => {
              const from = places.get(source)!, to = places.get(target)!;
              const back = to.x <= from.x;
              const x1 = from.x + WIDTH, y1 = from.y + HEIGHT / 2, x2 = back ? to.x + WIDTH : to.x, y2 = to.y + HEIGHT / 2;
              const bend = back ? x1 + GAP_X * 0.7 : (x1 + x2) / 2;
              const lit = source === selected || target === selected;
              return <path key={`${source}>${target}`} className={`link${lit ? " lit" : near || found ? " dim" : ""}`} markerEnd={lit ? "url(#arrow-lit)" : "url(#arrow)"} d={`M${x1} ${y1} C${bend} ${y1} ${bend} ${y2} ${x2} ${y2}`} />;
            })}
            {graph.nodes.map((node) => {
              const at = places.get(node.id)!;
              const pick = () => onSelect(node.id === selected ? null : node.id);
              return (
                <g key={node.id} className={`node${node.id === selected ? " lit" : dimmed(node.id) ? " dim" : ""}`} transform={`translate(${at.x} ${at.y})`}
                  role="button" tabIndex={0} aria-pressed={node.id === selected} aria-label={`${node.id}, imports ${node.imports}, imported by ${node.importedBy}`}
                  onClick={(event) => { event.stopPropagation(); clicked(pick); }}
                  onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); pick(); } }}>
                  <title>{node.id}</title>
                  <rect width={WIDTH} height={HEIGHT} rx="5" />
                  <text x="11" y="18" className="node-name">{clip(baseName(node.id), 21)}</text>
                  <text x="11" y="33" className="node-path">{clip(dirName(node.id) || "project root", 25)}</text>
                </g>
              );
            })}
          </g>
        </svg>
      </div>
      <figcaption>
        <span><svg width="34" height="10" aria-hidden="true"><path className="link" d="M0 5H27" markerEnd="url(#arrow)" /></svg>imports</span>
        <span><svg width="34" height="10" aria-hidden="true"><path className="link lit" d="M0 5H27" markerEnd="url(#arrow-lit)" /></svg>linked to the selected file</span>
        <span className="push">Drag to pan. Files that import others sit to the left.{graph.hidden > 0 && ` ${plural(graph.hidden, "less connected file")} not drawn.`}</span>
      </figcaption>
    </figure>
  );
}
