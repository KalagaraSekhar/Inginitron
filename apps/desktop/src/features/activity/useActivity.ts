import { useMemo } from "react";
import { listMemories } from "../../api/memories";
import { buildActivity } from "../../lib/activity";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../state/workspace";

export function useActivity() {
  const { project, conversations, patchLog, testLog } = useWorkspace();
  const memories = useResource(project && `activity-memories:${project.id}`, () => listMemories({ projectId: project!.id, limit: 50 }));
  const events = useMemo(
    () => buildActivity({ project, conversations: conversations.data ?? [], memories: memories.data ?? [], patchLog, testLog }),
    [project, conversations.data, memories.data, patchLog, testLog],
  );
  return {
    events, memories,
    loading: (conversations.loading && !conversations.data) || (memories.loading && !memories.data),
    error: conversations.error || memories.error,
    reload: () => { conversations.reload(); memories.reload(); },
  };
}
