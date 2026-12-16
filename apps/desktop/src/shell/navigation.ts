import { Activity, BookMarked, Bot, FolderGit2, FolderKanban, GitPullRequest, LayoutDashboard, MessagesSquare, Settings2, ShieldCheck, SquareTerminal, type LucideIcon } from "lucide-react";
import type { Page } from "../lib/router";

export type Phase = "understand" | "engineer" | "validate";
export type NavEntry = { page: Page; label: string; icon: LucideIcon };
export type NavGroup = { label: string | null; phase: Phase | null; items: NavEntry[] };

/** The sidebar follows the product's own loop: understand, engineer, validate. */
export const NAV_GROUPS: NavGroup[] = [
  { label: null, phase: null, items: [
    { page: "overview", label: "Overview", icon: LayoutDashboard },
    { page: "projects", label: "Projects", icon: FolderKanban },
  ] },
  { label: "Understand", phase: "understand", items: [
    { page: "repository", label: "Repository", icon: FolderGit2 },
    { page: "memory", label: "Engineering memory", icon: BookMarked },
  ] },
  { label: "Engineer", phase: "engineer", items: [
    { page: "workspace", label: "Workspace", icon: SquareTerminal },
    { page: "conversations", label: "Conversations", icon: MessagesSquare },
    { page: "agents", label: "Agents", icon: Bot },
  ] },
  { label: "Validate", phase: "validate", items: [
    { page: "quality", label: "Quality and security", icon: ShieldCheck },
    { page: "patches", label: "Patch review", icon: GitPullRequest },
  ] },
];

export const NAV_FOOT: NavEntry[] = [
  { page: "activity", label: "Activity", icon: Activity },
  { page: "settings", label: "Settings", icon: Settings2 },
];

export const NAV_ENTRIES: NavEntry[] = [...NAV_GROUPS.flatMap((group) => group.items), ...NAV_FOOT];

export const pageLabel = (page: Page) => NAV_ENTRIES.find((entry) => entry.page === page)?.label ?? "";
