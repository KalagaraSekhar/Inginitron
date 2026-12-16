/**
 * Parsers for the plain-text reports produced by the backend's analysis tools.
 *
 * The API has no structured endpoint for these tools: a report reaches the
 * browser inside an agent reply. A model can reword it, so every parser is
 * strict about what it accepts and callers always keep the full reply visible.
 */
export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Finding = {
  severity: Severity;
  file: string;
  line: number;
  symbol: string;
  rule: string;
  message: string;
  confidence?: string;
  context?: string;
};
export type DependencyEdge = { source: string; line: number; target: string; kind: string };
export type ExternalImport = { source: string; line: number; target: string };
export type DependencyReport = { edges: DependencyEdge[]; external: ExternalImport[]; reportedEdges: number | null };
export type ImpactReport = { matched: string[]; direct: string[]; transitive: string[]; found: boolean };
export type TestMapping = { source: string; tests: string[] };
export type SandboxResult = { status: string; message: string };

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

const clean = (line: string) => line.replace(/[`*]{1,2}(?=\S)|(?<=\S)[`*]{1,2}/g, "").trim();
const linesOf = (text: string) => text.replace(/\r\n/g, "\n").split("\n").map(clean);

const FINDING = /^[-•]?\s*\[(CRITICAL|HIGH|MEDIUM|LOW|INFO)\]\s+(.+?):(\d+)\s+(.*?)\s*[—–]\s*([a-z][a-z0-9_]*)\s*(?:\(([^)]*)\))?:\s*(.+)$/i;

export function parseFindings(text: string): Finding[] {
  const findings: Finding[] = [];
  for (const line of linesOf(text)) {
    const match = FINDING.exec(line);
    if (!match) continue;
    const attributes = Object.fromEntries(
      (match[6] ?? "").split(";").map((pair) => pair.split("=").map((part) => part.trim())).filter((pair) => pair.length === 2),
    ) as Record<string, string>;
    findings.push({
      severity: match[1].toLowerCase() as Severity,
      file: match[2], line: Number(match[3]), symbol: match[4], rule: match[5], message: match[7],
      confidence: attributes.confidence, context: attributes.context,
    });
  }
  return findings;
}

const EDGE = /^[-•]?\s*(\S+?):(\d+)\s*(?:->|→)\s*(\S+)(?:\s+\(([\w-]+)\))?$/;

export function parseDependencies(text: string): DependencyReport {
  const edges: DependencyEdge[] = [];
  const external: ExternalImport[] = [];
  let reportedEdges: number | null = null;
  for (const line of linesOf(text)) {
    const count = /^[-•]?\s*Local dependency edges:\s*(\d+)/i.exec(line);
    if (count) reportedEdges = Number(count[1]);
    const match = EDGE.exec(line);
    if (!match) continue;
    const [, source, at, target, kind] = match;
    if (kind) edges.push({ source, line: Number(at), target, kind });
    else external.push({ source, line: Number(at), target });
  }
  return { edges, external, reportedEdges };
}

export function parseImpact(text: string): ImpactReport {
  const result: ImpactReport = { matched: [], direct: [], transitive: [], found: false };
  let bucket: string[] | null = null;
  for (const line of linesOf(text)) {
    const matched = /^[-•]?\s*Matched (?:files|symbols):\s*(.+)$/i.exec(line);
    if (matched) {
      result.found = true;
      bucket = null;
      if (matched[1].toLowerCase() !== "none") result.matched.push(...matched[1].split(",").map((item) => item.trim()));
    } else if (/^[-•]?\s*Directly affected:?$/i.test(line)) bucket = result.direct;
    else if (/^[-•]?\s*Transitively affected:?$/i.test(line)) bucket = result.transitive;
    else if (bucket && /^[-•]\s+\S/.test(line)) bucket.push(line.replace(/^[-•]\s+/, ""));
    else if (line) bucket = null;
  }
  return result;
}

export function parseTestMapping(text: string): TestMapping[] {
  const mappings: TestMapping[] = [];
  for (const line of linesOf(text)) {
    const match = /^[-•]\s*(\S+\.py):\s*(.+)$/.exec(line);
    if (!match) continue;
    const tests = /^no conventional/i.test(match[2])
      ? [] : match[2].split(",").map((item) => item.trim()).filter((item) => item.endsWith(".py"));
    if (tests.length || /^no conventional|matching stem/i.test(match[2])) mappings.push({ source: match[1], tests });
  }
  return mappings;
}

/** Reads a "Label: 12" counter from a report, or null when the reply omits it. */
export function readCount(text: string, label: string): number | null {
  const escaped = label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  for (const line of linesOf(text)) {
    const match = new RegExp(`^[-•]?\\s*${escaped}:\\s*(\\d+)\\b`, "i").exec(line);
    if (match) return Number(match[1]);
  }
  return null;
}

export function parseSandbox(text: string): SandboxResult | null {
  let status = "";
  let message = "";
  for (const line of linesOf(text)) {
    status ||= /^[-•]?\s*Sandbox status:\s*([A-Za-z_ ]+)$/i.exec(line)?.[1].trim().toLowerCase() ?? "";
    message ||= /^[-•]?\s*Message:\s*(.+)$/i.exec(line)?.[1] ?? "";
  }
  return status ? { status, message } : null;
}

export type PatchOutcome = "applied" | "rolled_back" | "critical" | "not_applied" | "unknown";

/** Classifies the approval endpoint's message. `responded` is false on network loss. */
export function classifyApproval(message: string, ok: boolean, responded: boolean, status?: number): PatchOutcome {
  if (/^CRITICAL\b|rollback failed|restoration failed/i.test(message)) return "critical";
  if (ok) return /^SUCCESS/i.test(message) ? "applied" : "unknown";
  if (!responded) return "unknown";
  if (/original restored/i.test(message)) return "rolled_back";
  if (/no changes applied/i.test(message) || (status !== undefined && status >= 400 && status < 500)) return "not_applied";
  return "unknown";
}
