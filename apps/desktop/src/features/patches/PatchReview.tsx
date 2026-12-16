import { useEffect, useMemo, useState } from "react";
import { Check, RotateCcw, X } from "lucide-react";
import { parseUnifiedDiff } from "../../lib/diff";
import { baseName, duration, extensionOf, fullTime } from "../../lib/format";
import { useWorkspace, type Patch } from "../../state/workspace";
import { CopyButton, DiffView } from "../../ui/code";
import { Button, Segmented } from "../../ui/controls";
import { ConfirmDialog, Elapsed, EvidenceMark, Notice, Status } from "../../ui/feedback";
import { Mark } from "../../ui/Mark";
import { PATCH_STATUS } from "./status";

export function PatchReview({ patch }: { patch: Patch }) {
  const { preferences, setPreference, approve, reject, setPatchDraft } = useWorkspace();
  const [confirming, setConfirming] = useState<"approve" | "reject" | null>(null);
  const { added, removed } = useMemo(() => parseUnifiedDiff(patch.diff), [patch.diff]);
  const status = PATCH_STATUS[patch.status];
  const waiting = patch.status === "waiting";
  const backup = `${baseName(patch.filePath)}.devpilot.bak`;

  return (
    <article className="review">
      <header className="review-head">
        <div><h2 className="mono">{patch.filePath}</h2><p>{patch.issue}</p></div>
        <Status tone={status.tone} pulse={status.pulse}>{status.label}</Status>
      </header>
      <Outcome patch={patch} backup={backup} />
      <div className="review-bar">
        <span className="diffstat"><b className="add">+{added}</b> <b className="remove">−{removed}</b> in 1 file</span>
        <EvidenceMark level={patch.status === "applied" ? "verified" : "agent"} label={patch.status === "applied" ? undefined : "AI proposal, not tested"} />
        <span className="push" />
        <Segmented label="Diff layout" value={preferences.diffView} onChange={(view) => setPreference("diffView", view)} items={[{ id: "unified", label: "Unified" }, { id: "split", label: "Split" }]} />
        <CopyButton text={patch.diff} label="Copy diff" />
      </div>
      <DiffView diff={patch.diff} language={extensionOf(patch.filePath)} view={preferences.diffView} />
      {waiting && (
        <footer className="review-decide">
          <Countdown expiresAt={patch.expiresAt} />
          <Button icon={X} onClick={() => setConfirming("reject")}>Reject</Button>
          <Button variant="primary" icon={Check} onClick={() => setConfirming("approve")}>Approve and apply</Button>
        </footer>
      )}
      {(patch.status === "expired" || patch.status === "not_applied" || patch.status === "rolled_back") && (
        <footer className="review-decide"><Button icon={RotateCcw} onClick={() => setPatchDraft({ filePath: patch.filePath, issue: patch.issue })}>Copy details to the form</Button></footer>
      )}
      {confirming === "approve" && waiting && (
        <ConfirmDialog title="Apply this patch?" confirmLabel="Apply patch" onClose={() => setConfirming(null)} onConfirm={async () => { setConfirming(null); await approve(patch.id); }}>
          <p>This changes <code>{patch.filePath}</code> in the project's workspace on the server.</p>
          <ol className="steps"><li>The original is saved as <code>{backup}</code>.</li><li>The change is written and the test suite runs in the sandbox.</li><li>If the tests don't pass, the original file is restored.</li></ol>
        </ConfirmDialog>
      )}
      {confirming === "reject" && waiting && (
        <ConfirmDialog title="Reject this proposal?" confirmLabel="Reject proposal" danger onClose={() => setConfirming(null)} onConfirm={async () => { setConfirming(null); await reject(patch.id); }}>
          The proposal is discarded and no files change. You can generate another one.
        </ConfirmDialog>
      )}
    </article>
  );
}

function Countdown({ expiresAt }: { expiresAt: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const left = expiresAt - now;
  return <span className={`push tabular ${left < 60_000 ? "over" : "muted"}`}>Approval window closes in {duration(left)}</span>;
}

function Outcome({ patch, backup }: { patch: Patch; backup: string }) {
  const resolved = patch.resolvedAt ? fullTime(patch.resolvedAt) : "";
  const log = patch.message.length > 160 || patch.message.includes("\n");
  const message = log ? <details className="outcome-log"><summary>Server output</summary><pre>{patch.message}</pre></details> : <p>{patch.message}</p>;
  const facts = (tests: string, backupText: string, rollback: string) => (
    <dl className="facts facts-inline"><div><dt>Sandbox tests</dt><dd>{tests}</dd></div><div><dt>Backup</dt><dd>{backupText}</dd></div><div><dt>Rollback</dt><dd>{rollback}</dd></div></dl>
  );
  switch (patch.status) {
    case "applying":
      return <div className="analysis-running" role="status"><Mark size={22} active /><div><strong>Applying the patch and running the tests</strong><p><Elapsed since={patch.approvedAt ?? patch.createdAt} /> elapsed. Keep this window open to see the result.</p></div></div>;
    case "applied":
      return <Notice tone="success" title={`Applied ${resolved}`}>{facts("Passed", `${backup}, kept beside the file`, "Not needed")}<p>While that backup exists the server refuses another patch to this file. Remove or rename it on the server first.</p></Notice>;
    case "rolled_back": {
      const sandbox = /did not pass:\s*([\w -]+);/i.exec(patch.message)?.[1];
      return <Notice tone="danger" title="Rolled back: the original file was restored">{facts(sandbox ? `Did not pass (${sandbox})` : "Did not finish", `${backup}, kept beside the file`, "Completed by the server")}{message}<p>Resolve the backup on the server before proposing another patch to this file.</p></Notice>;
    }
    case "critical":
      return <Notice tone="danger" title="The server could not restore this file">{facts("Did not pass", `Restore the file from ${backup}`, "Failed")}{message}</Notice>;
    case "not_applied":
      return <Notice tone="danger" title="The server refused this patch">{message}</Notice>;
    case "unknown":
      return <Notice tone="warning" title="The outcome isn't known">{message}<p>The patch may or may not have been applied. Check the file on the server before trying again.</p></Notice>;
    case "rejected":
    case "expired":
      return <Notice>{patch.message}</Notice>;
    default:
      return null;
  }
}
