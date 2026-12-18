type Edge = { source_file: string; target_file: string };
export type GraphNode = { id: string; layer: number; row: number; imports: number; importedBy: number };
export type GraphLayout = { nodes: GraphNode[]; links: { source: string; target: string }[]; layers: number; rows: number; hidden: number };

/** Layered left-to-right layout: importers on the left, what they import to the right. */
export function layoutGraph(edges: Edge[], limit = 60): GraphLayout {
  const unique = new Map<string, { source: string; target: string }>();
  for (const { source_file: source, target_file: target } of edges) if (source !== target) unique.set(`${source}\n${target}`, { source, target });
  let links = [...unique.values()];

  const degree = new Map<string, number>();
  for (const link of links) for (const id of [link.source, link.target]) degree.set(id, (degree.get(id) ?? 0) + 1);
  const ranked = [...degree.keys()].sort((a, b) => degree.get(b)! - degree.get(a)! || a.localeCompare(b));
  const kept = new Set(ranked.slice(0, limit));
  links = links.filter((link) => kept.has(link.source) && kept.has(link.target));

  const out = new Map<string, string[]>();
  const into = new Map<string, string[]>();
  for (const id of kept) { out.set(id, []); into.set(id, []); }
  for (const { source, target } of links) { out.get(source)!.push(target); into.get(target)!.push(source); }

  // Longest path from a root; links that close a cycle are ignored for layering.
  const layer = new Map<string, number>();
  const visiting = new Set<string>();
  const place = (id: string): number => {
    const known = layer.get(id);
    if (known !== undefined) return known;
    visiting.add(id);
    let depth = 0;
    for (const parent of into.get(id)!) if (!visiting.has(parent)) depth = Math.max(depth, place(parent) + 1);
    visiting.delete(id);
    layer.set(id, depth);
    return depth;
  };
  for (const id of [...kept].sort()) place(id);

  const columns: string[][] = [];
  for (const id of [...kept].sort()) (columns[layer.get(id)!] ??= []).push(id);
  const row = new Map<string, number>();
  for (const column of columns) {
    const weight = (id: string) => {
      const rows = into.get(id)!.map((parent) => row.get(parent)).filter((value) => value !== undefined);
      return rows.length ? rows.reduce((sum, value) => sum + value, 0) / rows.length : 0;
    };
    const order = column.map((id) => ({ id, value: weight(id) })).sort((a, b) => a.value - b.value || a.id.localeCompare(b.id));
    order.forEach(({ id }, index) => row.set(id, index));
  }

  return {
    nodes: [...kept].map((id) => ({
      id, layer: layer.get(id)!, row: row.get(id)!, imports: out.get(id)!.length, importedBy: into.get(id)!.length,
    })),
    links,
    layers: columns.length,
    rows: Math.max(0, ...columns.map((column) => column.length)),
    hidden: degree.size - kept.size,
  };
}
