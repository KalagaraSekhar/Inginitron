import type { ReactNode } from "react";
import { FolderUp, RotateCw } from "lucide-react";
import { fullTime, plural, relativeTime } from "../../lib/format";
import { navigate } from "../../lib/router";
import { useWorkspace } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { EmptyState, ErrorState, EvidenceMark, Skeleton } from "../../ui/feedback";

export function EmptyProject() {
  const { project } = useWorkspace();
  return <EmptyState icon={FolderUp} title="This project has no files yet" action={<Button variant="primary" onClick={() => navigate("projects", project?.id ?? "")}>Import a folder</Button>}>Import a folder first, then come back to this page.</EmptyState>;
}

type LoadedCheck<T> = { data?: T; at: number | null; loading: boolean; error: string; refresh: () => void };

/** Progress, errors, freshness and limits for one static check. */
export function CheckFrame<T extends { errors: string[] }>({ check, limits, children }: {
  check: LoadedCheck<T>; limits: string; children: (data: T) => ReactNode;
}) {
  const { tree } = useWorkspace();
  if (tree.data && !tree.data.items.length) return <EmptyProject />;
  if (check.error) return <ErrorState message={check.error} onRetry={check.refresh} />;
  if (!check.data) return <Skeleton rows={6} label="Reading the project's source" />;
  const unread = check.data.errors;
  return (
    <div className="check">
      <div className="check-bar">
        <EvidenceMark level="static" />
        {check.at !== null && <span className="muted" title={fullTime(check.at)}>Checked {relativeTime(check.at)}</span>}
        <Button size="sm" icon={RotateCw} busy={check.loading} onClick={check.refresh}>Check again</Button>
      </div>
      {children(check.data)}
      {unread.length > 0 && <details className="disclosure"><summary>{plural(unread.length, "file")} could not be read</summary><ul className="plain-list mono">{unread.map((item) => <li key={item}>{item}</li>)}</ul></details>}
      <p className="limits"><strong>Limits.</strong> {limits}</p>
    </div>
  );
}
