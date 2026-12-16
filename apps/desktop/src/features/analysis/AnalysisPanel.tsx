import type { ReactNode } from "react";
import { Play, RotateCw, ScanSearch } from "lucide-react";
import { ANALYSES, displayTitle } from "../../lib/analyses";
import { Markdown } from "../../lib/Markdown";
import { fullTime, relativeTime } from "../../lib/format";
import { Button, Select } from "../../ui/controls";
import { CopyButton } from "../../ui/code";
import { Elapsed, EmptyState, ErrorState, EvidenceMark, Notice, Skeleton, type Evidence } from "../../ui/feedback";
import { Mark } from "../../ui/Mark";
import type { Analysis } from "./useAnalysis";

/**
 * Frame shared by every agent-run analysis: run control, progress, history, and
 * the full reply. `children` renders what could be parsed, or null if nothing could.
 */
export function AnalysisPanel({ analysis, intro, limits, evidence = "static", controls, children }: {
  analysis: Analysis; intro: string; limits: string; evidence?: Evidence; controls?: ReactNode; children?: (reply: string) => ReactNode;
}) {
  const { title, tool } = ANALYSES[analysis.kind];
  const { run, reply, history, selected, ranAt, loading, error } = analysis;
  const running = run?.status === "running";
  const parsed = reply !== null && children ? children(reply) : null;

  return (
    <div className="analysis">
      <div className="analysis-bar">
        {controls ?? (
          <Button variant={reply ? "secondary" : "primary"} icon={reply ? RotateCw : Play} busy={running} onClick={() => analysis.start()}>
            {running ? "Running" : reply ? "Run again" : `Run ${title.toLowerCase()}`}
          </Button>
        )}
        {reply !== null && ranAt !== null && <span className="muted" title={fullTime(ranAt)}>Ran {relativeTime(ranAt)}</span>}
        {history.length > 1 && selected && (
          <Select aria-label="Earlier results" value={selected.id} onChange={(event) => analysis.select(event.target.value)}>
            {history.map((item) => <option key={item.id} value={item.id}>{displayTitle(item.title)}, {fullTime(item.updated_at)}</option>)}
          </Select>
        )}
        {reply !== null && <span className="push"><EvidenceMark level={evidence} /></span>}
      </div>

      {running && run && (
        <div className="analysis-running" role="status">
          <Mark size={22} active />
          <div><strong>{run.label} is running</strong><p>The agent was asked to call <code>{tool}</code>. <Elapsed since={run.startedAt} /> elapsed. You can leave this page.</p></div>
        </div>
      )}
      {run?.status === "failed" && <Notice tone="danger" title={`${run.label} failed`}>{run.error}</Notice>}
      {error && <ErrorState message={error} onRetry={analysis.reload} />}

      {loading && reply === null && !error ? <Skeleton rows={5} /> : reply === null ? (
        !running && !error && <EmptyState icon={ScanSearch} title={`No ${title.toLowerCase()} yet`}>{intro}</EmptyState>
      ) : (
        <>
          {parsed}
          {children && !parsed && (
            <Notice tone="warning" title="This reply doesn't contain the tool's report format">
              The agent may have reworded the report or not called <code>{tool}</code>. Read the full reply below, or run it again.
            </Notice>
          )}
          <details className="reply" open={!parsed}>
            <summary>Full agent reply</summary>
            <div className="reply-body"><CopyButton text={reply} label="Copy reply" /><Markdown text={reply} /></div>
          </details>
          <p className="limits"><strong>Limits.</strong> {limits}</p>
        </>
      )}
    </div>
  );
}
