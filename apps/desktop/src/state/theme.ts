import { readStored } from "../lib/storage";
import type { Preferences, Theme } from "./workspace";

export const PREFERENCES_KEY = "inginitron-preferences";

const DEFAULTS: Preferences = { theme: "dark", sendKey: "enter", diffView: "unified", sidebarCollapsed: false };

export function loadPreferences(): Preferences {
  return { ...DEFAULTS, ...readStored<Partial<Preferences>>(PREFERENCES_KEY, {}) };
}

/** Sets the theme on <html>; returns a cleanup for the system listener. */
export function applyTheme(theme: Theme): () => void {
  const light = window.matchMedia("(prefers-color-scheme: light)");
  const apply = () => {
    document.documentElement.dataset.theme = theme === "system" ? (light.matches ? "light" : "dark") : theme;
  };
  apply();
  if (theme !== "system") return () => undefined;
  light.addEventListener("change", apply);
  return () => light.removeEventListener("change", apply);
}
