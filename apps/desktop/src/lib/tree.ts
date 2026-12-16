import type { ProjectTreeEntry } from "../projectApi";
import { baseName, extensionOf } from "./format.ts";

export type TreeRow = { entry: ProjectTreeEntry; depth: number };

/** Flattens the listing into visible rows, folders first at each level. */
export function visibleRows(items: ProjectTreeEntry[], open: ReadonlySet<string>, query: string): TreeRow[] {
  const needle = query.trim().toLowerCase();
  if (needle) return items.filter((item) => item.kind === "file" && item.path.toLowerCase().includes(needle)).map((entry) => ({ entry, depth: 0 }));
  const children = new Map<string, ProjectTreeEntry[]>();
  for (const item of items) {
    const parent = item.path.includes("/") ? item.path.slice(0, item.path.lastIndexOf("/")) : "";
    const list = children.get(parent);
    if (list) list.push(item); else children.set(parent, [item]);
  }
  const rows: TreeRow[] = [];
  const walk = (parent: string, depth: number) => {
    const list = (children.get(parent) ?? []).toSorted((a, b) => (a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === "directory" ? -1 : 1));
    for (const entry of list) {
      rows.push({ entry, depth });
      if (entry.kind === "directory" && open.has(entry.path)) walk(entry.path, depth + 1);
    }
  };
  walk("", 0);
  return rows;
}

export type LanguageShare = { name: string; files: number; bytes: number; share: number };

const LANGUAGES: Record<string, string> = {
  py: "Python", ts: "TypeScript", tsx: "TypeScript", js: "JavaScript", jsx: "JavaScript", mjs: "JavaScript", java: "Java", kt: "Kotlin", go: "Go", rs: "Rust",
  rb: "Ruby", php: "PHP", cs: "C#", c: "C", h: "C", cpp: "C++", hpp: "C++", swift: "Swift", dart: "Dart", sql: "SQL", html: "HTML", css: "CSS", scss: "CSS",
  sh: "Shell", ps1: "PowerShell", vue: "Vue", svelte: "Svelte",
};

/** Share of recognised source code by size. Data, docs and binaries are left out. */
export function languageShares(items: ProjectTreeEntry[]): LanguageShare[] {
  const totals = new Map<string, { files: number; bytes: number }>();
  for (const item of items) {
    const name = item.kind === "file" ? LANGUAGES[extensionOf(item.name)] : undefined;
    if (!name) continue;
    const total = totals.get(name) ?? { files: 0, bytes: 0 };
    total.files++;
    total.bytes += item.size ?? 0;
    totals.set(name, total);
  }
  const all = [...totals.values()].reduce((sum, total) => sum + total.bytes, 0);
  return [...totals].map(([name, total]) => ({ name, ...total, share: all ? total.bytes / all : 0 })).sort((a, b) => b.bytes - a.bytes);
}

/** Files that share a name stem, such as a module and its conventional test. */
export function namesakes(items: ProjectTreeEntry[], path: string): string[] {
  const stem = (value: string) => baseName(value).replace(/\.[^.]+$/, "").replace(/^test_|_test$|\.(test|spec)$/g, "").toLowerCase();
  const target = stem(path);
  if (!target || target === "index" || target === "__init__") return [];
  return items.filter((item) => item.kind === "file" && item.path !== path && stem(item.path) === target).map((item) => item.path);
}
