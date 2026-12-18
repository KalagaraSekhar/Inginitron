import { useEffect, useEffectEvent } from "react";
import type { CheckKind } from "../../api/analysis";
import { useWorkspace, type Check } from "../../state/workspace";

/** Runs a static check the first time something needs it, then reuses the result. */
export function useCheck<K extends CheckKind>(kind: K, enabled = true): Check<K> & { refresh: () => void } {
  const { project, checks, runCheck, tree } = useWorkspace();
  const check = checks(kind);
  const hasFiles = Boolean(tree.data?.items.length);
  const needed = enabled && hasFiles && !check.data && !check.loading && !check.error;
  const start = useEffectEvent(() => void runCheck(kind));
  useEffect(() => { if (needed) start(); }, [needed, project?.id]);
  // Without a file list there is nothing to check, so its failure is this check's failure.
  const listError = check.data ? "" : tree.error;
  return {
    ...check,
    error: check.error || listError,
    refresh: () => { if (listError) tree.reload(); else void runCheck(kind); },
  };
}
