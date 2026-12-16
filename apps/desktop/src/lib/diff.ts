export type DiffLine = {
  kind: "context" | "add" | "remove";
  text: string;
  oldNumber: number | null;
  newNumber: number | null;
};
export type DiffHunk = { header: string; lines: DiffLine[] };
export type ParsedDiff = { hunks: DiffHunk[]; added: number; removed: number };
export type SplitRow = { left: DiffLine | null; right: DiffLine | null };

const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

export function parseUnifiedDiff(diff: string): ParsedDiff {
  const hunks: DiffHunk[] = [];
  let current: DiffHunk | null = null;
  let oldNumber = 0;
  let newNumber = 0;
  let added = 0;
  let removed = 0;

  const rows = diff.replace(/\r\n/g, "\n").split("\n");
  if (rows.at(-1) === "") rows.pop();

  for (const row of rows) {
    const match = HUNK.exec(row);
    if (match) {
      oldNumber = Number(match[1]);
      newNumber = Number(match[2]);
      current = { header: row, lines: [] };
      hunks.push(current);
      continue;
    }
    if (!current || row.startsWith("\\")) continue;
    const text = row.slice(1);
    if (row.startsWith("+")) {
      current.lines.push({ kind: "add", text, oldNumber: null, newNumber: newNumber++ });
      added++;
    } else if (row.startsWith("-")) {
      current.lines.push({ kind: "remove", text, oldNumber: oldNumber++, newNumber: null });
      removed++;
    } else {
      current.lines.push({ kind: "context", text, oldNumber: oldNumber++, newNumber: newNumber++ });
    }
  }
  return { hunks, added, removed };
}

/** Pairs each run of removals with the additions that follow it. */
export function toSplitRows(lines: DiffLine[]): SplitRow[] {
  const rows: SplitRow[] = [];
  let index = 0;
  while (index < lines.length) {
    if (lines[index].kind === "context") {
      rows.push({ left: lines[index], right: lines[index] });
      index++;
      continue;
    }
    const removed: DiffLine[] = [];
    const added: DiffLine[] = [];
    while (index < lines.length && lines[index].kind === "remove") removed.push(lines[index++]);
    while (index < lines.length && lines[index].kind === "add") added.push(lines[index++]);
    for (let i = 0; i < Math.max(removed.length, added.length); i++) {
      rows.push({ left: removed[i] ?? null, right: added[i] ?? null });
    }
  }
  return rows;
}
