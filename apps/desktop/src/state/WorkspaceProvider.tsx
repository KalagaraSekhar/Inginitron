import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { checkHealth, type AuthUser } from "../auth";
import { ProjectFilesContext } from "../lib/fileLinks";
import { readStored, writeStored } from "../lib/storage";
import { ToastRegion } from "../ui/feedback";
import { useAgentRuns } from "./useAgentRuns";
import { useChecks } from "./useChecks";
import { usePatches } from "./usePatches";
import { useProjects } from "./useProjects";
import { applyMotion, applyTheme, loadPreferences, PREFERENCES_KEY } from "./theme";
import { WorkspaceContext, type Draft, type PatchDraft, type Preferences, type Toast, type ToastTone } from "./workspace";

const EMPTY_DRAFT: Draft = { text: "", files: [], attachments: [] };
const HEALTH_INTERVAL_MS = 30_000;

type Props = { user: AuthUser; onUserChange: (user: AuthUser) => void; onSignOut: () => Promise<void>; children: ReactNode };

export function WorkspaceProvider({ user, onUserChange, onSignOut, children }: Props) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const dismissToast = useCallback((id: string) => setToasts((current) => current.filter((toast) => toast.id !== id)), []);
  const notify = useCallback((tone: ToastTone, text: string) => {
    setToasts((current) => [...current.slice(-3), { id: crypto.randomUUID(), tone, text }]);
  }, []);

  const projectState = useProjects(user.id, notify);
  const projectId = projectState.project?.id ?? null;
  const agentState = useAgentRuns(user.id, projectId, notify);
  const { clearChecks, ...checkState } = useChecks(user.id, projectId, notify);
  const patchState = usePatches(user.id, projectId, notify, clearChecks);

  // Drafts belong to a project, so switching project never leaks file references.
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [patchDrafts, setPatchDrafts] = useState<Record<string, PatchDraft>>({});
  const draftKey = projectId ?? "none";
  const setDraft = (change: Partial<Draft>) =>
    setDrafts((current) => ({ ...current, [draftKey]: { ...(current[draftKey] ?? EMPTY_DRAFT), ...change } }));

  const instructionsKey = `inginitron-instructions:${user.id}`;
  const [allInstructions, setAllInstructions] = useState<Record<string, string>>(() => readStored(instructionsKey, {}));
  const setInstructions = (text: string) => {
    if (!projectId) return;
    const next = { ...allInstructions, [projectId]: text };
    setAllInstructions(next);
    writeStored(instructionsKey, next);
  };

  const [preferences, setPreferences] = useState<Preferences>(loadPreferences);
  const setPreference: <K extends keyof Preferences>(key: K, value: Preferences[K]) => void = (key, value) => {
    const next = { ...preferences, [key]: value };
    setPreferences(next);
    writeStored(PREFERENCES_KEY, next);
  };
  useEffect(() => applyTheme(preferences.theme), [preferences.theme]);
  useEffect(() => applyMotion(preferences.motion), [preferences.motion]);

  const [online, setOnline] = useState<boolean | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const check = () => void checkHealth(controller.signal).then((ok) => { if (!controller.signal.aborted) setOnline(ok); });
    check();
    const timer = setInterval(check, HEALTH_INTERVAL_MS);
    return () => { controller.abort(); clearInterval(timer); };
  }, []);

  const checkConnection = useCallback(async () => {
    setOnline(null);
    setOnline(await checkHealth());
  }, []);

  const tree = projectState.tree.data;
  const projectFiles = useMemo(() => new Set(tree?.items.filter((item) => item.kind === "file").map((item) => item.path)), [tree]);

  return (
    <WorkspaceContext value={{
      user, setUser: onUserChange, signOut: onSignOut,
      ...projectState, ...agentState, ...checkState, ...patchState,
      draft: drafts[draftKey] ?? EMPTY_DRAFT, setDraft,
      patchDraft: patchDrafts[draftKey] ?? { filePath: "", issue: "" },
      setPatchDraft: (draft) => setPatchDrafts((current) => ({ ...current, [draftKey]: draft })),
      instructions: (projectId && allInstructions[projectId]) || "", setInstructions,
      preferences, setPreference, online, checkConnection, notify,
    }}>
      <ProjectFilesContext value={projectFiles}>{children}</ProjectFilesContext>
      <ToastRegion toasts={toasts} onDismiss={dismissToast} />
    </WorkspaceContext>
  );
}
