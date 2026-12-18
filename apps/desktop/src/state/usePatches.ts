import axios from "axios";
import { useEffect, useState } from "react";
import { approvePatch, cancelPatch, proposePatch } from "../api/patches";
import { errorMessage, serverResponded } from "../api/errors";
import { classifyApproval, type PatchOutcome } from "../lib/patchOutcome";
import { currentPage } from "../lib/router";
import { readStored, writeStored } from "../lib/storage";
import type { Patch, PatchLogEntry, ToastTone } from "./workspace";

const LOG_LIMIT = 50;

const OUTCOME_TOASTS: Record<PatchOutcome, [ToastTone, string]> = {
  applied: ["success", "applied. Sandbox tests passed."],
  rolled_back: ["error", "was rolled back. The original file was restored."],
  critical: ["error", "could not be restored automatically. Manual recovery is needed."],
  not_applied: ["error", "was not applied."],
  unknown: ["error", "has an unknown outcome. Check the file before trying again."],
};

export function usePatches(userId: string, projectId: string | null, notify: (tone: ToastTone, text: string) => void, onApplied: () => void) {
  const logKey = `inginitron-patch-log:${userId}`;
  const [patches, setPatches] = useState<Patch[]>([]);
  const [patchLog, setPatchLog] = useState<PatchLogEntry[]>(() => {
    const stored = readStored<PatchLogEntry[]>(logKey, []);
    return Array.isArray(stored) ? stored : [];
  });
  const [proposing, setProposing] = useState(false);

  const update = (id: string, change: Partial<Patch>) =>
    setPatches((current) => current.map((patch) => (patch.id === id ? { ...patch, ...change } : patch)));

  function resolve(patch: Patch, status: Patch["status"], message: string) {
    const change = { status, message, resolvedAt: Date.now() };
    update(patch.id, change);
    setPatchLog((current) => {
      const { id, projectId: owner, filePath, issue, createdAt, expiresAt } = patch;
      const next = [{ id, projectId: owner, filePath, issue, createdAt, expiresAt, ...change }, ...current.filter((item) => item.id !== id)]
        .slice(0, LOG_LIMIT);
      writeStored(logKey, next);
      return next;
    });
  }

  // The server refuses a proposal after its time limit, so stop offering it.
  const nextExpiry = Math.min(...patches.filter((patch) => patch.status === "waiting").map((patch) => patch.expiresAt));
  useEffect(() => {
    if (!Number.isFinite(nextExpiry)) return;
    const timer = setTimeout(() => {
      setPatches((current) => current.map((patch) =>
        patch.status === "waiting" && patch.expiresAt <= Date.now()
          ? { ...patch, status: "expired", resolvedAt: Date.now(), message: "The approval window closed. No files were changed." }
          : patch));
    }, Math.max(0, nextExpiry - Date.now()) + 50);
    return () => clearTimeout(timer);
  }, [nextExpiry]);

  async function propose(filePath: string, issue: string): Promise<Patch> {
    if (!projectId) throw new Error("Select a project before proposing a patch.");
    setProposing(true);
    const sessionId = crypto.randomUUID();
    const requestedAt = Date.now();
    try {
      const result = await proposePatch({ filePath, issue, sessionId, projectId });
      const patch: Patch = {
        id: result.proposal_id, projectId, sessionId, filePath: result.file_path, issue, diff: result.diff,
        createdAt: Math.max(requestedAt, Date.now() - 1000),
        expiresAt: Date.now() + result.expires_in_seconds * 1000 - 2000,
        status: "waiting", approvedAt: null, resolvedAt: null, message: "",
      };
      setPatches((current) => [patch, ...current]);
      return patch;
    } finally {
      setProposing(false);
    }
  }

  const scopeOf = (patch: Patch) => ({ proposalId: patch.id, sessionId: patch.sessionId, projectId: patch.projectId });

  /** Only called from the confirmation dialog. The server consumes a proposal on its first approval. */
  async function approve(id: string) {
    const patch = patches.find((item) => item.id === id);
    if (!patch || patch.status !== "waiting") return;
    update(id, { status: "applying", approvedAt: Date.now() });
    let outcome: PatchOutcome;
    let message: string;
    try {
      message = await approvePatch(scopeOf(patch));
      outcome = classifyApproval(message, true, true);
    } catch (error) {
      message = errorMessage(error, "The approval request failed.");
      outcome = classifyApproval(message, false, serverResponded(error), axios.isAxiosError(error) ? error.response?.status : undefined);
    }
    resolve(patch, outcome, message);
    if (outcome === "applied" || outcome === "unknown") onApplied();
    // Patch review already shows the full outcome.
    if (currentPage() !== "patches") {
      const [tone, text] = OUTCOME_TOASTS[outcome];
      notify(tone, `Patch for ${patch.filePath} ${text}`);
    }
  }

  async function reject(id: string) {
    const patch = patches.find((item) => item.id === id);
    if (!patch || patch.status !== "waiting") return;
    update(id, { status: "rejecting" });
    try {
      await cancelPatch(scopeOf(patch));
      resolve(patch, "rejected", "Rejected by you. No files were changed.");
    } catch (error) {
      update(id, { status: "waiting" });
      notify("error", errorMessage(error, "The proposal could not be rejected."));
    }
  }

  return { patches, patchLog, proposing, propose, approve, reject };
}
