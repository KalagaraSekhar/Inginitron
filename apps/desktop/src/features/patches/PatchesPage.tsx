import { useState, type FormEvent } from "react";
import { GitPullRequest, WandSparkles } from "lucide-react";
import { errorMessage } from "../../api/errors";
import { fullTime, relativeTime } from "../../lib/format";
import { href, navigate, useRoute } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, Field, Input, Textarea } from "../../ui/controls";
import { Elapsed, EmptyState, Notice, Status } from "../../ui/feedback";
import { PatchReview } from "./PatchReview";
import { PATCH_STATUS } from "./status";

export function PatchesPage() {
  const { patches, patchLog, project } = useWorkspace();
  const selectedId = useRoute().parts[0];
  const mine = patches.filter((patch) => patch.projectId === project?.id);
  const live = new Set(mine.map((patch) => patch.id));
  const earlier = patchLog.filter((entry) => entry.projectId === project?.id && !live.has(entry.id));
  const selected = mine.find((patch) => patch.id === selectedId) ?? mine.find((patch) => patch.status === "waiting") ?? mine[0] ?? null;

  return (
    <Page wide title="Patch review" description="Generate and review code changes, then apply approved changes manually in your own editor.">
      <div className="patches">
        <div className="patches-side">
          <ProposeForm key={project?.id} />
          {mine.length > 0 && (
            <Section title="This session">
              <ul className="rows">{mine.map((patch) => (
                <li key={patch.id}><a href={href("patches", patch.id)} aria-current={patch.id === selected?.id || undefined}>
                  <span className="truncate mono">{patch.filePath}</span>
                  <span className="row-meta"><Status tone={PATCH_STATUS[patch.status].tone} pulse={PATCH_STATUS[patch.status].pulse}>{PATCH_STATUS[patch.status].label}</Status><span>{relativeTime(patch.createdAt)}</span></span>
                </a></li>
              ))}</ul>
            </Section>
          )}
          {earlier.length > 0 && (
            <Section title="Earlier decisions">
              <ul className="log">{earlier.slice(0, 12).map((entry) => (
                <li key={entry.id}><details>
                  <summary><span className="truncate mono">{entry.filePath}</span><Status tone={PATCH_STATUS[entry.status].tone}>{PATCH_STATUS[entry.status].label}</Status></summary>
                  <p>{entry.issue}</p><pre>{entry.message}</pre><small className="muted">{fullTime(entry.resolvedAt ?? entry.createdAt)}</small>
                </details></li>
              ))}</ul>
              <p className="fine">Recorded in this browser. The API keeps no patch history.</p>
            </Section>
          )}
        </div>
        <div className="patches-main">
          {selected ? <PatchReview key={selected.id} patch={selected} /> : (
            <EmptyState icon={GitPullRequest} title="No proposal to review. Generate a patch to inspect a suggested change.">
              Proposals appear here as a diff. Nothing in the project changes until you approve one.
            </EmptyState>
          )}
        </div>
      </div>
    </Page>
  );
}

function ProposeForm() {
  const { patchDraft, setPatchDraft, propose, proposing, tree } = useWorkspace();
  const [error, setError] = useState("");
  const [startedAt, setStartedAt] = useState(0);
  const files = tree.data?.items.filter((item) => item.kind === "file") ?? [];
  const path = patchDraft.filePath.trim();
  const unknown = Boolean(path) && tree.data !== undefined && !tree.data.truncated && !files.some((item) => item.path === path);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setStartedAt(Date.now());
    try {
      const patch = await propose(path, patchDraft.issue.trim());
      navigate("patches", patch.id);
      tree.reload();
    } catch (caught) {
      setError(errorMessage(caught, "The proposal could not be generated."));
    }
  }

  return (
    <form className="form panel" onSubmit={(event) => void submit(event)}>
      <Field label="File" error={unknown ? "No file with this path in the project." : undefined}>
        {(ids) => <Input {...ids} className="mono" required list="patch-files" maxLength={500} placeholder="app/example.py" autoComplete="off" spellCheck={false} disabled={proposing} value={patchDraft.filePath} onChange={(event) => setPatchDraft({ ...patchDraft, filePath: event.target.value })} />}
      </Field>
      <datalist id="patch-files">{files.slice(0, 1000).map((item) => <option key={item.path} value={item.path} />)}</datalist>
      <Field label="What is wrong, and what should happen instead">
        {(ids) => <Textarea {...ids} required rows={4} maxLength={4000} disabled={proposing} value={patchDraft.issue} onChange={(event) => setPatchDraft({ ...patchDraft, issue: event.target.value })} />}
      </Field>
      {error && <Notice tone="danger" title="No proposal was created">{error}</Notice>}
      <Button type="submit" variant="primary" icon={WandSparkles} busy={proposing} disabled={!path || !patchDraft.issue.trim() || unknown}>{proposing ? <>Generating, <Elapsed since={startedAt} /></> : "Generate proposal"}</Button>
    </form>
  );
}
