export const PAGES = [
  "overview", "projects", "files", "dependencies", "impact", "architecture", "memory", "workspace", "conversations",
  "agents", "quality", "security", "review", "tests", "patches", "activity", "settings",
] as const;
export type Page = (typeof PAGES)[number];
export type Route = { page: Page; parts: string[] };

const isPage = (value: string): value is Page => (PAGES as readonly string[]).includes(value);

/** Addresses from the previous version, so bookmarks and history still open. */
const MOVED: Record<string, Page> = {
  "repository/files": "files", "repository/dependencies": "dependencies", "repository/impact": "impact", "repository/summary": "architecture",
  "quality/security": "security", "quality/review": "review", "quality/test-mapping": "tests", "quality/quality": "quality",
};

export function parseRoute(hash: string): Route {
  const [page = "", ...parts] = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map((part) => {
    try { return decodeURIComponent(part); } catch { return part; }
  });
  const moved = MOVED[`${page}/${parts[0]}`];
  if (moved) return { page: moved, parts: parts.slice(1) };
  if (page === "repository") return { page: "files", parts: [] };
  return isPage(page) ? { page, parts } : { page: "overview", parts: [] };
}
