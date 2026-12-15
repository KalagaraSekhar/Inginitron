import { zip } from "fflate";
import { authApi } from "./auth";

export type ProjectRecord = {
  id: string;
  name: string;
  description?: string | null;
  status: string;
  created_at?: string;
  updated_at?: string;
};

export type ProjectTreeEntry = {
  path: string;
  name: string;
  kind: "file" | "directory";
  size?: number;
};

const MAX_FILES = 5000;
const MAX_UNCOMPRESSED_BYTES = 250 * 1024 * 1024;
const MAX_ARCHIVE_BYTES = 50 * 1024 * 1024;

const IGNORED_DIRS = new Set([
  ".git", ".venv", "venv", "node_modules", "__pycache__",
  ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next",
  "dist", "build", "target", ".dart_tool", ".gradle",
  ".idea", ".vscode", "coverage", "Pods", ".pub-cache",
  ".turbo", ".cache", ".parcel-cache", ".svelte-kit", "vendor",
  "DerivedData", "Carthage", "tmp", "temp"
]);

const IGNORED_FILES = new Set([
  ".env", ".env.local", ".env.development", ".env.production",
  "id_rsa", "id_ed25519", "known_hosts", "package_config.json",
  "generated.xcconfig", "local.properties", "thumbs.db", ".ds_store"
]);

function shouldSkipPath(relativePath: string): boolean {
  const normalized = relativePath.replace(/\\/g, "/").replace(/^\/+/, "");
  const parts = normalized.split("/").filter(Boolean);
  if (!parts.length) return true;

  if (parts.some((part) => IGNORED_DIRS.has(part.toLowerCase()))) return true;
  const basename = parts[parts.length - 1].toLowerCase();
  if (IGNORED_FILES.has(basename)) return true;
  if (basename.endsWith(".pem") || basename.endsWith(".key") ||
      basename.endsWith(".p12") || basename.endsWith(".pfx")) return true;
  if (basename === ".ds_store" || basename === "thumbs.db") return true;
  return false;
}

function makeZip(files: Record<string, Uint8Array>): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    zip(files, { level: 6 }, (error, data) => {
      if (error) reject(error);
      else resolve(data);
    });
  });
}

export async function listProjects(): Promise<ProjectRecord[]> {
  const response = await authApi.get("/api/projects");
  const data = response.data;
  const items = Array.isArray(data) ? data : data?.items;
  return Array.isArray(items) ? items : [];
}

export async function createProject(name: string): Promise<ProjectRecord> {
  const response = await authApi.post("/api/projects", {
    name: name.trim(),
    description: "Imported from the DevPilot workspace.",
  });
  return response.data?.project ?? response.data;
}

export async function importProjectFolder(
  projectId: string,
  selectedFiles: FileList | File[],
): Promise<{ uploaded: number; skipped: number; archiveBytes: number }> {
  const incoming = Array.from(selectedFiles);
  if (!incoming.length) throw new Error("The selected folder contains no files.");

  const archiveFiles: Record<string, Uint8Array> = {};
  let skipped = 0;
  let uncompressedBytes = 0;

  // Folder pickers provide "selected-root/subfolder/file". Strip only the
  // common selected-root component so the imported workspace opens at its root.
  const firstRelative = (
    (incoming[0] as File & { webkitRelativePath?: string }).webkitRelativePath || incoming[0].name
  ).replace(/\\/g, "/");
  const selectedRoot = firstRelative.includes("/") ? firstRelative.split("/")[0] : "";

  for (const file of incoming) {
    const browserPath = (
      (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name
    ).replace(/\\/g, "/").replace(/^\/+/, "");

    const relative = selectedRoot && browserPath.startsWith(`${selectedRoot}/`)
      ? browserPath.slice(selectedRoot.length + 1)
      : browserPath;

    if (!relative || relative.split("/").some((part) => !part || part === "." || part === "..")) {
      skipped++;
      continue;
    }

    if (shouldSkipPath(relative)) {
      skipped++;
      continue;
    }

    if (archiveFiles[relative]) {
      skipped++;
      continue;
    }

    uncompressedBytes += file.size;
    if (uncompressedBytes > MAX_UNCOMPRESSED_BYTES) {
      throw new Error("Project exceeds the 250 MB extracted-size limit.");
    }

    if (Object.keys(archiveFiles).length >= MAX_FILES) {
      throw new Error("Project exceeds the 5,000-file import limit.");
    }

    archiveFiles[relative] = new Uint8Array(await file.arrayBuffer());
  }

  if (!Object.keys(archiveFiles).length) {
    throw new Error("No importable files remained after excluding generated and sensitive files.");
  }

  const zipped = await makeZip(archiveFiles);
  if (zipped.byteLength > MAX_ARCHIVE_BYTES) {
    throw new Error("Compressed project archive exceeds the 50 MB upload limit.");
  }

  // Use an ArrayBuffer-backed copy for compatibility with current TypeScript
  // BlobPart definitions (Uint8Array<ArrayBufferLike> is not always accepted).
  const zipBuffer = new ArrayBuffer(zipped.byteLength);
  new Uint8Array(zipBuffer).set(zipped);
  const zipBlob = new Blob([zipBuffer], { type: "application/zip" });

  const form = new FormData();
  form.append("archive", zipBlob, "project.zip");

  await authApi.post(`/api/projects/${projectId}/import`, form, {
    timeout: 10 * 60 * 1000,
  });

  return {
    uploaded: Object.keys(archiveFiles).length,
    skipped,
    archiveBytes: zipped.byteLength,
  };
}

export async function getProjectTree(projectId: string): Promise<ProjectTreeEntry[]> {
  const response = await authApi.get(`/api/projects/${projectId}/files`);
  const data = response.data;
  return Array.isArray(data?.items) ? data.items : [];
}
