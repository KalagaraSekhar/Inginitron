import { useEffect, useState } from "react";
import { cancelPatch, proposePatch } from "../api/patches";
import { errorMessage } from "../api/errors";
import { readStored, writeStored } from "../lib/storage";
import type { Patch, PatchLogEntry, ToastTone } from "./workspace";

const LOG_LIMIT = 50;

export function usePatches(
  userId: string,
  projectId: string | null,
  notify: (tone: ToastTone, text: string) => void,
) {
  const logKey = `inginitron-patch-log:${userId}`;

  const [patches, setPatches] = useState<Patch[]>([]);

  const [patchLog, setPatchLog] = useState<PatchLogEntry[]>(() => {
    const stored = readStored<PatchLogEntry[]>(logKey, []);
    return Array.isArray(stored) ? stored : [];
  });

  const [proposing, setProposing] = useState(false);

  const update = (id: string, change: Partial<Patch>) =>
    setPatches((current) =>
      current.map((patch) =>
        patch.id === id ? { ...patch, ...change } : patch,
      ),
    );

  function resolve(
    patch: Patch,
    status: Patch["status"],
    message: string,
  ) {
    const change = {
      status,
      message,
      resolvedAt: Date.now(),
    };

    update(patch.id, change);

    setPatchLog((current) => {
      const {
        id,
        projectId: owner,
        filePath,
        issue,
        createdAt,
        expiresAt,
      } = patch;

      const next = [
        {
          id,
          projectId: owner,
          filePath,
          issue,
          createdAt,
          expiresAt,
          ...change,
        },
        ...current.filter((item) => item.id !== id),
      ].slice(0, LOG_LIMIT);

      writeStored(logKey, next);
      return next;
    });
  }

  // Expire proposals when their review window closes.
  const nextExpiry = Math.min(
    ...patches
      .filter((patch) => patch.status === "waiting")
      .map((patch) => patch.expiresAt),
  );

  useEffect(() => {
    if (!Number.isFinite(nextExpiry)) return;

    const timer = setTimeout(() => {
      setPatches((current) =>
        current.map((patch) =>
          patch.status === "waiting" &&
          patch.expiresAt <= Date.now()
            ? {
                ...patch,
                status: "expired",
                resolvedAt: Date.now(),
                message:
                  "The proposal review window closed. No files were changed.",
              }
            : patch,
        ),
      );
    }, Math.max(0, nextExpiry - Date.now()) + 50);

    return () => clearTimeout(timer);
  }, [nextExpiry]);

  // Generate and store a proposal without applying it.
  async function propose(
    filePath: string,
    issue: string,
  ): Promise<Patch> {
    if (!projectId) {
      throw new Error("Select a project before proposing a patch.");
    }

    setProposing(true);

    const sessionId = crypto.randomUUID();
    const requestedAt = Date.now();

    try {
      const result = await proposePatch({
        filePath,
        issue,
        sessionId,
        projectId,
      });

      const patch: Patch = {
        id: result.proposal_id,
        projectId,
        sessionId,
        filePath: result.file_path,
        issue,
        diff: result.diff,
        createdAt: Math.max(requestedAt, Date.now() - 1000),
        expiresAt:
          Date.now() + result.expires_in_seconds * 1000 - 2000,
        status: "waiting",
        approvedAt: null,
        resolvedAt: null,
        message:
          "Proposal generated successfully. Apply the changes manually in your local editor.",
      };

      setPatches((current) => [patch, ...current]);

      return patch;
    } finally {
      setProposing(false);
    }
  }

  // Reject a proposal without modifying project files.
  const scopeOf = (patch: Patch) => ({
    proposalId: patch.id,
    sessionId: patch.sessionId,
    projectId: patch.projectId,
  });

  async function reject(id: string) {
    const patch = patches.find((item) => item.id === id);

    if (!patch || patch.status !== "waiting") return;

    update(id, { status: "rejecting" });

    try {
      await cancelPatch(scopeOf(patch));

      resolve(
        patch,
        "rejected",
        "Proposal rejected. No project files were changed.",
      );
    } catch (error) {
      update(id, { status: "waiting" });

      notify(
        "error",
        errorMessage(error, "The proposal could not be rejected."),
      );
    }
  }

  return {
    patches,
    patchLog,
    proposing,
    propose,
    reject,
  };
}