import { useSyncExternalStore } from "react";
import { parseRoute, type Page, type Route } from "./routes";

export { parseRoute, type Page, type Route } from "./routes";

const subscribe = (notify: () => void) => {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
};

export const useHash = () => useSyncExternalStore(subscribe, () => window.location.hash);
export const useRoute = (): Route => parseRoute(useHash());
export const currentPage = (): Page => parseRoute(window.location.hash).page;

export function href(page: Page, ...parts: string[]): string {
  return `#/${[page, ...parts.map(encodeURIComponent)].join("/")}`;
}

export function navigate(page: Page, ...parts: string[]): void {
  window.location.hash = href(page, ...parts);
}
