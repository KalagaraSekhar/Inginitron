import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight, ChevronsUpDown, Folder, FolderPlus, GitPullRequestArrow, LogOut, Menu as MenuIcon, MoonStar, PanelLeftClose, PanelLeftOpen, Search, Settings2, Sun, UserRound, X } from "lucide-react";
import { accountName } from "../lib/identity";
import { href, navigate, useRoute } from "../lib/router";
import { useWorkspace } from "../state/workspace";
import { Avatar } from "../ui/Avatar";
import { Logo, Mark } from "../ui/Logo";
import { IconButton, Menu } from "../ui/controls";
import { Status } from "../ui/feedback";
import { CommandPalette } from "./CommandPalette";
import { groupOf, NAV_GROUPS, pageLabel, type NavEntry } from "./navigation";
import { PageBoundary } from "./PageBoundary";

export function Shell({ children }: { children: ReactNode }) {
  const { preferences, setPreference } = useWorkspace();
  const { page } = useRoute();
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const collapsed = preferences.sidebarCollapsed;

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette((open) => !open);
      } else if (event.key === "Escape") setDrawer(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => { document.title = `${pageLabel(page)} – INGINITRON`; }, [page]);

  return (
    <div className={`shell${collapsed ? " shell-collapsed" : ""}${drawer ? " shell-drawer" : ""}`}>
      <a className="skip-link" href="#main" onClick={(event) => { event.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
      <aside className="sidebar" id="sidebar">
        <div className="sidebar-head">
          <a className="home-link" href={href("overview")} aria-label="INGINITRON overview" onClick={() => setDrawer(false)}>
            {collapsed && !drawer ? <Mark size={28} /> : <Logo height={27} />}
          </a>
          <IconButton className="drawer-close" icon={X} label="Close navigation" onClick={() => setDrawer(false)} />
        </div>
        <nav aria-label="Main">
          {NAV_GROUPS.map((group) => (
            <div className={`nav-group${group.phase ? ` phase-${group.phase}` : ""}`} key={group.label} role="group" aria-label={group.label}>
              <p className="nav-label" aria-hidden="true">{group.label}</p>
              {group.items.map((entry) => <NavLink key={entry.label} entry={entry} onNavigate={() => setDrawer(false)} />)}
            </div>
          ))}
        </nav>
        <AccountMenu onNavigate={() => setDrawer(false)} />
      </aside>
      {drawer && <button type="button" className="scrim" aria-label="Close navigation" onClick={() => setDrawer(false)} />}

      <div className="stage">
        <header className="topbar">
          <IconButton className="only-narrow" icon={MenuIcon} label="Open navigation" aria-expanded={drawer} aria-controls="sidebar" onClick={() => setDrawer(true)} />
          <IconButton className="only-wide" icon={collapsed ? PanelLeftOpen : PanelLeftClose} label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} aria-controls="sidebar"
            onClick={() => setPreference("sidebarCollapsed", !collapsed)} />
          <ProjectSwitcher />
          <Breadcrumbs />
          <div className="topbar-actions">
            <RunningRequests />
            <PendingPatches />
            <button type="button" className="palette-button" onClick={() => setPalette(true)} aria-label="Search or run a command"><Search size={15} aria-hidden /><span>Search</span><kbd>Ctrl K</kbd></button>
          </div>
        </header>
        <ConnectionBanner />
        <main id="main" tabIndex={-1} key={page}><PageBoundary>{children}</PageBoundary></main>
      </div>
      {palette && <CommandPalette onClose={() => setPalette(false)} />}
    </div>
  );
}

function NavLink({ entry, onNavigate }: { entry: NavEntry; onNavigate: () => void }) {
  const { patches, runs, project } = useWorkspace();
  const { page, parts } = useRoute();
  const inProfile = page === "settings" && parts[0] === "profile";
  const active = page === entry.page && (page !== "settings" || inProfile === (entry.part === "profile"));
  const count = entry.page === "patches" ? patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id).length
    : entry.page === "agents" ? runs.filter((run) => run.status === "running").length : 0;
  return (
    <a className="nav-link" href={entry.part ? href(entry.page, entry.part) : href(entry.page)} aria-current={active ? "page" : undefined} data-tip={entry.label} onClick={onNavigate}>
      <entry.icon size={16} strokeWidth={1.75} aria-hidden />
      <span>{entry.label}</span>
      {count > 0 && <span className="count" aria-label={entry.page === "patches" ? `${count} waiting for approval` : `${count} running`}>{count}</span>}
    </a>
  );
}

function ProjectSwitcher() {
  const { projects, project, selectProject, projectsLoading } = useWorkspace();
  return (
    <Menu className="project-switcher" label={project ? `Project: ${project.name}. Switch project` : "Choose a project"}
      trigger={<><Folder size={15} aria-hidden /><span className="truncate">{project?.name ?? (projectsLoading ? "Loading…" : "No project")}</span><ChevronsUpDown size={13} aria-hidden /></>}
      items={projects.map((item) => ({ label: item.name, icon: Folder, active: item.id === project?.id, onSelect: () => selectProject(item.id) }))}
      footer={[{ label: "Add or manage projects", icon: FolderPlus, onSelect: () => navigate("projects") }]} />
  );
}

function Breadcrumbs() {
  const { page, parts } = useRoute();
  const { projects } = useWorkspace();
  const group = groupOf(page);
  const child = page === "projects" ? projects.find((item) => item.id === parts[0])?.name : undefined;
  const label = page === "settings" && parts[0] === "profile" ? "Profile" : pageLabel(page);
  return (
    <nav className="breadcrumbs" aria-label="Breadcrumb">
      {group?.phase && <><ChevronRight size={14} aria-hidden /><span className={`phase-text phase-${group.phase}`}>{group.label}</span></>}
      <ChevronRight size={14} aria-hidden />
      {child ? <><a href={href(page)}>{pageLabel(page)}</a><ChevronRight size={14} aria-hidden /><span aria-current="page" className="truncate">{child}</span></> : <span aria-current="page" className="truncate">{label}</span>}
    </nav>
  );
}

function RunningRequests() {
  const running = useWorkspace().runs.filter((run) => run.status === "running").length;
  return running > 0 && <a className="pill" href={href("agents")}><Mark size={17} motion="busy" /><span>{running === 1 ? "Agent running" : `${running} requests running`}</span></a>;
}

function PendingPatches() {
  const { patches, project } = useWorkspace();
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id);
  if (!waiting.length) return null;
  return <a className="pill pill-warning" href={href("patches", waiting[0].id)}><GitPullRequestArrow size={15} aria-hidden /><span>{waiting.length === 1 ? "1 patch to review" : `${waiting.length} patches to review`}</span></a>;
}

function ConnectionBanner() {
  const { online, checkConnection } = useWorkspace();
  if (online !== false) return null;
  return (
    <div className="connection" role="status">
      <Status tone="danger">Can't reach the INGINITRON API</Status>
      <span>Start the backend, then try again.</span>
      <button type="button" className="text-link" onClick={() => void checkConnection()}>Try again</button>
      <a href={href("settings", "connection")}>Connection details</a>
    </div>
  );
}

function AccountMenu({ onNavigate }: { onNavigate: () => void }) {
  const { user, signOut, preferences, setPreference } = useWorkspace();
  const name = accountName(user);
  const light = preferences.theme === "light";
  const go = (part?: string) => { onNavigate(); if (part) navigate("settings", part); else navigate("settings"); };
  return (
    <Menu className="account" side="top" label={`Account: ${name}`}
      trigger={<><Avatar user={user} /><span className="account-text"><strong className="truncate">{name}</strong><small className="truncate">{user.full_name || (user.role === "admin" ? "Administrator" : "Member")}</small></span></>}
      items={[
        { label: "Profile", icon: UserRound, detail: `@${name}`, onSelect: () => go("profile") },
        { label: "Account settings", icon: Settings2, onSelect: () => go() },
        { label: light ? "Use dark theme" : "Use light theme", icon: light ? MoonStar : Sun, onSelect: () => setPreference("theme", light ? "dark" : "light") },
      ]}
      footer={[{ label: "Sign out", icon: LogOut, danger: true, onSelect: () => void signOut() }]} />
  );
}
