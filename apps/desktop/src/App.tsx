
import { useEffect, useState, type ReactNode } from "react";

import {
  restoreAuthSession,
  setSessionExpiredHandler,
  signIn,
  signOut,
  signUp,
  verifyMfaLogin,
  type AuthUser,
  type Registration,
  type LoginResult,
} from "./auth";

import { ActivityPage } from "./features/activity/ActivityPage";
import { AgentsPage } from "./features/agents/AgentsPage";
import { AuthScreen } from "./features/auth/AuthScreen";
import { ConversationsPage } from "./features/conversations/ConversationsPage";
import { MemoryPage } from "./features/memory/MemoryPage";
import { OverviewPage } from "./features/overview/OverviewPage";
import { PatchesPage } from "./features/patches/PatchesPage";
import { ProjectsPage } from "./features/projects/ProjectsPage";
import { FindingsPage } from "./features/quality/FindingsPage";
import { ReviewPage } from "./features/quality/ReviewPage";
import { TestsPage } from "./features/quality/TestsPage";
import { ArchitecturePage } from "./features/repository/ArchitecturePage";
import { DependenciesPage } from "./features/repository/DependenciesPage";
import { ExplorerPage } from "./features/repository/ExplorerPage";
import { ImpactPage } from "./features/repository/ImpactPage";
import { SettingsPage } from "./features/settings/SettingsPage";
import { WorkspacePage } from "./features/workspace/WorkspacePage";

import { navigate, useRoute, type Page } from "./lib/router";
import { RequireProject } from "./shell/Page";
import { Shell } from "./shell/Shell";
import { applyMotion, applyTheme, loadPreferences } from "./state/theme";
import { WorkspaceProvider } from "./state/WorkspaceProvider";
import { Mark } from "./ui/Logo";

// --------------------------------------------------
// SESSION TYPES
// --------------------------------------------------

type Session =
  | { status: "loading" }
  | { status: "signed-out"; notice: string }
  | { status: "signed-in"; user: AuthUser };

const signedOut = (notice = ""): Session => ({
  status: "signed-out",
  notice,
});

// --------------------------------------------------
// MAIN APPLICATION
// --------------------------------------------------

export default function App() {
  const [session, setSession] = useState<Session>({
    status: "loading",
  });

  // Initialize saved theme and motion preferences.
  useEffect(() => {
    const { theme, motion } = loadPreferences();

    const stopTheme = applyTheme(theme);
    const stopMotion = applyMotion(motion);

    return () => {
      stopTheme();
      stopMotion();
    };
  }, []);

  // Restore an existing authenticated session.
  useEffect(() => {
    let cancelled = false;

    void restoreAuthSession().then((user) => {
      if (!cancelled) {
        setSession(
          user
            ? { status: "signed-in", user }
            : signedOut(),
        );
      }
    });

    setSessionExpiredHandler(() => {
      setSession(
        signedOut("Your session ended. Sign in again to continue."),
      );
    });

    return () => {
      cancelled = true;
      setSessionExpiredHandler(null);
    };
  }, []);

  // --------------------------------------------------
  // NORMAL LOGIN + MFA CHALLENGE
  // --------------------------------------------------

  async function handleLogin(
    email: string,
    password: string,
  ): Promise<LoginResult> {
    const result = await signIn(email, password);

    if (result.kind === "signed-in") {
      setSession({
        status: "signed-in",
        user: result.user,
      });
    }

    // When MFA is required, keep the user signed out.
    // AuthScreen will collect the authenticator/recovery code.
    return result;
  }

  // --------------------------------------------------
  // MFA VERIFICATION
  // --------------------------------------------------

  async function handleMfaVerify(
    challengeToken: string,
    code: string,
  ): Promise<AuthUser> {
    const user = await verifyMfaLogin(
      challengeToken,
      code,
    );

    // Only establish the session after successful MFA.
    setSession({
      status: "signed-in",
      user,
    });

    return user;
  }

  // --------------------------------------------------
  // USER REGISTRATION
  // --------------------------------------------------

  async function handleRegister(
    details: Registration,
  ): Promise<void> {
    await signUp(details);

    try {
      const result = await handleLogin(
        details.email,
        details.password,
      );

      if (result.kind === "signed-in") {
        navigate("overview");
        return;
      }

      // Do not navigate into the workspace while MFA is pending.
      window.location.hash = "#/sign-in";

      setSession(
        signedOut(
          "Your account was created. Please sign in to complete authentication.",
        ),
      );
    } catch {
      window.location.hash = "#/sign-in";

      setSession(
        signedOut(
          "Your account was created. Sign in to continue.",
        ),
      );
    }
  }

  // --------------------------------------------------
  // LOGOUT
  // --------------------------------------------------

  async function handleSignOut(): Promise<void> {
    let notice = "";

    try {
      await signOut();
    } catch {
      notice =
        "Signed out here, but the server could not be reached to end the session.";
    }

    window.location.hash = "#/sign-in";

    setSession(signedOut(notice));
  }

  // --------------------------------------------------
  // APPLICATION RENDERING
  // --------------------------------------------------

  if (session.status === "loading") {
    return (
      <div className="boot" role="status">
        <Mark size={64} motion="busy" />
        <span>Restoring your session</span>
      </div>
    );
  }

  if (session.status === "signed-out") {
    return (
      <AuthScreen
        notice={session.notice}
        onLogin={handleLogin}
        onVerifyMfa={handleMfaVerify}
        onRegister={handleRegister}
      />
    );
  }

  return (
    <WorkspaceProvider
      key={session.user.id}
      user={session.user}
      onUserChange={(user) =>
        setSession({
          status: "signed-in",
          user,
        })
      }
      onSignOut={handleSignOut}
    >
      <Shell>
        <CurrentPage />
      </Shell>
    </WorkspaceProvider>
  );
}

// --------------------------------------------------
// PROJECT-PROTECTED PAGES
// --------------------------------------------------

const project = (page: ReactNode) => (
  <RequireProject>{page}</RequireProject>
);

// --------------------------------------------------
// APPLICATION PAGE REGISTRY
// --------------------------------------------------

const PAGE_VIEWS: Record<Page, ReactNode> = {
  overview: <OverviewPage />,
  projects: <ProjectsPage />,
  activity: <ActivityPage />,
  settings: <SettingsPage />,

  agents: <AgentsPage />,
  memory: <MemoryPage />,

  files: project(<ExplorerPage />),
  dependencies: project(<DependenciesPage />),
  impact: project(<ImpactPage />),
  architecture: project(<ArchitecturePage />),

  workspace: project(<WorkspacePage />),
  conversations: project(<ConversationsPage />),

  quality: project(<FindingsPage kind="quality" />),
  security: project(<FindingsPage kind="security" />),

  review: project(<ReviewPage />),
  tests: project(<TestsPage />),
  patches: project(<PatchesPage />),
};

// --------------------------------------------------
// CURRENT ROUTE
// --------------------------------------------------

function CurrentPage() {
  return PAGE_VIEWS[useRoute().page];
}
