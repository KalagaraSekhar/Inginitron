import { useState } from "react";
import { ChevronRight, GitPullRequestDraft, MessageSquare } from "lucide-react";
import { plural } from "../../lib/format";
import { SEVERITIES, type Finding, type Severity } from "../../lib/reports";
import { href, navigate } from "../../lib/router";
import { ruleLabel, RULES } from "../../lib/rules";
import { useWorkspace } from "../../state/workspace";
import { Button, SearchInput, Select } from "../../ui/controls";
import { Badge, type Tone } from "../../ui/feedback";

const TONES: Record<Severity, Tone> = { critical: "danger", high: "danger", medium: "warning", low: "understand", info: "neutral" };
const NAMES: Record<Severity, string> = { critical: "Critical", high: "High", medium: "Medium", low: "Low", info: "Info" };

export function FindingsTable({ findings, filesAnalyzed }: { findings: Finding[]; filesAnalyzed: number | null }) {
  const [severity, setSeverity] = useState<Severity | "">("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const counts = SEVERITIES.map((name) => ({ name, count: findings.filter((item) => item.severity === name).length })).filter((item) => item.count);
  const needle = query.trim().toLowerCase();
  const visible = findings.filter((item) => (!severity || item.severity === severity) && (!needle || `${item.file} ${item.symbol} ${item.rule} ${item.message}`.toLowerCase().includes(needle)))
    .toSorted((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity) || a.file.localeCompare(b.file) || a.line - b.line);

  return (
    <div className="findings">
      <div className="severity-summary">
        <div className="severity-bar" aria-hidden="true">{counts.map((item) => <span key={item.name} className={`tone-${TONES[item.name]}`} style={{ flexGrow: item.count }} />)}</div>
        <p>{counts.map((item) => `${item.count} ${NAMES[item.name].toLowerCase()}`).join(", ")}{filesAnalyzed !== null && ` across ${plural(filesAnalyzed, "Python file")}`}.</p>
      </div>
      <div className="toolbar">
        <SearchInput label="Filter by file, symbol or rule" value={query} onChange={setQuery} />
        <Select aria-label="Severity" value={severity} onChange={(event) => setSeverity(event.target.value as Severity | "")}><option value="">All severities</option>{counts.map((item) => <option key={item.name} value={item.name}>{NAMES[item.name]}</option>)}</Select>
      </div>
      <ul className="finding-list">
        {visible.map((finding, index) => {
          const key = `${finding.file}:${finding.line}:${finding.rule}:${index}`;
          return <FindingRow key={key} finding={finding} open={open === key} onToggle={() => setOpen(open === key ? null : key)} />;
        })}
        {!visible.length && <li className="muted list-empty">No finding matches these filters.</li>}
      </ul>
    </div>
  );
}

function FindingRow({ finding, open, onToggle }: { finding: Finding; open: boolean; onToggle: () => void }) {
  const { setDraft, openConversation, setPatchDraft } = useWorkspace();
  const place = `${finding.file}:${finding.line}`;
  return (
    <li className={open ? "open" : undefined}>
      <button type="button" aria-expanded={open} onClick={onToggle}>
        <ChevronRight className={open ? "chevron open" : "chevron"} size={14} aria-hidden />
        <Badge tone={TONES[finding.severity]}>{NAMES[finding.severity]}</Badge>
        <span className="finding-rule">{ruleLabel(finding.rule)}</span>
        <span className="truncate mono">{place}</span>
        <span className="truncate mono muted finding-symbol">{finding.symbol}</span>
      </button>
      {open && (
        <div className="finding-detail">
          <p>{finding.message}</p>
          <dl className="facts">
            <div><dt>Location</dt><dd className="mono"><a href={href("repository", "files", finding.file)}>{finding.file}</a>, line {finding.line}</dd></div>
            {finding.context && <div><dt>Found in</dt><dd>{finding.context.replace(/_/g, " ")}</dd></div>}
            {finding.confidence && <div><dt>Confidence</dt><dd>{finding.confidence.replace(/_/g, " ")}</dd></div>}
            {RULES[finding.rule] && <div><dt>General advice</dt><dd>{RULES[finding.rule].advice}</dd></div>}
          </dl>
          <div className="memory-actions">
            <Button size="sm" icon={MessageSquare} onClick={() => { openConversation(null); setDraft({ text: `A static check reported "${finding.message}" at ${place} (${finding.symbol}). Inspect the source, say whether this is a real problem, and suggest a fix if it is.`, files: [finding.file] }); navigate("workspace"); }}>Ask the agent</Button>
            <Button size="sm" icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: finding.file, issue: `${ruleLabel(finding.rule)} at line ${finding.line}${finding.symbol ? ` in ${finding.symbol}` : ""}: ${finding.message}` }); navigate("patches"); }}>Propose a patch</Button>
          </div>
        </div>
      )}
    </li>
  );
}
