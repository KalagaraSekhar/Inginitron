
import { useMemo, useState } from "react";
import { RotateCcw, X } from "lucide-react";
import { parseUnifiedDiff } from "../../lib/diff";
import { extensionOf } from "../../lib/format";
import { useWorkspace, type Patch } from "../../state/workspace";
import { CopyButton, DiffView } from "../../ui/code";
import { Button, Segmented } from "../../ui/controls";
import { ConfirmDialog, Notice, Status } from "../../ui/feedback";
import { PATCH_STATUS } from "./status";

export function PatchReview({ patch }: { patch: Patch }) {
  const { preferences, setPreference, reject, setPatchDraft } = useWorkspace();
  const [confirmingReject, setConfirmingReject] = useState(false);

  const { added, removed } = useMemo(
    () => parseUnifiedDiff(patch.diff),
    [patch.diff],
  );

  const status = PATCH_STATUS[patch.status];
  const waiting = patch.status === "waiting";

  return (
    <article className="review">
      <header className="review-head">
        <div>
          <h2 className="mono">{patch.filePath}</h2>
          <p>{patch.issue}</p>
        </div>
        <Status tone={status.tone} pulse={status.pulse}>
          {status.label}
        </Status>
      </header>

     <Notice title="Manual application only">
        INGINITRON generated this patch proposal without modifying your
        project. Review the suggested changes and apply them yourself
        in your local code editor.
      </Notice>

      <div className="review-bar">
        <span className="diffstat">
          <b className="add">+{added}</b>{" "}
          <b className="remove">−{removed}</b> in 1 file
        </span>

        <span className="push" />

        <Segmented
          label="Diff layout"
          value={preferences.diffView}
          onChange={(view) => setPreference("diffView", view)}
          items={[
            { id: "unified", label: "Unified" },
            { id: "split", label: "Split" },
          ]}
        />

        <CopyButton text={patch.diff} label="Copy patch diff" />
      </div>

      <DiffView
        diff={patch.diff}
        language={extensionOf(patch.filePath)}
        view={preferences.diffView}
      />

      <section
        className="panel"
        style={{ padding: 20, marginTop: 20 }}
      >
        <h3>Apply this patch manually</h3>

        <p>
          Follow these instructions to apply the proposed changes
          safely in your local project.
        </p>

        <ol className="steps">
          <li>
            Open your project in VS Code or your preferred editor.
          </li>
          <li>
            Navigate to the file:
            <p>
              <code>{patch.filePath}</code>
            </p>
          </li>
          <li>
            Create a backup of the original file before editing.
          </li>
          <li>
            Review the proposed diff displayed above.
          </li>
          <li>
            Make the corresponding changes in the original file.
          </li>
          <li>
            Save the file and inspect the final changes.
          </li>
          <li>
            Run the relevant tests and verification commands
            before committing your changes.
          </li>
        </ol>

        <div style={{ marginTop: 16 }}>
          <CopyButton text={patch.diff} label="Copy complete patch diff" />
        </div>

        <p className="fine" style={{ marginTop: 16 }}>
          Important: This is an AI-generated proposal. Generating
          and validating the diff does not establish that the
          resulting code works. Verify the changes independently.
        </p>
      </section>

      {waiting && (
        <footer className="review-decide">
          <Button
            icon={X}
            onClick={() => setConfirmingReject(true)}
          >
            Reject proposal
          </Button>
        </footer>
      )}

      {(patch.status === "expired" ||
        patch.status === "not_applied" ||
        patch.status === "rolled_back") && (
        <footer className="review-decide">
          <Button
            icon={RotateCcw}
            onClick={() =>
              setPatchDraft({
                filePath: patch.filePath,
                issue: patch.issue,
              })
            }
          >
            Copy details to the form
          </Button>
        </footer>
      )}

      {confirmingReject && waiting && (
        <ConfirmDialog
          title="Reject this proposal?"
          confirmLabel="Reject proposal"
          danger
          onClose={() => setConfirmingReject(false)}
          onConfirm={async () => {
            setConfirmingReject(false);
            await reject(patch.id);
          }}
        >
          The proposal will be discarded. No project files will
          be modified. You can generate another proposal later.
        </ConfirmDialog>
      )}
    </article>
  );
}
