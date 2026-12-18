import { createContext, useContext } from "react";

/** Paths in the current project. Lets replies link a cited file to the explorer. */
export const ProjectFilesContext = createContext<ReadonlySet<string>>(new Set());
export const useProjectFiles = () => useContext(ProjectFilesContext);

/** Splits `app/auth.py:12` into its path, or null when the project has no such file. */
export function citedFile(text: string, files: ReadonlySet<string>): string | null {
  const path = text.trim().replace(/^\.\//, "").replace(/(:\d+(-\d+)?|#L\d+)$/, "");
  return files.has(path) ? path : null;
}
