import { useState, type ReactNode } from "react";
import { Archive, CircleCheck, Copy, KeyRound, ListTodo, RefreshCcw, ShieldAlert, type LucideIcon } from "lucide-react";
import type { Codebase, Kind, Profile, SurfaceRow } from "../../lib/codebase";
import { plural } from "../../lib/format";
import { href } from "../../lib/router";
import { Section } from "../../shell/Page";
import { Button, Tabs, type TabItem } from "../../ui/controls";
import { useAskAbout } from "./useAskAbout";

const listed = (names: string[]) => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);
const STACK: { id: Profile["stack"][number]["kind"]; label: string }[] = [{ id: "framework", label: "Built with" }, { id: "data", label: "Data" }, { id: "ai", label: "AI" }, { id: "tooling", label: "Tooling" }];

/** The project in a sentence, then the technologies its manifests declare. */
export function ProjectSummary({ code, profile }: { code: Codebase; profile: Profile }) {
  const frameworks = profile.stack.filter((item) => item.kind === "framework").map((item) => item.name);
  const copies = code.kinds.find((kind) => kind.id === "copies");
  const facts = [
    `${code.liveLines.toLocaleString()} lines`,
    code.surface.routes.length && plural(code.surface.routes.length, "API endpoint"),
    code.surface.tables.length && plural(code.surface.tables.length, "database table"),
    code.kinds.some((kind) => kind.id === "tests") && plural(code.kinds.find((kind) => kind.id === "tests")!.files, "test file"),
  ].filter((item): item is string => Boolean(item));
  return (
    <div className="summary">
      <p className="summary-lead">{frameworks.length ? `A ${listed(frameworks)} project` : "A project"} with {listed(facts)}.{copies && copies.lines > 0 && <> Backup copies add another {copies.lines.toLocaleString()} lines.</>}</p>
      {profile.stack.length > 0 && (
        <dl className="stack-list">{STACK.map((group) => {
          const items = profile.stack.filter((item) => item.kind === group.id);
          return items.length > 0 && <div key={group.id}><dt>{group.label}</dt><dd>{items.map((item) => <a key={item.name} href={href("files", item.file)} title={`Declared in ${item.file}`}>{item.name}</a>)}</dd></div>;
        })}</dl>
      )}
    </div>
  );
}

export function Hotspots({ code }: { code: Codebase }) {
  const ask = useAskAbout();
  const rows = code.hotspots.slice(0, 8);
  return (
    <Section title="Riskiest files to change" aside={<a href={href("impact")}>Check a change</a>}>
      {rows.length ? (
        <>
          <div className="table-scroll"><table className="table risk-table">
            <thead><tr><th>File</th><th>Complexity</th><th>Used by</th><th>Tests</th><th><span className="sr-only">Action</span></th></tr></thead>
            <tbody>{rows.map((file) => (
              <tr key={file.path}>
                <td><a className="mono" href={href("files", file.path)}>{file.path}</a><small>{file.symbol} at line {file.symbolLine}</small></td>
                <td className="tabular">{file.complexity}</td>
                <td className="tabular">{file.usedBy.length}</td>
                <td className="tabular">{file.tests.length || <span className="tone-warning tone-text">None</span>}</td>
                <td><Button size="sm" variant="ghost" aria-label={`Ask how to simplify ${file.path}`} onClick={() => ask(file.path, `How could \`${file.symbol}\` in \`${file.path}\` be made simpler and safer to change? Its estimated complexity is ${file.complexity}.`)}>Ask</Button></td>
              </tr>
            ))}</tbody>
          </table></div>
          <p className="limits">Ranked by the most complex function in a file, multiplied by how many files rely on it. Python only.</p>
        </>
      ) : <p className="muted">No Python file stands out for complexity.</p>}
    </Section>
  );
}

export function Health({ code }: { code: Codebase }) {
  if (!code.measures.length) return null;
  return (
    <Section title="Code health" aside={<a href={href("quality")}>All quality findings</a>}>
      <ul className="measures">{code.measures.map((item) => {
        const share = item.done / item.total;
        // Rounding must not turn "almost all" into "all".
        const percent = share > 0.99 && share < 1 ? 99 : share > 0 && share < 0.01 ? 1 : Math.round(share * 100);
        return (
          <li key={item.label}>
            <span><strong>{item.label}</strong><small>{item.about}</small></span>
            <span className="measure-value"><b>{percent}%</b><small>{item.done.toLocaleString()} of {item.total.toLocaleString()}</small></span>
            <i aria-hidden><b style={{ width: `${share * 100}%` }} /></i>
          </li>
        );
      })}</ul>
    </Section>
  );
}

type Issue = { id: string; icon: LucideIcon; title: string; detail: string; rows: { key: string; label: string; file: string; note?: string }[]; more?: { label: string; to: string } };

function findIssues(code: Codebase, profile: Profile): Issue[] {
  const issues: Issue[] = [];
  const row = (item: SurfaceRow, label: string) => ({ key: `${item.file}:${item.line}:${item.name}`, label, file: item.file, note: `${item.file}:${item.line}` });
  const severe = profile.findings.filter((item) => (item.severity === "high" || item.severity === "critical") && !(["copies", "tests"] as (Kind | undefined)[]).includes(code.byPath.get(item.file)?.kind));
  if (severe.length) issues.push({ id: "severe", icon: ShieldAlert, title: `${plural(severe.length, "high-severity finding")} in live code`, detail: "Pattern matches to check by hand. They aren't proof of a flaw.", rows: severe.map((item) => ({ key: `${item.file}:${item.line}:${item.rule}`, label: item.rule.replaceAll("_", " "), file: item.file, note: `${item.file}:${item.line}` })), more: { label: "Open security analysis", to: href("security") } });
  if (code.cycles.length) issues.push({ id: "cycles", icon: RefreshCcw, title: plural(code.cycles.length, "import loop"), detail: "These files import each other, so none can change or load alone.", rows: code.cycles.flatMap((group, index) => group.map((path) => ({ key: `${index}:${path}`, label: path, file: path, note: code.cycles.length > 1 ? `Loop ${index + 1}` : undefined }))), more: { label: "Open dependencies", to: href("dependencies") } });
  const missing = code.surface.settings.filter((item) => !profile.documented_settings.includes(item.name));
  if (missing.length) issues.push({ id: "settings", icon: KeyRound, title: `${plural(missing.length, "setting")} not written down`, detail: profile.has_settings_template ? "The code reads them, but the .env example file doesn't list them." : "The code reads them, but there is no .env.example to tell people what to set.", rows: missing.map((item) => row(item, item.name)) });
  if (code.duplicates.length) issues.push({ id: "duplicates", icon: Copy, title: plural(code.duplicates.length, "set of identical files", "sets of identical files"), detail: "Editing one copy leaves the others behind.", rows: code.duplicates.flatMap((group, index) => group.map((path) => ({ key: `${index}:${path}`, label: path, file: path, note: `Set ${index + 1}` }))) });
  const copies = code.files.filter((file) => file.kind === "copies");
  if (copies.length) issues.push({ id: "copies", icon: Archive, title: plural(copies.length, "backup copy", "backup copies"), detail: "Old versions beside live files make searches and AI answers noisier. INGINITRON never deletes them.", rows: [...copies].sort((a, b) => (b.lines ?? 0) - (a.lines ?? 0)).map((file) => ({ key: file.path, label: file.path, file: file.path, note: file.lines === null ? undefined : plural(file.lines, "line") })) });
  if (code.notes.length) issues.push({ id: "notes", icon: ListTodo, title: `${plural(code.notes.length, "note")} left in the code`, detail: "TODO, FIXME, HACK and XXX comments.", rows: code.notes.map((item) => row(item, `${item.name} ${item.detail}`.trim())) });
  return issues;
}

const ISSUE_ROWS = 40;
export function Issues({ code, profile }: { code: Codebase; profile: Profile }) {
  const issues = findIssues(code, profile);
  return (
    <Section title="Worth sorting out">
      {!issues.length ? <p className="all-clear"><CircleCheck size={17} aria-hidden />Nothing stood out in the structure of this project.</p> : (
        <div className="issues">{issues.map((issue) => (
          <details key={issue.id}>
            <summary><issue.icon size={17} aria-hidden /><span><strong>{issue.title}</strong><small>{issue.detail}</small></span></summary>
            <ul>{issue.rows.slice(0, ISSUE_ROWS).map((item) => <li key={item.key}><a className="mono" href={href("files", item.file)}>{item.label}</a>{item.note && <small>{item.note}</small>}</li>)}</ul>
            {(issue.rows.length > ISSUE_ROWS || issue.more) && <p>{issue.rows.length > ISSUE_ROWS && <span className="muted">{issue.rows.length - ISSUE_ROWS} more not shown. </span>}{issue.more && <a href={issue.more.to}>{issue.more.label}</a>}</p>}
          </details>
        ))}</div>
      )}
    </Section>
  );
}

type SurfaceTab = "parts" | "routes" | "tables" | "settings" | "tools" | "entry";

/** What the project is made of and what it offers to the outside. */
export function Surface({ code }: { code: Codebase }) {
  const { routes, tables, settings, tools, entryPoints } = code.surface;
  const tabs: TabItem<SurfaceTab>[] = [
    { id: "parts" as const, label: "Parts", count: code.parts.length }, { id: "routes" as const, label: "API endpoints", count: routes.length }, { id: "tables" as const, label: "Database tables", count: tables.length },
    { id: "settings" as const, label: "Settings", count: settings.length }, { id: "tools" as const, label: "Agent tools", count: tools.length }, { id: "entry" as const, label: "Ways to run it", count: entryPoints.length },
  ].filter((tab) => tab.count > 0);
  const [chosen, setChosen] = useState<SurfaceTab>("parts");
  const tab = tabs.some((item) => item.id === chosen) ? chosen : tabs[0]?.id;
  if (!tab) return null;
  const limits: Partial<Record<SurfaceTab, string>> = {
    parts: "Folders up to two levels deep. Links between parts come from Python imports.",
    routes: "Read from FastAPI and Flask decorators. A prefix added where a router is mounted isn't included.",
    settings: "Names only. INGINITRON doesn't read the values or open .env files.",
  };
  return (
    <Section title="Inside the project">
      <Tabs label="Inside the project" value={tab} onChange={setChosen} items={tabs} panelId="surface-panel" />
      <div id="surface-panel" role="tabpanel" className="surface-panel" key={tab}>
        {tab === "parts" ? <Parts code={code} /> : tab === "routes" ? <Rows rows={routes} head={["Method", "Address"]} lead={(row) => <span className="method" data-method={row.detail}>{row.detail}</span>} />
          : tab === "tables" ? <Rows rows={tables} head={["Columns", "Table"]} lead={(row) => row.detail} />
          : tab === "settings" ? <Rows rows={settings} head={["If it isn't set", "Name"]} lead={(row) => row.detail} />
          : tab === "tools" ? <Rows rows={tools} head={["What it does", "Tool"]} lead={(row) => row.detail || "No description"} />
          : <Rows rows={entryPoints} head={["What it does", "Start with"]} lead={(row) => row.detail} />}
      </div>
      {limits[tab] && <p className="limits">{limits[tab]}</p>}
    </Section>
  );
}

function Rows<T extends SurfaceRow>({ rows, head, lead }: { rows: T[]; head: [string, string]; lead: (row: T) => ReactNode }) {
  return (
    <div className="table-scroll table-tall" tabIndex={0} role="region" aria-label={head[1]}><table className="table surface-table">
      <thead><tr><th>{head[1]}</th><th>{head[0]}</th><th>Defined in</th></tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}><td className="mono">{row.name}</td><td>{lead(row)}</td><td className="mono"><a href={href("files", row.file)}>{row.file}:{row.line}</a></td></tr>)}</tbody>
    </table></div>
  );
}

function Parts({ code }: { code: Codebase }) {
  const most = Math.max(1, ...code.parts.map((part) => part.lines));
  return (
    <div className="table-scroll table-tall" tabIndex={0} role="region" aria-label="Parts of the project"><table className="table surface-table parts-table">
      <thead><tr><th>Part</th><th>Files</th><th>Lines</th><th>Relies on</th><th>Relied on by</th></tr></thead>
      <tbody>{code.parts.map((part) => (
        <tr key={part.name}>
          <td className="mono">{part.name}</td><td className="tabular">{part.files}</td>
          <td className="part-lines"><span className="tabular">{part.lines.toLocaleString()}</span><i aria-hidden><b style={{ width: `${(part.lines / most) * 100}%` }} /></i></td>
          <td className="mono">{part.uses.join(", ") || <span className="muted">Nothing</span>}</td><td className="mono">{part.usedBy.join(", ") || <span className="muted">Nothing</span>}</td>
        </tr>
      ))}</tbody>
    </table></div>
  );
}
