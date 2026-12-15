# DevPilot Phase 3.6A.1 — Project upload and sidebar integration

This is a focused integration patch, not a replacement for the existing App.tsx.
It keeps the current authentication client and existing `/api/projects` ZIP import.

## 1. Install the browser ZIP dependency

From `apps/desktop`:

```powershell
npm install fflate
```

## 2. Add the helper

Copy `apps/desktop/src/projectApi.ts` into the same folder as `App.tsx`.

It:
- Lists the authenticated user's projects.
- Creates a project record.
- Filters generated/dependency folders and secret files.
- Preserves each file's `webkitRelativePath` in a ZIP.
- Uploads that ZIP using the existing `archive` multipart field.
- Retrieves the persisted project file tree from the added endpoint.

## 3. Add the backend file-tree endpoint

Copy `app/projects/tree_routes.py` into your backend.

In `app/desktop_api.py`, add:

```python
from app.projects.tree_routes import router as project_tree_router
app.include_router(project_tree_router)
```

Place this after the existing projects router registration. It adds:
`GET /api/projects/{project_id}/files`

The route scopes project lookup by both `project_id` and the authenticated `user.id`.
It returns paths only; it does not expose file contents.

**Check workspace root:** this route defaults to `C:/DevPilotData/workspaces`, matching the current Phase 3.6A setup described for your project. If your actual `DEVPILOT_WORKSPACE_ROOT` or workspace path layout differs, adjust `_workspace_for()` to call the existing `app.projects.workspaces` path resolver instead. Do not run until this matches your existing workspace manager.

## 4. App.tsx integration

### Imports

Add:

```tsx
import {
  createProject,
  getProjectTree,
  importProjectFolder,
  listProjects,
  type ProjectRecord,
  type ProjectTreeEntry,
} from "./projectApi";
```

### Remove the static tree

Delete the hard-coded `const projectFiles = [...]` array.

### State

Inside `App()` add:

```tsx
const [projects, setProjects] = useState<ProjectRecord[]>([]);
const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
const [projectTree, setProjectTree] = useState<ProjectTreeEntry[]>([]);
const [projectBusy, setProjectBusy] = useState(false);
const [projectError, setProjectError] = useState("");
const [projectNotice, setProjectNotice] = useState("");
```

### Load projects after authentication

Add this effect inside `App()`:

```tsx
useEffect(() => {
  if (authStatus !== "authenticated" || !authUser) return;
  let cancelled = false;

  (async () => {
    try {
      const items = await listProjects();
      if (cancelled) return;
      setProjects(items);

      const savedId = localStorage.getItem(`devpilot-project:${authUser.id}`);
      const selected = items.find((item) => item.id === savedId) ?? items[0] ?? null;

      setActiveProjectId(selected?.id ?? null);
    } catch (error) {
      if (!cancelled) {
        setProjectError(
          axios.isAxiosError(error)
            ? String(error.response?.data?.detail ?? error.message)
            : "Could not load projects.",
        );
      }
    }
  })();

  return () => { cancelled = true; };
}, [authStatus, authUser?.id]);
```

### Load the selected project's tree

```tsx
useEffect(() => {
  if (!activeProjectId || !authUser) {
    setProjectTree([]);
    return;
  }

  let cancelled = false;
  getProjectTree(activeProjectId)
    .then((items) => {
      if (!cancelled) setProjectTree(items);
    })
    .catch((error) => {
      if (!cancelled) {
        setProjectError(
          axios.isAxiosError(error)
            ? String(error.response?.data?.detail ?? error.message)
            : "Could not load the project file tree.",
        );
      }
    });

  return () => { cancelled = true; };
}, [activeProjectId, authUser?.id]);
```

### Folder upload handler

Add inside `App()`:

```tsx
async function handleProjectFolderUpload(fileList: FileList | null) {
  if (!fileList?.length || projectBusy) return;

  const firstPath = (
    (fileList[0] as File & { webkitRelativePath?: string }).webkitRelativePath || ""
  );
  const folderName = firstPath.split("/")[0]?.trim();

  if (!folderName) {
    setProjectError("Could not determine the selected folder name.");
    return;
  }

  setProjectBusy(true);
  setProjectError("");
  setProjectNotice("");

  let createdProjectId: string | null = null;

  try {
    const created = await createProject(folderName);
    createdProjectId = created.id;

    const result = await importProjectFolder(created.id, fileList);

    const refreshed = await listProjects();
    setProjects(refreshed);
    setActiveProjectId(created.id);
    localStorage.setItem(`devpilot-project:${authUser!.id}`, created.id);

    setProjectNotice(
      `${created.name} imported: ${result.uploaded} files added` +
      (result.skipped ? `, ${result.skipped} generated or sensitive files skipped.` : "."),
    );

    setUploadedItems([]);
    setUploadError("");
    setProjectOpen(true);
  } catch (error) {
    // Do not silently claim a project was imported. If create succeeded but
    // archive import failed, retain the project record so the user can retry
    // or archive it from the project management UI.
    setProjectError(
      axios.isAxiosError(error)
        ? String(error.response?.data?.detail ?? error.message)
        : error instanceof Error ? error.message : "Project upload failed.",
    );
    if (createdProjectId) {
      try {
        const refreshed = await listProjects();
        setProjects(refreshed);
        setActiveProjectId(createdProjectId);
      } catch {
        // Preserve the original upload error.
      }
    }
  } finally {
    setProjectBusy(false);
    if (folderInputRef.current) folderInputRef.current.value = "";
  }
}
```

### Change the hidden folder input

Replace the folder input's current `onChange` body with:

```tsx
onChange={(event) => {
  void handleProjectFolderUpload(event.target.files);
}}
```

Keep the `webkitdirectory` and `directory` attributes.

### Replace the hard-coded project root

Replace the current `zen-project-root` button with:

```tsx
<div className="zen-project-picker">
  <button
    type="button"
    className="zen-project-root"
    onClick={() => setProjectOpen((open) => !open)}
    aria-expanded={projectOpen}
  >
    <Folder size={16} />
    <strong>{projects.find((p) => p.id === activeProjectId)?.name ?? "No project selected"}</strong>
    <ChevronDown className={projectOpen ? "" : "rotated"} size={15} />
  </button>

  {projectOpen && (
    <div className="zen-project-options">
      {projects.map((project) => (
        <button
          type="button"
          key={project.id}
          className={`zen-project-option ${project.id === activeProjectId ? "active" : ""}`}
          onClick={() => {
            setActiveProjectId(project.id);
            localStorage.setItem(`devpilot-project:${authUser!.id}`, project.id);
            setProjectError("");
          }}
        >
          <Folder size={14} />
          <span>{project.name}</span>
        </button>
      ))}
    </div>
  )}
</div>
```

### Replace the static file tree

Replace the current `projectFiles.map(...)` block with:

```tsx
<div className="zen-file-tree">
  {projectTree.map((entry) => (
    <button
      type="button"
      className={`zen-file-row ${entry.kind === "directory" ? "folder" : ""}`}
      key={entry.path}
      title={entry.path}
      onClick={() => setShowContext(true)}
    >
      {entry.kind === "directory" ? <Folder size={15} /> : <FileCode2 size={15} />}
      <span>{entry.path}</span>
    </button>
  ))}
  {!projectTree.length && (
    <p className="zen-project-empty">No files found in this project.</p>
  )}
</div>
```

For this first pass the explorer displays project-relative paths in a flat, searchable-style list. Nested folder expansion can be added next without changing the API.

### Upload button status

Replace the button text with:

```tsx
<FolderUp size={17} />
<span>{projectBusy ? "Importing project..." : "Upload project folder"}</span>
```

Add below the button:

```tsx
{projectError && <p className="zen-project-error" role="alert">{projectError}</p>}
{projectNotice && <p className="zen-project-notice" role="status">{projectNotice}</p>}
```

## 5. CSS

Append `project-sidebar.css` contents to `App.css`.

## 6. Important limitation / isolation boundary

This implements project registration, ZIP import, project selection and file-tree display. It does **not** yet make `/api/chat`, RAG, patch proposals or test execution use `activeProjectId`. Those backend execution paths still need the project-aware request context refactor from Phase 3.6A before DevPilot can safely analyze or modify multiple uploaded projects independently.

## 7. Verify

Backend:
```powershell
python -m compileall app/projects
```

Frontend:
```powershell
cd apps/desktop
npm install
npm run build
```

Then test:
1. Sign in.
2. Upload a small test project containing nested folders.
3. Confirm the project name appears in YOUR PROJECT.
4. Refresh the browser; confirm the project remains listed.
5. Switch between two projects; confirm the tree changes.
6. Try a second account and confirm it cannot see the first account's projects.

Do not mark this phase complete until the build, API tests, and cross-user isolation tests pass.
