import { useState } from "react";
import { getConversation, type Conversation } from "../../api/conversations";
import { matchesAnalysis, type AnalysisKind } from "../../lib/analyses";
import { useResource } from "../../lib/useResource";
import { useWorkspace, type Run } from "../../state/workspace";

export type Analysis = {
  kind: AnalysisKind;
  history: Conversation[];
  selected: Conversation | null;
  select: (id: string) => void;
  run: Run | null;
  reply: string | null;
  ranAt: string | number | null;
  loading: boolean;
  error: string;
  reload: () => void;
  start: (target?: string) => void;
};

/** The newest saved result for one analysis, plus the request in flight if there is one. */
export function useAnalysis(kind: AnalysisKind): Analysis {
  const { conversations, runs, runAnalysis, project } = useWorkspace();
  const [chosenId, setChosenId] = useState<string | null>(null);

  const history = (conversations.data ?? []).filter((item) => matchesAnalysis(item.title, kind) && item.message_count > 0);
  const selected = history.find((item) => item.id === chosenId) ?? history[0] ?? null;
  const detail = useResource(
    project && selected && `analysis:${selected.id}`,
    () => getConversation(selected!.id, project!.id),
  );
  const run = runs.find((item) => item.kind === kind && item.projectId === project?.id) ?? null;
  const saved = detail.data?.messages.findLast((message) => message.role === "assistant") ?? null;
  // Shows a fresh reply while the saved copy is still loading.
  const fresh = run?.status === "completed" && (!selected || (selected.id === run.conversationId && !saved)) ? run : null;

  return {
    kind, history, selected, run,
    select: setChosenId,
    reply: fresh?.reply ?? saved?.content ?? null,
    ranAt: fresh?.finishedAt ?? saved?.created_at ?? null,
    loading: (conversations.loading && !conversations.data) || (detail.loading && !fresh),
    error: conversations.error || detail.error,
    reload: () => { conversations.reload(); detail.reload(); },
    start: (target) => { setChosenId(null); void runAnalysis(kind, target); },
  };
}
