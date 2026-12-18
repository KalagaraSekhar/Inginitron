import {
  Activity, BookMarked, Boxes, FileSearch, FlaskConical, FolderKanban, FolderTree, Gauge, GitPullRequestArrow, LayoutDashboard,
  MessagesSquare, Network, Radius, Settings2, ShieldAlert, SquareTerminal, UserRound, Waypoints, type LucideIcon,
} from "lucide-react";
import type { Page } from "../lib/router";

export type Phase = "understand" | "engineer" | "validate";
/** `part` points at a section inside a page, such as settings/profile. */
export type NavEntry = { page: Page; part?: string; label: string; icon: LucideIcon };
export type NavGroup = { label: string; phase: Phase | null; items: NavEntry[] };

/** The sidebar follows the product's own loop: understand, engineer, validate. */
export const NAV_GROUPS: NavGroup[] = [
  { label: "Home", phase: null, items: [
    { page: "overview", label: "Overview", icon: LayoutDashboard },
    { page: "projects", label: "Projects", icon: FolderKanban },
  ] },
  { label: "Understand", phase: "understand", items: [
    { page: "files", label: "Repository explorer", icon: FolderTree },
    { page: "dependencies", label: "Dependencies", icon: Waypoints },
    { page: "impact", label: "Change impact", icon: Radius },
    { page: "architecture", label: "Architecture summary", icon: Boxes },
    { page: "memory", label: "Engineering memory", icon: BookMarked },
  ] },
  { label: "Engineer", phase: "engineer", items: [
    { page: "workspace", label: "AI workspace", icon: SquareTerminal },
    { page: "conversations", label: "Conversations", icon: MessagesSquare },
    { page: "agents", label: "Agent orchestration", icon: Network },
  ] },
  { label: "Validate", phase: "validate", items: [
    { page: "quality", label: "Code quality", icon: Gauge },
    { page: "security", label: "Security analysis", icon: ShieldAlert },
    { page: "review", label: "Engineering review", icon: FileSearch },
    { page: "tests", label: "Test diagnostics", icon: FlaskConical },
    { page: "patches", label: "Patch review", icon: GitPullRequestArrow },
  ] },
  { label: "Account", phase: null, items: [
    { page: "activity", label: "Activity", icon: Activity },
    { page: "settings", part: "profile", label: "Profile", icon: UserRound },
    { page: "settings", label: "Settings", icon: Settings2 },
  ] },
];

export const NAV_ENTRIES: NavEntry[] = NAV_GROUPS.flatMap((group) => group.items);
export const groupOf = (page: Page) => NAV_GROUPS.find((group) => group.items.some((item) => item.page === page));
export const pageLabel = (page: Page) => NAV_ENTRIES.find((entry) => entry.page === page && !entry.part)?.label ?? "";
