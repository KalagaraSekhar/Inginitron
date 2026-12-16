import { useEffect, useState } from "react";
import { AuthScreen } from "./AuthScreen";
import { restoreAuthSession, setSessionExpiredHandler, signIn, signOut, signUp, type AuthUser } from "./auth";
import { useRoute, type Page } from "./lib/router";
import { Shell } from "./shell/Shell";
import { RequireProject } from "./shell/Page";
import { applyTheme, loadPreferences } from "./state/theme";
import { WorkspaceProvider } from "./state/WorkspaceProvider";
import { Mark } from "./ui/Mark";
import { ActivityPage } from "./features/activity/ActivityPage";
import { AgentsPage } from "./features/agents/AgentsPage";
import { ConversationsPage } from "./features/conversations/ConversationsPage";
import { MemoryPage } from "./features/memory/MemoryPage";
import { OverviewPage } from "./features/overview/OverviewPage";
import { PatchesPage } from "./features/patches/PatchesPage";
import { ProjectsPage } from "./features/projects/ProjectsPage";
import { QualityPage } from "./features/quality/QualityPage";
import { RepositoryPage } from "./features/repository/RepositoryPage";
import { SettingsPage } from "./features/settings/SettingsPage";
import { WorkspacePage } from "./features/workspace/WorkspacePage";

type Session = { status: "loading" } | { status: "signed-out"; notice: string } | { status: "signed-in"; user: AuthUser };

const SIGNED_OUT: Session = { status: "signed-out", notice: "" };
const NEEDS_PROJECT = new Set<Page>(["repository", "workspace", "conversations", "quality", "patches"]);

export default function App() {
  const [session, setSession] = useState<Session>({ status: "loading" });

  useEffect(() => applyTheme(loadPreferences().theme), []);

  useEffect(() => {
    let cancelled = false;
    void restoreAuthSession().then((user) => {
      if (!cancelled) setSession(user ? { status: "signed-in", user } : SIGNED_OUT);
    });
    setSessionExpiredHandler(() => setSession({ status: "signed-out", notice: "Your session ended. Sign in again to continue." }));
    return () => { cancelled = true; setSessionExpiredHandler(null); };
  }, []);

  async function handleLogin(email: string, password: string) {
    const user = await signIn(email, password);
    setSession({ status: "signed-in", user });
    return user;
  }

  async function handleRegister(email: string, password: string) {
    await signUp(email, password);
    return handleLogin(email, password);
  }

  async function handleSignOut() {
    let notice = "";
    try {
      await signOut();
    } catch {
      notice = "Signed out here, but the server could not be reached to end the session.";
    }
    setSession({ status: "signed-out", notice });
  }

  if (session.status === "loading") {
    return <div className="boot" role="status"><Mark size={44} active /><span>Restoring your session</span></div>;
  }
  if (session.status === "signed-out") {
    return <AuthScreen notice={session.notice} onLogin={handleLogin} onRegister={handleRegister} />;
  }
  return (
    <WorkspaceProvider key={session.user.id} user={session.user} onSignOut={handleSignOut}>
      <Shell><CurrentPage /></Shell>
    </WorkspaceProvider>
  );
}

const PAGE_COMPONENTS: Record<Page, () => React.ReactNode> = {
  overview: OverviewPage, projects: ProjectsPage, repository: RepositoryPage, memory: MemoryPage, workspace: WorkspacePage,
  conversations: ConversationsPage, agents: AgentsPage, quality: QualityPage, patches: PatchesPage, activity: ActivityPage, settings: SettingsPage,
};

function CurrentPage() {
  const { page } = useRoute();
  const Component = PAGE_COMPONENTS[page];
  return NEEDS_PROJECT.has(page) ? <RequireProject><Component /></RequireProject> : <Component />;
}
