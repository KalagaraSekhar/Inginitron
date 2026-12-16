import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight, ChevronsUpDown, Folder, FolderPlus, GitPullRequest, LogOut, Menu as MenuIcon, PanelLeftClose, PanelLeftOpen, Search, Settings2, X } from "lucide-react";
import { displayTitle } from "../lib/analyses";
import { href, navigate, useRoute } from "../lib/router";
import { useWorkspace } from "../state/workspace";
import { Brand, Mark } from "../ui/Mark";
import { IconButton, Menu } from "../ui/controls";
import { Status } from "../ui/feedback";
import { CommandPalette } from "./CommandPalette";
import { NAV_FOOT, NAV_GROUPS, pageLabel, type NavEntry } from "./navigation";

export function Shell({ children }: { children: ReactNode }) {
  const { preferences, setPreference, runs } = useWorkspace();
  const route = useRoute();
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const collapsed = preferences.sidebarCollapsed;
  const running = runs.filter((run) => run.status === "running");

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

  useEffect(() => {
    document.title = `${pageLabel(route.page)} – INGINITRON`;
  }, [route.page]);

  return (
    <div className={`shell${collapsed ? " shell-collapsed" : ""}${drawer ? " shell-drawer" : ""}`}>
      <a className="skip-link" href="#main" onClick={(event) => { event.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
      <aside className="sidebar" id="sidebar">
        <div className="sidebar-head">
          <a href={href("overview")} aria-label="INGINITRON overview" onClick={() => setDrawer(false)}><Brand compact={collapsed && !drawer} /></a>
          <IconButton className="drawer-close" icon={X} label="Close navigation" onClick={() => setDrawer(false)} />
        </div>
        <nav aria-label="Main">
          {NAV_GROUPS.map((group, index) => (
            <div className={`nav-group${group.phase ? ` phase-${group.phase}` : ""}`} key={group.label ?? index}>
              {group.label && <p className="nav-label">{group.label}</p>}
              {group.items.map((entry) => <NavLink key={entry.page} entry={entry} onNavigate={() => setDrawer(false)} />)}
            </div>
          ))}
          <div className="nav-group nav-foot">
            {NAV_FOOT.map((entry) => <NavLink key={entry.page} entry={entry} onNavigate={() => setDrawer(false)} />)}
          </div>
        </nav>
        <AccountMenu />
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
            {running.length > 0 && (
              <a className="running-pill" href={href("agents")}><Mark size={16} active /><span>{running.length === 1 ? "Agent running" : `${running.length} requests running`}</span></a>
            )}
            <PendingPatches />
            <button type="button" className="palette-button" onClick={() => setPalette(true)} aria-label="Search or run a command"><Search size={15} aria-hidden /><span>Search</span><kbd>Ctrl K</kbd></button>
          </div>
        </header>
        <main id="main" tabIndex={-1} key={route.page}>{children}</main>
        <StatusBar />
      </div>
      {palette && <CommandPalette onClose={() => setPalette(false)} />}
    </div>
  );
}

function NavLink({ entry, onNavigate }: { entry: NavEntry; onNavigate: () => void }) {
  const { patches, runs, project } = useWorkspace();
  const active = useRoute().page === entry.page;
  const count = entry.page === "patches" ? patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id).length
    : entry.page === "agents" ? runs.filter((run) => run.status === "running").length : 0;
  return (
    <a className="nav-link" href={href(entry.page)} aria-current={active ? "page" : undefined} data-tip={entry.label} onClick={onNavigate}>
      <entry.icon size={17} strokeWidth={1.75} aria-hidden />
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
  const { projects, conversations, conversationId } = useWorkspace();
  const child = page === "projects" ? projects.find((item) => item.id === parts[0])?.name
    : page === "workspace" ? displayTitle(conversations.data?.find((item) => item.id === conversationId)?.title ?? "New chat") : undefined;
  return (
    <nav className="breadcrumbs" aria-label="Breadcrumb">
      <ChevronRight size={14} aria-hidden />
      {child ? <><a href={href(page)}>{pageLabel(page)}</a><ChevronRight size={14} aria-hidden /><span aria-current="page" className="truncate">{child}</span></> : <span aria-current="page">{pageLabel(page)}</span>}
    </nav>
  );
}

function PendingPatches() {
  const { patches, project } = useWorkspace();
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id);
  if (!waiting.length) return null;
  return <a className="pending-pill" href={href("patches", waiting[0].id)}><GitPullRequest size={15} aria-hidden /><span>{waiting.length === 1 ? "1 patch to review" : `${waiting.length} patches to review`}</span></a>;
}

function AccountMenu() {
  const { user, signOut } = useWorkspace();
  return (
    <Menu className="account" side="top" label={`Account: ${user.email}`}
      trigger={<><span className="avatar" aria-hidden>{user.email.slice(0, 2).toUpperCase()}</span><span className="account-text"><strong className="truncate">{user.email}</strong><small>{user.role === "admin" ? "Administrator" : "Member"}</small></span></>}
      items={[
        { label: "Profile and security", icon: Settings2, onSelect: () => navigate("settings") },
        { label: "Sign out", icon: LogOut, danger: true, onSelect: () => void signOut() },
      ]} />
  );
}

function StatusBar() {
  const { online, project, tree } = useWorkspace();
  const files = tree.data?.items.filter((item) => item.kind === "file").length;
  return (
    <footer className="statusbar">
      <Status tone={online === null ? "neutral" : online ? "success" : "danger"}>{online === null ? "Checking API" : online ? "API reachable" : "API unreachable"}</Status>
      {project && files !== undefined && <span>{files.toLocaleString()}{tree.data?.truncated ? "+" : ""} files in {project.name}</span>}
      <span className="statusbar-end">Nothing changes in your project without your approval</span>
    </footer>
  );
}
