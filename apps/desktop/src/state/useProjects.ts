import { useCallback, useState } from "react";
import {
  archiveProject as archiveRequest, createProject, getProjectTree, importProjectFolder, listProjects,
  renameProject as renameRequest, type ProjectRecord,
} from "../projectApi";
import { errorMessage } from "../api/errors";
import { plural } from "../lib/format";
import { readString, writeString } from "../lib/storage";
import { useResource } from "../lib/useResource";
import type { ImportState, ToastTone } from "./workspace";

type Notify = (tone: ToastTone, text: string) => void;

export function useProjects(userId: string, notify: Notify) {
  const storageKey = `devpilot-project:${userId}`;
  const list = useResource(`projects:${userId}`, listProjects);
  const [selectedId, setSelectedId] = useState(() => readString(storageKey));
  const [importing, setImporting] = useState<ImportState>(null);

  const projects = list.data ?? [];
  const project = projects.find((item) => item.id === selectedId) ?? projects[0] ?? null;
  const tree = useResource(project && `tree:${project.id}`, () => getProjectTree(project!.id));

  const selectProject = useCallback((id: string) => {
    setSelectedId(id);
    writeString(storageKey, id);
  }, [storageKey]);

  async function createEmptyProject(name: string, description: string): Promise<ProjectRecord> {
    const created = await createProject(name, description);
    selectProject(created.id);
    list.reload();
    notify("success", `Project “${created.name}” created.`);
    return created;
  }

  async function importFolder(files: FileList, target?: ProjectRecord) {
    if (importing || !files.length) return;
    const folder = files[0].webkitRelativePath.split("/")[0]?.trim();
    const name = target?.name ?? folder;
    if (!name) {
      notify("error", "The selected folder has no name. Choose a folder, not single files.");
      return;
    }
    setImporting({ projectName: name, progress: null });
    let created: ProjectRecord | null = null;
    try {
      const destination = target ?? (created = await createProject(name));
      const result = await importProjectFolder(destination.id, files, (progress) =>
        setImporting({ projectName: name, progress }));
      notify("success", `${name} imported: ${plural(result.uploaded, "file")} added` +
        (result.skipped ? `, ${result.skipped} generated or sensitive skipped.` : "."));
      selectProject(destination.id);
    } catch (error) {
      notify("error", errorMessage(error, "The folder could not be imported.") +
        (created ? ` “${name}” was created but is empty; you can retry the import from its project page.` : ""));
      if (created) selectProject(created.id);
    } finally {
      setImporting(null);
      list.reload();
      tree.reload();
    }
  }

  async function renameProject(id: string, name: string) {
    await renameRequest(id, name);
    list.reload();
    notify("success", "Project renamed.");
  }

  async function archiveProject(id: string) {
    await archiveRequest(id);
    list.reload();
    notify("success", "Project archived.");
  }

  return {
    projects, project, tree, importing, selectProject,
    projectsLoading: list.loading && !list.data,
    projectsError: list.error,
    reloadProjects: list.reload,
    createEmptyProject, importFolder, renameProject, archiveProject,
  };
}
