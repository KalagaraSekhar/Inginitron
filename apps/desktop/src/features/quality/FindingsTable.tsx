import { useState } from "react";
import { ChevronRight, GitPullRequestDraft, MessageSquare } from "lucide-react";
import { plural } from "../../lib/format";
import { SEVERITIES, type Finding, type Severity } from "../../api/analysis";
import { href, navigate } from "../../lib/router";
import { ruleLabel, RULES } from "../../lib/rules";
import { useWorkspace } from "../../state/workspace";
import { Button, SearchInput, Select } from "../../ui/controls";
import { Badge, type Tone } from "../../ui/feedback";

const TONES: Record<Severity, Tone> = { critical: "danger", high: "danger", medium: "warning", low: "understand", info: "neutral" };
const NAMES: Record<Severity, string> = { critical: "Critical", high: "High", medium: "Medium", low: "Low", info: "Info" };

const words = (value: string) => { const text = value.replace(/_/g, " "); return text[0].toUpperCase() + text.slice(1); };
const EVIDENCE: Record<string, string> = { ast: "Matched in the parsed code", text_pattern: "Matched as text", parsed_string_literal: "Matched inside a string" };

export function FindingsTable({ findings, filesAnalyzed }: { findings: Finding[]; filesAnalyzed: number }) {
  const [severity, setSeverity] = useState<Severity | "">("");
  const [rule, setRule] = useState("");
  const [context, setContext] = useState("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const counts = SEVERITIES.map((name) => ({ name, count: findings.filter((item) => item.severity === name).length })).filter((item) => item.count);
  const needle = query.trim().toLowerCase();
  const rules = [...new Set(findings.map((item) => item.rule))].sort((a, b) => ruleLabel(a).localeCompare(ruleLabel(b)));
  const contexts = [...new Set(findings.flatMap((item) => item.context ?? []))].sort();
  const visible = findings.filter((item) => (!severity || item.severity === severity) && (!rule || item.rule === rule) && (!context || item.context === context) && (!needle || `${item.file} ${item.symbol} ${item.rule} ${item.message}`.toLowerCase().includes(needle)))
    .toSorted((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity) || a.file.localeCompare(b.file) || a.line - b.line);

  return (
    <div className="findings">
      <div className="severity-summary">
        <div className="severity-bar" aria-hidden="true">{counts.map((item) => <span key={item.name} className={`tone-${TONES[item.name]}`} style={{ flexGrow: item.count }} />)}</div>
        <p>{counts.map((item) => `${item.count} ${NAMES[item.name].toLowerCase()}`).join(", ")} across {plural(filesAnalyzed, "Python file")}.</p>
      </div>
      <div className="toolbar">
        <SearchInput label="Filter by file, symbol or text" value={query} onChange={setQuery} />
        <Select aria-label="Severity" value={severity} onChange={(event) => setSeverity(event.target.value as Severity | "")}><option value="">All severities</option>{counts.map((item) => <option key={item.name} value={item.name}>{NAMES[item.name]}</option>)}</Select>
        <Select aria-label="Rule" value={rule} onChange={(event) => setRule(event.target.value)}><option value="">All rules</option>{rules.map((item) => <option key={item} value={item}>{ruleLabel(item)}</option>)}</Select>
        {contexts.length > 1 && <Select aria-label="Category" value={context} onChange={(event) => setContext(event.target.value)}><option value="">All code</option>{contexts.map((item) => <option key={item} value={item}>{words(item)}</option>)}</Select>}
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
            <div><dt>Location</dt><dd className="mono"><a href={href("files", finding.file)}>{finding.file}</a>, line {finding.line}</dd></div>
            {finding.context && <div><dt>Found in</dt><dd>{words(finding.context)}</dd></div>}
            {finding.evidence && <div><dt>Evidence</dt><dd>{EVIDENCE[finding.evidence] ?? words(finding.evidence)}{finding.user_input === "possible_user_input_hint" && ". A variable name suggests user input may reach it."}</dd></div>}
            {finding.confidence && <div><dt>Confidence</dt><dd>{words(finding.confidence)}</dd></div>}
            {RULES[finding.rule] && <div><dt>Investigate</dt><dd>{RULES[finding.rule].advice}</dd></div>}
          </dl>
          <div className="actions">
            <Button size="sm" icon={MessageSquare} onClick={() => { openConversation(null); setDraft({ text: `A static check reported "${finding.message}" at ${place} (${finding.symbol}). Inspect the source, say whether this is a real problem, and suggest a fix if it is.`, files: [finding.file] }); navigate("workspace"); }}>Ask the agent</Button>
            <Button size="sm" icon={GitPullRequestDraft} onClick={() => { setPatchDraft({ filePath: finding.file, issue: `${ruleLabel(finding.rule)} at line ${finding.line}${finding.symbol ? ` in ${finding.symbol}` : ""}: ${finding.message}` }); navigate("patches"); }}>Propose a patch</Button>
          </div>
        </div>
      )}
    </li>
  );
}
