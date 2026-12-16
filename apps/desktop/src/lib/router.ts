import { useSyncExternalStore } from "react";

export const PAGES = [
  "overview", "projects", "repository", "memory", "workspace", "conversations",
  "agents", "quality", "patches", "activity", "settings",
] as const;
export type Page = (typeof PAGES)[number];
export type Route = { page: Page; parts: string[] };

const subscribe = (notify: () => void) => {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
};

export function parseRoute(hash: string): Route {
  const [page, ...parts] = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map((part) => {
    try { return decodeURIComponent(part); } catch { return part; }
  });
  return (PAGES as readonly string[]).includes(page) ? { page: page as Page, parts } : { page: "overview", parts: [] };
}

export function useRoute(): Route {
  return parseRoute(useSyncExternalStore(subscribe, () => window.location.hash));
}

export function href(page: Page, ...parts: string[]): string {
  return `#/${[page, ...parts.map(encodeURIComponent)].join("/")}`;
}

export function navigate(page: Page, ...parts: string[]): void {
  window.location.hash = href(page, ...parts);
}
