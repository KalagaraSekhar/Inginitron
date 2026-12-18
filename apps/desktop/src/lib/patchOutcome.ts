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
