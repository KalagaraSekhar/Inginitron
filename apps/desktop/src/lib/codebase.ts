import { baseName, dirName, extensionOf } from "./format.ts";

/** Facts from `GET /api/projects/{id}/analysis/profile`, read by the server from source text. */
export type PythonFacts = { functions: number; public: number; documented: number; typed: number; complexity: number; symbol: string; line: number };
export type SurfaceRow = { name: string; detail: string; file: string; line: number };
export type Profile = {
  files: Record<string, { lines: number | null; python?: PythonFacts }>;
  imports: [source: string, target: string][];
  findings: { source: "quality" | "security"; severity: "critical" | "high" | "medium" | "low" | "info"; rule: string; file: string; line: number }[];
  stack: { name: string; kind: "framework" | "data" | "ai" | "tooling"; file: string }[];
  surface: {
    routes: SurfaceRow[]; tables: SurfaceRow[]; tools: SurfaceRow[]; entry_points: SurfaceRow[];
    settings: { name: string; default: boolean; file: string; line: number }[];
  };
  documented_settings: string[];
  has_settings_template: boolean;
  notes: SurfaceRow[];
  duplicates: string[][];
  truncated: boolean;
  errors: string[];
};

export type Kind = "app" | "ui" | "tests" | "data" | "config" | "docs" | "other" | "assets" | "generated" | "copies";

/** Order is fixed: it also sets each kind's colour. `offMap` kinds are drawn only when chosen. */
export const KINDS: { id: Kind; label: string; about: string; offMap?: boolean }[] = [
  { id: "app", label: "Application code", about: "Services, logic and scripts" },
  { id: "ui", label: "Interface", about: "Components, pages and styles" },
  { id: "tests", label: "Tests", about: "Automated tests and fixtures" },
  { id: "data", label: "Data and migrations", about: "Migrations, SQL and data files" },
  { id: "config", label: "Build and config", about: "Manifests, settings and containers" },
  { id: "docs", label: "Documentation", about: "Guides, notes and reports" },
  { id: "other", label: "Other", about: "Anything that fits nowhere else" },
  { id: "assets", label: "Images and binaries", about: "Icons, fonts, archives and media", offMap: true },
  { id: "generated", label: "Generated", about: "Lockfiles, large indexes and tool output", offMap: true },
  { id: "copies", label: "Backup copies", about: "Old versions kept beside the real files", offMap: true },
];
export const kindLabel = (kind: Kind) => KINDS.find((item) => item.id === kind)!.label;

const ASSET = /^(png|jpe?g|gif|svg|ico|icns|webp|avif|bmp|woff2?|ttf|otf|eot|mp[34]|wav|webm|mov|pdf|zip|gz|tar|7z|rar|exe|dll|so|dylib|msi|whl|pyc|jar|bin|docx?|xlsx?|pptx?)$/;
const CODE = /^(py|pyi|ipynb|java|kt|go|rs|rb|php|cs|c|h|cpp|hpp|swift|dart|scala|ex|exs|lua|sh|bash|ps1|bat|cmd|[cm]?[jt]s)$/;
const INTERFACE = /^(tsx|jsx|vue|svelte|css|scss|sass|less|html?)$/;
const CONFIG = /^(json|jsonc|ya?ml|toml|ini|cfg|conf|properties|mako|editorconfig|gitignore|dockerignore|npmrc)$/;

const isCopy = (path: string) => /\.([\w-]+[-_])?(backup|bak|orig|old|rej)(\.|$)/i.test(baseName(path)) || path.endsWith("~")
  || dirName(path).split("/").some((part) => /^\.?(backups?|bak)([_.-]|$)/i.test(part) || /[_.-](backup|bak)$/i.test(part));

/** Sorts one file by what it is for. `webRoots` are folders that hold components, so plain scripts there are interface code. */
export function kindOf(path: string, webRoots: readonly string[] = []): Kind {
  const name = baseName(path).toLowerCase();
  const folder = `/${dirName(path).toLowerCase()}/`;
  const extension = extensionOf(name) || name.replace(/^\./, "");
  if (isCopy(path)) return "copies";
  if (/^(package-lock\.json|.*\.lock|yarn\.lock|pnpm-lock\.yaml|go\.sum)$/.test(name) || /\.(min\.(js|css)|map|snap|g\.dart)$/.test(name) || /\/(gen|generated|__generated__)\//.test(folder)) return "generated";
  if (ASSET.test(extension)) return "assets";
  if (/\/(tests?|__tests__|spec|e2e)\//.test(folder) || /^(test_.*|.*_test|conftest)\.py$|\.(test|spec)\.[cm]?[jt]sx?$|_test\.go$/.test(name)) return "tests";
  if (/\/(migrations?|alembic|seeds?)\//.test(folder) || /^(sql|db|sqlite3?|csv|tsv|parquet|jsonl|prisma)$/.test(extension)) return "data";
  if (/^(md|mdx|rst|adoc|log)$/.test(extension) || (extension === "txt" && !/^(requirements|constraints)/.test(name)) || /^(license|changelog|authors|notice)$/.test(name)) return "docs";
  if (INTERFACE.test(extension)) return "ui";
  if (CONFIG.test(extension) || /dockerfile|^(makefile|procfile|requirements.*\.txt|constraints.*\.txt|\.env\..+)$|\.config\.[cm]?[jt]s$/.test(name)) return "config";
  if (CODE.test(extension)) return /^[cm]?[jt]s$/.test(extension) && webRoots.some((root) => path.startsWith(root)) ? "ui" : "app";
  return "other";
}

/** Nobody writes a settings file this big by hand, so it is an index or an export. */
const HAND_WRITTEN_LIMIT = 256 * 1024;

function findWebRoots(paths: string[]): string[] {
  const manifests = paths.filter((path) => baseName(path) === "package.json").map((path) => (dirName(path) ? `${dirName(path)}/` : ""));
  return manifests.filter((root) => paths.some((path) => path.startsWith(root) && /\.(tsx|jsx|vue|svelte)$/.test(path)));
}

export type CodeFile = {
  path: string;
  name: string;
  kind: Kind;
  size: number;
  /** Null until the server has read the file, and for binary files. */
  lines: number | null;
  functions: number;
  complexity: number | null;
  symbol: string;
  symbolLine: number;
  uses: string[];
  /** Live files that import this one. Backup copies don't count. */
  usedBy: string[];
  tests: string[];
  findings: number | null;
  severe: number;
};

export type Part = { name: string; files: number; lines: number; uses: string[]; usedBy: string[] };
export type Measure = { label: string; done: number; total: number; about: string };
export type Codebase = {
  files: CodeFile[];
  byPath: Map<string, CodeFile>;
  kinds: { id: Kind; label: string; about: string; offMap?: boolean; files: number; lines: number; size: number }[];
  /** Lines in the files people maintain: everything except generated files and backup copies. */
  liveLines: number;
  hotspots: CodeFile[];
  cycles: string[][];
  parts: Part[];
  measures: Measure[];
  surface: { routes: SurfaceRow[]; tables: SurfaceRow[]; tools: SurfaceRow[]; entryPoints: SurfaceRow[]; settings: (SurfaceRow & { needed: boolean })[] };
  notes: SurfaceRow[];
  duplicates: string[][];
};

export function buildCodebase(items: { path: string; name: string; kind: string; size?: number }[], profile?: Profile): Codebase {
  const entries = items.filter((item) => item.kind === "file");
  const webRoots = findWebRoots(entries.map((item) => item.path));
  const files: CodeFile[] = entries.map((item) => {
    const python = profile?.files[item.path]?.python;
    const kind = kindOf(item.path, webRoots);
    return {
      path: item.path, name: item.name, kind: kind === "config" && (item.size ?? 0) > HAND_WRITTEN_LIMIT ? "generated" : kind, size: item.size ?? 0,
      lines: profile?.files[item.path]?.lines ?? null,
      functions: python?.functions ?? 0, complexity: python ? python.complexity : null, symbol: python?.symbol ?? "", symbolLine: python?.line ?? 0,
      uses: [], usedBy: [], tests: [], findings: python ? 0 : null, severe: 0,
    };
  });
  const byPath = new Map(files.map((file) => [file.path, file]));
  const live = (path: string) => { const file = byPath.get(path); return file && file.kind !== "copies" ? file : null; };

  for (const [source, target] of profile?.imports ?? []) {
    const from = live(source), to = live(target);
    if (!from || !to) continue;
    from.uses.push(target);
    if (from.kind === "tests") to.tests.push(source); else to.usedBy.push(source);
  }
  for (const test of files) {
    const stem = test.kind === "tests" ? /^(?:test_(.+)|(.+)_test)\.py$/.exec(test.name) : null;
    if (!stem) continue;
    for (const file of files) if (file.kind === "app" && file.name === `${stem[1] ?? stem[2]}.py` && !file.tests.includes(test.path)) file.tests.push(test.path);
  }
  for (const finding of profile?.findings ?? []) {
    const file = byPath.get(finding.file);
    if (!file) continue;
    file.findings = (file.findings ?? 0) + 1;
    if (finding.severity === "high" || finding.severity === "critical") file.severe += 1;
  }

  const measured = files.filter((file) => file.kind === "app" && file.functions > 0);
  const maintained = (rows: SurfaceRow[]) => rows.filter((row) => ["app", "ui", "data", "config"].includes(byPath.get(row.file)?.kind ?? ""));
  return {
    files, byPath,
    kinds: KINDS.map((kind) => {
      const own = files.filter((file) => file.kind === kind.id);
      return { ...kind, files: own.length, lines: sum(own, (file) => file.lines ?? 0), size: sum(own, (file) => file.size) };
    }).filter((kind) => kind.files > 0),
    liveLines: sum(files.filter((file) => file.kind !== "copies" && file.kind !== "generated"), (file) => file.lines ?? 0),
    hotspots: measured.filter((file) => file.complexity! > 5).sort((a, b) => riskOrder(b) - riskOrder(a) || a.path.localeCompare(b.path)),
    cycles: findCycles(files.filter((file) => file.kind === "app")),
    parts: findParts(files),
    measures: profile ? measure(measured, profile) : [],
    surface: {
      routes: maintained(profile?.surface.routes ?? []), tables: maintained(profile?.surface.tables ?? []).filter((row) => byPath.get(row.file)!.kind === "app"),
      tools: maintained(profile?.surface.tools ?? []), entryPoints: maintained(profile?.surface.entry_points ?? []),
      settings: mergeSettings(profile, (path) => ["app", "ui", "data", "config"].includes(byPath.get(path)?.kind ?? "")),
    },
    notes: (profile?.notes ?? []).filter((note) => live(note.file)),
    duplicates: (profile?.duplicates ?? []).map((group) => group.filter((path) => { const file = live(path); return file && file.kind !== "assets" && file.kind !== "generated"; })).filter((group) => group.length > 1),
  };
}

const sum = <T,>(rows: T[], value: (row: T) => number) => rows.reduce((total, row) => total + value(row), 0);

/** A change is riskier in a file that is hard to follow and that many others rely on. */
const riskOrder = (file: CodeFile) => (file.complexity ?? 0) * (1 + file.usedBy.length);

function measure(files: CodeFile[], profile: Profile): Measure[] {
  const paths = new Set(files.map((file) => file.path));
  const facts = files.map((file) => profile.files[file.path].python!);
  const functions = sum(facts, (item) => item.functions);
  const named = sum(facts, (item) => item.public);
  const complex = profile.findings.filter((item) => item.rule === "high_complexity" && paths.has(item.file)).length;
  return [
    { label: "Simple functions", done: functions - complex, total: functions, about: "Complexity of 10 or less" },
    { label: "Files a test covers by name or import", done: files.filter((file) => file.tests.length).length, total: files.length, about: "Not the same as measured coverage" },
    { label: "Typed parameters", done: sum(facts, (item) => item.typed), total: named, about: "Public functions with every parameter typed" },
    { label: "Docstrings", done: sum(facts, (item) => item.documented), total: named, about: "Public functions that explain themselves" },
  ].filter((item) => item.total > 0);
}

function mergeSettings(profile: Profile | undefined, include: (path: string) => boolean) {
  const merged = new Map<string, SurfaceRow & { needed: boolean; places: Set<string> }>();
  for (const row of profile?.surface.settings ?? []) {
    if (!include(row.file)) continue;
    const known = merged.get(row.name);
    if (!known) merged.set(row.name, { name: row.name, detail: "", file: row.file, line: row.line, needed: !row.default, places: new Set([row.file]) });
    else { known.needed ||= !row.default; known.places.add(row.file); }
  }
  return [...merged.values()].sort((a, b) => a.name.localeCompare(b.name)).map(({ places, ...row }) => ({
    ...row, detail: [row.needed ? "No default" : "Has a default", places.size > 1 && `read in ${places.size} files`].filter(Boolean).join(", "),
  }));
}

/** Groups of files that import each other in a loop (Tarjan's strongly connected components). */
export function findCycles(files: { path: string; uses: string[] }[]): string[][] {
  const links = new Map(files.map((file) => [file.path, file.uses]));
  const order = new Map<string, number>(), low = new Map<string, number>();
  const stack: string[] = [], held = new Set<string>(), groups: string[][] = [];
  for (const start of links.keys()) {
    if (order.has(start)) continue;
    const work: [string, number][] = [[start, 0]];
    while (work.length) {
      const frame = work.at(-1)!;
      const [node, next] = frame;
      if (next === 0) { order.set(node, order.size); low.set(node, order.get(node)!); stack.push(node); held.add(node); }
      const target = links.get(node)![next];
      if (target !== undefined) {
        frame[1] += 1;
        if (!links.has(target)) continue;
        if (!order.has(target)) work.push([target, 0]);
        else if (held.has(target)) low.set(node, Math.min(low.get(node)!, order.get(target)!));
        continue;
      }
      work.pop();
      const parent = work.at(-1)?.[0];
      if (parent) low.set(parent, Math.min(low.get(parent)!, low.get(node)!));
      if (low.get(node) !== order.get(node)) continue;
      const group = stack.splice(stack.indexOf(node));
      for (const path of group) held.delete(path);
      if (group.length > 1) groups.push(group.sort());
    }
  }
  return groups.sort((a, b) => a.length - b.length);
}

/** The folder a file belongs to, two levels deep at most: `app/agents`, `apps/desktop`. */
export const partOf = (path: string) => dirName(path).split("/").slice(0, 2).join("/") || "Project root";

function findParts(files: CodeFile[]): Part[] {
  const code = files.filter((file) => file.kind === "app" || file.kind === "ui");
  const parts = new Map<string, Part>();
  for (const file of code) {
    const name = partOf(file.path);
    const part = parts.get(name) ?? { name, files: 0, lines: 0, uses: [], usedBy: [] };
    part.files += 1;
    part.lines += file.lines ?? 0;
    parts.set(name, part);
  }
  for (const file of code) for (const target of file.uses) {
    const from = partOf(file.path), to = partOf(target);
    if (from === to || !parts.has(to)) continue;
    if (!parts.get(from)!.uses.includes(to)) { parts.get(from)!.uses.push(to); parts.get(to)!.usedBy.push(from); }
  }
  return [...parts.values()].sort((a, b) => b.lines - a.lines || b.files - a.files);
}
