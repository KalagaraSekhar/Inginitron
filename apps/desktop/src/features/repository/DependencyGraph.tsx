import { useMemo, useState } from "react";
import { Minus, Plus } from "lucide-react";
import { baseName, dirName, plural } from "../../lib/format";
import { layoutGraph } from "../../lib/graph";
import type { DependencyEdge } from "../../lib/reports";
import { IconButton } from "../../ui/controls";

const WIDTH = 176, HEIGHT = 42, GAP_X = 72, GAP_Y = 14, PAD = 16;
const clip = (text: string, length: number) => (text.length > length ? `${text.slice(0, length - 1)}…` : text);

export function DependencyGraph({ edges, selected, onSelect }: { edges: DependencyEdge[]; selected: string | null; onSelect: (path: string | null) => void }) {
  const [zoom, setZoom] = useState(1);
  const graph = useMemo(() => layoutGraph(edges), [edges]);
  const width = PAD * 2 + graph.layers * WIDTH + Math.max(0, graph.layers - 1) * GAP_X;
  const height = PAD * 2 + graph.rows * HEIGHT + Math.max(0, graph.rows - 1) * GAP_Y;
  const places = new Map(graph.nodes.map((node) => {
    const column = graph.nodes.filter((other) => other.layer === node.layer).length;
    const offset = ((graph.rows - column) * (HEIGHT + GAP_Y)) / 2;
    return [node.id, { x: PAD + node.layer * (WIDTH + GAP_X), y: PAD + offset + node.row * (HEIGHT + GAP_Y) }];
  }));
  const near = selected ? new Set(graph.links.filter((link) => link.source === selected || link.target === selected).flatMap((link) => [link.source, link.target])) : null;

  return (
    <figure className="graph">
      <div className="graph-tools">
        <span className="muted">Importers on the left, what they import to the right.{graph.hidden > 0 && ` ${plural(graph.hidden, "less connected file")} not drawn.`}</span>
        <IconButton icon={Minus} label="Zoom out" disabled={zoom <= 0.5} onClick={() => setZoom((value) => Math.max(0.5, value - 0.25))} />
        <IconButton icon={Plus} label="Zoom in" tip="left" disabled={zoom >= 2} onClick={() => setZoom((value) => Math.min(2, value + 0.25))} />
      </div>
      <div className="graph-scroll">
        <svg width={width * zoom} height={height * zoom} viewBox={`0 0 ${width} ${height}`} role="group" aria-label="Dependency graph" onClick={() => onSelect(null)}>
          <defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 8 4 0 8z" fill="context-stroke" /></marker></defs>
          {graph.links.map(({ source, target }) => {
            const from = places.get(source)!, to = places.get(target)!;
            const back = to.x <= from.x;
            const x1 = from.x + WIDTH, y1 = from.y + HEIGHT / 2, x2 = back ? to.x + WIDTH : to.x, y2 = to.y + HEIGHT / 2;
            const bend = back ? x1 + GAP_X * 0.7 : (x1 + x2) / 2;
            const lit = source === selected || target === selected;
            return <path key={`${source}>${target}`} className={`link${lit ? " lit" : near ? " dim" : ""}`} markerEnd="url(#arrow)" d={`M${x1} ${y1} C${bend} ${y1} ${bend} ${y2} ${x2} ${y2}`} />;
          })}
          {graph.nodes.map((node) => {
            const at = places.get(node.id)!;
            const pick = () => onSelect(node.id === selected ? null : node.id);
            return (
              <g key={node.id} className={`node${node.id === selected ? " lit" : near && !near.has(node.id) ? " dim" : ""}`} transform={`translate(${at.x} ${at.y})`}
                role="button" tabIndex={0} aria-pressed={node.id === selected} aria-label={`${node.id}, imports ${node.imports}, imported by ${node.importedBy}`}
                onClick={(event) => { event.stopPropagation(); pick(); }}
                onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); pick(); } }}>
                <title>{node.id}</title>
                <rect width={WIDTH} height={HEIGHT} rx="5" />
                <text x="11" y="18" className="node-name">{clip(baseName(node.id), 21)}</text>
                <text x="11" y="33" className="node-path">{clip(dirName(node.id) || "project root", 25)}</text>
              </g>
            );
          })}
        </svg>
      </div>
    </figure>
  );
}
