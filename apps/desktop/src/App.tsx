import axios from "axios";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import {
  Activity,
  ArrowUpRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Clock3,
  Code2,
  Command,
  FileCode2,
  Files,
  Folder,
  FolderUp,
  GitBranch,
  GitPullRequest,
  History,
  LayoutDashboard,
  Menu,
  MessageSquare,
  MoreHorizontal,
  Plus,
  Search,
  Send,
  Settings2,
  ShieldCheck,
  Sparkles,
  Terminal,
  Upload,
  X,
  Zap,
  PanelLeftClose,
  PanelLeftOpen,
  LoaderCircle,
  WandSparkles,
  Paperclip,
  FileText,
} from "lucide-react";
import "./App.css";
import { AuthScreen } from "./AuthScreen";
import { authApi, restoreAuthSession, signIn, signOut, signUp, type AuthUser } from "./auth";
import {
  createProject, getProjectTree, importProjectFolder, listProjects,
  type ProjectRecord, type ProjectTreeEntry,
} from "./projectApi";

type Message = {
  role: "assistant" | "user";
  text: string;
};

type Conversation = {
  id: string;
  session_id: string;
  title: string;
  preview: string;
  updated_at: string;
  message_count: number;
};

type NavItem =
  | "Workspace"
  | "Conversations"
  | "Activity history"
  | "Code review"
  | "Settings";

type Starter = {
  icon: typeof Code2;
  title: string;
  detail: string;
  prompt: string;
};

const API_BASE_URL = (
  (import.meta as ImportMeta & { env?: Record<string, string> }).env
    ?.VITE_API_BASE_URL || "http://127.0.0.1:8765"
).replace(/\/$/, "");

const starters: Starter[] = [
  {
    icon: Code2,
    title: "Understand this codebase",
    detail: "Map architecture, modules and key flows.",
    prompt:
      "Explain the architecture of this project with evidence from the source files.",
  },
  {
    icon: Search,
    title: "Investigate a bug",
    detail: "Trace a failure and identify likely causes.",
    prompt:
      "Help me investigate a bug using source evidence. Start by inspecting the relevant files.",
  },
  {
    icon: GitPullRequest,
    title: "Review a code change",
    detail: "Find risks before anything is applied.",
    prompt:
      "Review the current project for potential code quality issues and explain the evidence.",
  },
  {
    icon: Terminal,
    title: "Run diagnostics",
    detail: "Understand tests and execution failures.",
    prompt:
      "Help me run and understand the project tests. Do not modify files without approval.",
  },
];

type UploadedItem = {
  id: string;
  file: File;
  path: string;
  previewUrl?: string;
};

const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB per file
const MAX_TOTAL_SIZE = 50 * 1024 * 1024; // 50 MB total

const SUPPORTED_TEXT_EXTENSIONS = new Set([
  ".txt", ".md", ".py", ".java", ".js", ".jsx", ".ts", ".tsx",
  ".json", ".xml", ".html", ".css", ".scss", ".yaml", ".yml",
  ".sql", ".sh", ".bat", ".ps1", ".toml", ".ini", ".properties",
  ".env.example", ".gitignore", ".dockerfile", ".csv", ".log"
]);

function getExtension(name: string): string {
  const lower = name.toLowerCase();

  if (lower.endsWith(".env.example")) return ".env.example";
  if (lower.endsWith(".dockerfile")) return ".dockerfile";

  const dot = lower.lastIndexOf(".");
  return dot >= 0 ? lower.slice(dot) : "";
}

function isImageFile(file: File): boolean {
  return ["image/png", "image/jpeg", "image/webp", "image/gif"].includes(
    file.type
  );
}

function isSupportedFile(file: File): boolean {
  return isImageFile(file) ||
    SUPPORTED_TEXT_EXTENSIONS.has(getExtension(file.name));
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function App() {
  const [authStatus, setAuthStatus] = useState<"loading" | "authenticated" | "unauthenticated">("loading");
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    let cancelled = false;
    restoreAuthSession()
      .then((user) => {
        if (cancelled) return;
        setAuthUser(user);
        setAuthStatus(user ? "authenticated" : "unauthenticated");
      })
      .catch(() => {
        if (!cancelled) setAuthStatus("unauthenticated");
      });
    return () => { cancelled = true; };
  }, []);

  const [activePage, setActivePage] = useState<NavItem>("Workspace");
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [historySearch, setHistorySearch] = useState("");
  const [historyLoading, setHistoryLoading] = useState(false);
  const [renamingConversationId, setRenamingConversationId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [projectOpen, setProjectOpen] = useState(true);
  const [showContext, setShowContext] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [apiError, setApiError] = useState("");
  const [sessionId, setSessionId] = useState<string>(() =>
  crypto.randomUUID(),
  );
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchText, setSearchText] = useState("");
  const [uploadMenuOpen, setUploadMenuOpen] = useState(false);
  const [uploadedItems, setUploadedItems] = useState<UploadedItem[]>([]);
  const [uploadError, setUploadError] = useState("");
  const [patchFilePath, setPatchFilePath] = useState("");
const [patchIssue, setPatchIssue] = useState("");

const [patchProposal, setPatchProposal] = useState<{
  proposal_id: string;
  file_path: string;
  diff: string;
  expires_in_seconds: number;
} | null>(null);

const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [projectTree, setProjectTree] = useState<ProjectTreeEntry[]>([]);
  const [projectBusy, setProjectBusy] = useState(false);
  const [projectError, setProjectError] = useState("");
  const [projectNotice, setProjectNotice] = useState("");

  const [patchBusy, setPatchBusy] = useState(false);
const [patchStatus, setPatchStatus] = useState("");
const [patchReviewOpen, setPatchReviewOpen] = useState(false);
const [patchWindowPosition, setPatchWindowPosition] = useState<{
  left: number;
  top: number;
} | null>(null);

const patchDragOffset = useRef({ x: 0, y: 0 });

function startPatchDrag(event: React.PointerEvent<HTMLDivElement>) {
  if ((event.target as HTMLElement).closest("button")) return;

  const rect = event.currentTarget.parentElement?.getBoundingClientRect();
  if (!rect) return;

  patchDragOffset.current = {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
  };

  setPatchWindowPosition({ left: rect.left, top: rect.top });
  event.currentTarget.setPointerCapture(event.pointerId);
}

function movePatchWindow(event: React.PointerEvent<HTMLDivElement>) {
  if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
  if (event.buttons !== 1) return;

  const popupWidth = Math.min(760, window.innerWidth - 32);
  const popupHeight = Math.min(720, window.innerHeight - 32);

  setPatchWindowPosition({
    left: Math.max(
      16,
      Math.min(
        event.clientX - patchDragOffset.current.x,
        window.innerWidth - popupWidth - 16,
      ),
    ),
    top: Math.max(
      16,
      Math.min(
        event.clientY - patchDragOffset.current.y,
        window.innerHeight - popupHeight - 16,
      ),
    ),
  });
}

const fileInputRef = useRef<HTMLInputElement>(null);
const folderInputRef = useRef<HTMLInputElement>(null);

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
        if (!cancelled) setProjectError(
          axios.isAxiosError(error) ? String(error.response?.data?.detail ?? error.message) : "Could not load projects.",
        );
      }
    })();
    return () => { cancelled = true; };
  }, [authStatus, authUser?.id]);

  useEffect(() => {
    if (!activeProjectId || !authUser) {
      setProjectTree([]);
      return;
    }
    let cancelled = false;
    getProjectTree(activeProjectId).then((items) => {
      if (!cancelled) setProjectTree(items);
    }).catch((error) => {
      if (!cancelled) setProjectError(
        axios.isAxiosError(error) ? String(error.response?.data?.detail ?? error.message) : "Could not load the project file tree.",
      );
    });
    return () => { cancelled = true; };
  }, [activeProjectId, authUser?.id]);

  async function handleProjectFolderUpload(fileList: FileList | null) {
    if (!fileList?.length || projectBusy) return;
    const firstPath = (fileList[0] as File & { webkitRelativePath?: string }).webkitRelativePath || "";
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
      setProjectError(
        axios.isAxiosError(error) ? String(error.response?.data?.detail ?? error.message) :
        error instanceof Error ? error.message : "Project upload failed.",
      );
      if (createdProjectId) {
        try {
          const refreshed = await listProjects();
          setProjects(refreshed);
          setActiveProjectId(createdProjectId);
        } catch { /* Keep the original upload error visible. */ }
      }
    } finally {
      setProjectBusy(false);
      if (folderInputRef.current) folderInputRef.current.value = "";
    }
  }


function addUploadedFiles(fileList: FileList | File[]) {
  const incoming = Array.from(fileList);
  setUploadError("");

  const accepted: UploadedItem[] = [];
  let rejected = 0;

  const existingSize = uploadedItems.reduce(
    (total, item) => total + item.file.size,
    0
  );

  let totalSize = existingSize;

  for (const file of incoming) {
    if (!isSupportedFile(file) || file.size > MAX_FILE_SIZE) {
      rejected++;
      continue;
    }

    if (totalSize + file.size > MAX_TOTAL_SIZE) {
      rejected++;
      continue;
    }

    const relativePath =
      (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
      file.name;

    accepted.push({
      id: crypto.randomUUID(),
      file,
      path: relativePath,
      previewUrl: isImageFile(file)
        ? URL.createObjectURL(file)
        : undefined,
    });

    totalSize += file.size;
  }

  if (rejected > 0) {
    setUploadError(
      `${rejected} file(s) skipped. Supported text/source files and images only; maximum 10 MB per file and 50 MB total.`
    );
  }

  if (accepted.length > 0) {
    setUploadedItems(current => [...current, ...accepted]);
  }
}


function removeUploadedItem(id: string) {
  setUploadedItems(current => {
    const item = current.find(file => file.id === id);

    if (item?.previewUrl) {
      URL.revokeObjectURL(item.previewUrl);
    }

    return current.filter(file => file.id !== id);
  });
}

  async function loadConversation(conversationId: string) {
    setHistoryLoading(true);
    setApiError("");
    try {
      const response = await authApi.get(`/api/conversations/${conversationId}`);
      const conversation = response.data;
      setActiveConversationId(conversation.id);
      setSessionId(conversation.session_id);
      setMessages(
        Array.isArray(conversation.messages)
          ? conversation.messages.map((item: { role: "assistant" | "user"; content: string }) => ({
              role: item.role,
              text: item.content,
            }))
          : [],
      );
      localStorage.setItem(`devpilot-session:${authUser?.id}`, conversation.session_id);
    } catch (error) {
      const detail = axios.isAxiosError(error)
        ? String(error.response?.data?.detail ?? error.message)
        : "Could not load this conversation.";
      setApiError(detail);
    } finally {
      setHistoryLoading(false);
    }
  }

  async function refreshConversations(selectFirst = false) {
    const response = await authApi.get("/api/conversations");
    let items: Conversation[] = response.data;
    if (!Array.isArray(items)) items = [];
    if (items.length === 0) {
      const created = await authApi.post("/api/conversations", { title: "New chat" });
      items = [created.data];
    }
    setConversations(items);
    if (selectFirst || !activeConversationId || !items.some((item) => item.id === activeConversationId)) {
      await loadConversation(items[0].id);
    }
  }

  useEffect(() => {
    if (authStatus !== "authenticated" || !authUser) return;
    let cancelled = false;
    setPatchProposal(null);
    setPatchStatus("");
    setHistoryLoading(true);
    authApi.get("/api/conversations")
      .then(async (response) => {
        if (cancelled) return;
        let items: Conversation[] = Array.isArray(response.data) ? response.data : [];
        if (items.length === 0) {
          const created = await authApi.post("/api/conversations", { title: "New chat" });
          items = [created.data];
        }
        if (cancelled) return;
        setConversations(items);
        const savedSession = localStorage.getItem(`devpilot-session:${authUser.id}`);
        const preferred = items.find((item) => item.session_id === savedSession) ?? items[0];
        await loadConversation(preferred.id);
      })
      .catch((error) => {
        if (!cancelled) {
          const detail = axios.isAxiosError(error)
            ? String(error.response?.data?.detail ?? error.message)
            : "Could not load conversation history.";
          setApiError(detail);
          setMessages([]);
          setHistoryLoading(false);
        }
      });
    return () => { cancelled = true; };
  }, [authStatus, authUser?.id]);

  async function handleLogin(email: string, password: string) {
    const user = await signIn(email, password);
    setAuthUser(user);
    setAuthStatus("authenticated");
    return user;
  }

  async function handleRegister(email: string, password: string) {
    await signUp(email, password);
    return handleLogin(email, password);
  }

  async function handleLogout() {
    try {
      await signOut();
    } finally {
      setMessages([]);
      setAuthUser(null);
      setAuthStatus("unauthenticated");
      setPatchProposal(null);
      setPatchStatus("");
    }
  }

  const hasConversation = messages.length > 0;

  const userMessages = useMemo(
    () => messages.filter((message) => message.role === "user").length,
    [messages],
  );

  async function newTask() {
    if (isSending) return;
    setPrompt("");
    setApiError("");
    setActivePage("Workspace");
    setSearchText("");
    try {
      const response = await authApi.post("/api/conversations", { title: "New chat" });
      const created: Conversation = response.data;
      setConversations((current) => [created, ...current]);
      setActiveConversationId(created.id);
      setSessionId(created.session_id);
      setMessages([]);
      if (authUser) localStorage.setItem(`devpilot-session:${authUser.id}`, created.session_id);
    } catch (error) {
      const detail = axios.isAxiosError(error)
        ? String(error.response?.data?.detail ?? error.message)
        : "Could not create a new conversation.";
      setApiError(detail);
    }
  }

  async function renameConversation(conversationId: string) {
    const title = renameValue.trim();
    if (!title) return;
    try {
      const response = await authApi.patch(`/api/conversations/${conversationId}`, { title });
      setConversations((current) => current.map((item) => item.id === conversationId ? { ...item, title: response.data.title } : item));
      setRenamingConversationId(null);
      setRenameValue("");
    } catch (error) {
      setApiError(axios.isAxiosError(error) ? String(error.response?.data?.detail ?? error.message) : "Could not rename conversation.");
    }
  }

  async function deleteConversation(conversationId: string) {
    if (!window.confirm("Delete this conversation and its messages? This cannot be undone.")) return;
    try {
      await authApi.delete(`/api/conversations/${conversationId}`);
      const remaining = conversations.filter((item) => item.id !== conversationId);
      setConversations(remaining);
      if (activeConversationId === conversationId) {
        if (remaining.length) await loadConversation(remaining[0].id);
        else {
          const created = await authApi.post("/api/conversations", { title: "New chat" });
          setConversations([created.data]);
          await loadConversation(created.data.id);
        }
      }
    } catch (error) {
      setApiError(axios.isAxiosError(error) ? String(error.response?.data?.detail ?? error.message) : "Could not delete conversation.");
    }
  }

  
async function sendMessage() {
  const text = prompt.trim();

  if (!text || isSending) {
    return;
  }
  if (!activeProjectId) {
    setApiError("Select an active project before starting an engineering chat.");
    return;
  }

  setMessages((current) => [
    ...current,
    { role: "user", text },
  ]);

  setPrompt("");
  setApiError("");
  setActivePage("Workspace");
  setIsSending(true);

  try {
    const response = await authApi.post(
      `/api/chat`,
      {
        message: text,
        session_id: sessionId,
        project_id: activeProjectId,
      },
      {
        timeout: 600000,
      },
    );

    setMessages((current) => [
      ...current,
      {
        role: "assistant",
        text: String(
          response.data?.reply ?? "No response received.",
        ),
      },
    ]);
    void refreshConversations(false);
  } catch (error: unknown) {
    const detail = axios.isAxiosError(error)
      ? String(
          error.response?.data?.detail ?? error.message,
        )
      : error instanceof Error
        ? error.message
        : "An unexpected error occurred.";

    setApiError(
      `DevPilot couldn't complete the request: ${detail}`,
    );
  } finally {
    setIsSending(false);
  }
}



async function createPatchProposal() {
  if (!patchFilePath.trim() || !patchIssue.trim() || patchBusy) return;
  if (!activeProjectId) { setPatchStatus("Select an active project before proposing a patch."); return; }

  setPatchBusy(true);
  setPatchStatus("");

  try {
    const response = await authApi.post(
      `/api/patch/propose`,
      {
        file_path: patchFilePath.trim(),
        issue: patchIssue.trim(),
        session_id: sessionId,
        project_id: activeProjectId,
      },
    );

    setPatchProposal(response.data);
    setPatchStatus("Proposal ready for review. No files have been changed.");
  } catch (error: unknown) {
    const detail = axios.isAxiosError(error)
      ? String(error.response?.data?.detail ?? error.message)
      : "Could not create the patch proposal.";

    setPatchStatus(detail);
  } finally {
    setPatchBusy(false);
  }
}

async function approvePatch() {
  if (!patchProposal || patchBusy) return;
  if (!activeProjectId) { setPatchStatus("Select the project that owns this patch proposal."); return; }

  setPatchBusy(true);
  setPatchStatus("");

  try {
    const response = await authApi.post(
      `/api/patch/approve`,
      {
        proposal_id: patchProposal.proposal_id,
        session_id: sessionId,
        project_id: activeProjectId,
      },
    );

    setPatchStatus(response.data?.message ?? "Patch processing completed.");
    setPatchProposal(null);
  } catch (error: unknown) {
    const detail = axios.isAxiosError(error)
      ? String(error.response?.data?.detail ?? error.message)
      : "Could not apply the approved patch.";

    setPatchStatus(detail);
  } finally {
    setPatchBusy(false);
  }
}

async function cancelPatch() {
  if (!patchProposal || patchBusy) return;
  if (!activeProjectId) { setPatchStatus("Select the project that owns this patch proposal."); return; }

  setPatchBusy(true);

  try {
    await authApi.post(`/api/patch/cancel`, {
      proposal_id: patchProposal.proposal_id,
      session_id: sessionId,
      project_id: activeProjectId,
    });

    setPatchProposal(null);
    setPatchStatus("Proposal cancelled. No files were changed.");
  } catch (error: unknown) {
    const detail = axios.isAxiosError(error)
      ? String(error.response?.data?.detail ?? error.message)
      : "Could not cancel the proposal.";

    setPatchStatus(detail);
  } finally {
    setPatchBusy(false);
  }
}

  function handlePromptKey(
    event: KeyboardEvent<HTMLTextAreaElement>,
  ) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendMessage();
    }
  }

  function nav(label: NavItem, Icon: typeof LayoutDashboard) {
    return (
      <button
        key={label}
        type="button"
        className={`zen-nav-item ${
          activePage === label ? "active" : ""
        }`}
        onClick={() => setActivePage(label)}
      >
        <Icon size={17} strokeWidth={1.8} />
        <span>{label}</span>
      </button>
    );
  }

    useEffect(() => {
    if (!uploadMenuOpen) return;

    const handleOutsideClick = (event: MouseEvent) => {
      const target = event.target as HTMLElement;

      if (!target.closest(".zen-attach-menu-wrap")) {
        setUploadMenuOpen(false);
      }
    };

    document.addEventListener("click", handleOutsideClick);

    return () => {
      document.removeEventListener("click", handleOutsideClick);
    };
  }, [uploadMenuOpen]);
  if (authStatus === "loading") {
    return <div className="zen-auth-loading"><div className="zen-auth-spinner" /><span>Restoring your DevPilot session…</span></div>;
  }

  if (authStatus === "unauthenticated" || !authUser) {
    return <AuthScreen onLogin={handleLogin} onRegister={handleRegister} />;
  }

  return (
    <div className="zen-app">
      <input
  ref={fileInputRef}
  type="file"
  multiple
  hidden
  onChange={(event) => {
    if (event.target.files) {
      addUploadedFiles(event.target.files);
    }
    event.target.value = "";
  }}
/>

<input
  ref={folderInputRef}
  type="file"
  multiple
  hidden
  {...({ webkitdirectory: "", directory: "" } as React.InputHTMLAttributes<HTMLInputElement>)}
  onChange={(event) => {
    void handleProjectFolderUpload(event.target.files);
  }}
/>
      {sidebarOpen && (
        <aside className="zen-sidebar">
          <div className="zen-brand">
            <div className="zen-logo">
              <Sparkles size={21} />
            </div>

            <div className="zen-brand-copy">
              <strong>DevPilot</strong>
              <span>
                LOCAL AI <i>ENGINEERING</i>
              </span>
            </div>

            <button
              type="button"
              className="zen-icon-button sidebar-toggle"
              aria-label="Collapse sidebar"
              onClick={() => setSidebarOpen(false)}
            >
              <PanelLeftClose size={17} />
            </button>
          </div>

          <button
            type="button"
            className="zen-new-task"
            onClick={newTask}
          >
            <Plus size={17} />
            <span>New chat</span>
            <kbd>Ctrl K</kbd>
          </button>

          <div className="zen-nav-group">
            <div className="zen-section-label">
              QUICK ACTIONS
            </div>

            {starters.map(
              ({ icon: Icon, title, prompt: starterPrompt }) => (
                <button
                  type="button"
                  key={title}
                  className="zen-nav-item"
                  onClick={() => {
                    setPrompt(starterPrompt);
                    setActivePage("Workspace");
                  }}
                >
                  <Icon size={17} strokeWidth={1.8} />
                  <span>{title}</span>
                </button>
              ),
            )}
          </div>

          <div className="zen-nav-group">
            <div className="zen-section-label">
              YOUR WORKSPACE
            </div>

            {nav("Workspace", LayoutDashboard)}
            {nav("Conversations", MessageSquare)}
            {nav("Code review", GitPullRequest)}
            {nav("Activity history", History)}
          </div>

          <div className="zen-project-section">
            <div className="zen-project-heading">
              <span>YOUR PROJECT</span>
            </div>

            <div className="zen-project-picker">
              <button type="button" className="zen-project-root"
                onClick={() => setProjectOpen((open) => !open)} aria-expanded={projectOpen}>
                <Folder size={16} />
                <strong>{projects.find((project) => project.id === activeProjectId)?.name ?? "No project selected"}</strong>
                <ChevronDown className={projectOpen ? "" : "rotated"} size={15} />
              </button>
              {projectOpen && (
                <div className="zen-project-options">
                  {projects.map((project) => (
                    <button type="button" key={project.id}
                      className={`zen-project-option ${project.id === activeProjectId ? "active" : ""}`}
                      onClick={() => {
                        setActiveProjectId(project.id);
                        localStorage.setItem(`devpilot-project:${authUser!.id}`, project.id);
                        setProjectError("");
                        setProjectNotice("");
                      }}>
                      <Folder size={14} /><span>{project.name}</span>
                    </button>
                  ))}
                  {!projects.length && <p className="zen-project-empty">No projects yet. Upload a folder to get started.</p>}
                </div>
              )}
            </div>

            <button
            type="button"
            className="zen-sidebar-upload"
            onClick={() => folderInputRef.current?.click()}
>
            <FolderUp size={17} />
            <span>{projectBusy ? "Importing project..." : "Upload project folder"}</span>
            </button>

            {projectError && <p className="zen-project-error" role="alert">{projectError}</p>}
            {projectNotice && <p className="zen-project-notice" role="status">{projectNotice}</p>}

            {projectOpen && (
              <div className="zen-file-tree">
                {projectTree.map((entry) => (
                  <button type="button"
                    className={`zen-file-row ${entry.kind === "directory" ? "folder" : ""}`}
                    key={entry.path} title={entry.path}
                    onClick={() => setShowContext(true)}>
                    {entry.kind === "directory" ? <Folder size={15} /> : <FileCode2 size={15} />}
                    <span>{entry.path}</span>
                  </button>
                ))}
                {!projectTree.length && <p className="zen-project-empty">No files found in this project.</p>}
              </div>
            )}

            <button
              type="button"
              className="zen-add-context"
              onClick={() =>
                setShowContext((shown) => !shown)
              }
            >
              <Plus size={14} />
              Add project context
            </button>

            {showContext && (
              <div className="zen-context-note">
                <Upload size={14} />
                <span>
                  Project context is connected to the configured
                  local workspace.
                </span>
              </div>
            )}
          </div>

          <div className="zen-sidebar-bottom">
            <div className="zen-engine-card">
              <div className="zen-engine-heading">
                <span className="zen-engine-icon">
                  <Sparkles size={17} />
                </span>

                <div>
                  <strong>Agent runtime</strong>
                  <span>Local model</span>
                </div>

                <span className="zen-live-dot" />
              </div>

              <div className="zen-engine-line">
                <span>API endpoint</span>
                <b>Configured</b>
              </div>

              <div className="zen-engine-foot">
                <ShieldCheck size={13} />
                Review changes before applying
              </div>
            </div>

            {nav("Settings", Settings2)}

            <div className="zen-user-row">
              <div className="zen-avatar">{authUser.email.slice(0, 2).toUpperCase()}</div>
              <div className="zen-user-copy">
                <strong>{authUser.email}</strong>
                <span>{authUser.role === "admin" ? "Administrator" : "Signed in"}</span>
              </div>
              <button type="button" className="zen-auth-logout" onClick={() => void handleLogout()} title="Sign out" aria-label="Sign out">Sign out</button>
            </div>
          </div>
        </aside>
      )}

      <main className="zen-main">
        <header className="zen-topbar">
          <div className="zen-top-left">
            {!sidebarOpen && (
              <button
                type="button"
                className="zen-icon-button"
                aria-label="Open sidebar"
                onClick={() => setSidebarOpen(true)}
              >
                <PanelLeftOpen size={18} />
              </button>
            )}

            <div className="zen-breadcrumb">
              <span>DevPilot</span>
              <ChevronRight size={14} />
              <strong>{activePage}</strong>
            </div>

            <span className="zen-workspace-pill">
              <span className="zen-live-dot" />
              Local workspace
            </span>
          </div>

          <div className="zen-top-actions">
            <button
            type="button"
            className="zen-patch-open-button"
            onClick={() => setPatchReviewOpen((open) => !open)}
            aria-expanded={patchReviewOpen}
          >
            <GitPullRequest size={16} />
            <span>Patch Review</span>
            {patchProposal && <span className="zen-patch-pending-dot" />}
          </button>
            <button
              type="button"
              className="zen-branch-pill"
              onClick={() =>
                setActivePage("Activity history")
              }
            >
              <GitBranch size={15} />
              <span>Local project</span>
              <ChevronDown size={13} />
            </button>

            <span className="zen-top-divider" />

            <button
              type="button"
              className="zen-icon-button"
              aria-label="Search"
              onClick={() =>
                setSearchOpen((open) => !open)
              }
            >
              <Search size={17} />
            </button>

            <button
              type="button"
              className="zen-icon-button"
              aria-label="Help"
              onClick={() => setActivePage("Settings")}
            >
              <CircleHelp size={17} />
            </button>

            <button
              type="button"
              className="zen-mobile-menu zen-icon-button"
              aria-label="Toggle sidebar"
              onClick={() =>
                setSidebarOpen((open) => !open)
              }
            >
              <Menu size={18} />
            </button>
          </div>
        </header>

        {searchOpen && (
          <div className="zen-searchbar">
            <Search size={16} />

            <input
              autoFocus
              value={searchText}
              placeholder="Search this conversation…"
              onChange={(event) =>
                setSearchText(event.target.value)
              }
              onKeyDown={(event) => {
                if (event.key === "Escape") {
                  setSearchOpen(false);
                }
              }}
            />

            <kbd>ESC</kbd>

            <button
              type="button"
              className="zen-icon-button"
              aria-label="Close search"
              onClick={() => {
                setSearchOpen(false);
                setSearchText("");
              }}
            >
              <X size={15} />
            </button>
          </div>
        )}

        <div className="zen-status-banner">
          <span className="zen-banner-icon">
            <Activity size={15} />
          </span>

          <span>
            <strong>DevPilot workspace</strong>
            <i> — </i>
            AI-assisted code exploration with developer-controlled
            changes.
          </span>

          <span className="zen-banner-status">
            <span className="zen-live-dot" />
            API endpoint configured
          </span>
        </div>

        {activePage === "Workspace" ? (
          <div className="zen-content-grid">
            <section className="zen-chat-panel">
              {!hasConversation ? (
                <div className="zen-welcome">
                  <div className="zen-eyebrow">
                    <span className="zen-eyebrow-icon">
                      <WandSparkles size={14} />
                    </span>
                    YOUR ENGINEERING COPILOT
                  </div>

                  <h1>
                    Make your next
                    <br />
                    <span>breakthrough.</span>
                  </h1>

                  <p className="zen-welcome-copy">
                    A thoughtful AI partner for understanding code,
                    tracing bugs, and shipping better software —
                    with you in control.
                  </p>

                  <div className="zen-welcome-meta">
                    <span>
                      <ShieldCheck size={14} />
                      Evidence-first reasoning
                    </span>
                    <span>
                      <Zap size={14} />
                      Agentic workflows
                    </span>
                    <span>
                      <CheckCircle2 size={14} />
                      Human-reviewed changes
                    </span>
                  </div>

                  <div className="zen-starter-grid">
                    {starters.map(
                      ({
                        icon: Icon,
                        title,
                        detail,
                        prompt: starterPrompt,
                      }) => (
                        <button
                          type="button"
                          key={title}
                          className="zen-starter-card"
                          onClick={() =>
                            setPrompt(starterPrompt)
                          }
                        >
                          <div className="zen-starter-top">
                            <span className="zen-starter-icon">
                              <Icon size={18} />
                            </span>
                            <ArrowUpRight
                              size={16}
                              className="zen-starter-arrow"
                            />
                          </div>

                          <strong>{title}</strong>
                          <span>{detail}</span>
                        </button>
                      ),
                    )}
                  </div>

                  <div className="zen-suggestion-row">
                    <Sparkles size={15} />
                    <span>
                      Start with a goal. DevPilot will help you
                      find the next step.
                    </span>
                  </div>
                </div>
              ) : (
                <div className="zen-conversation">
                  <div className="zen-conversation-head">
                    <div className="zen-conversation-mark">
                      <MessageSquare size={16} />
                    </div>

                    <div>
                      <strong>Workspace conversation</strong>
                      <span>
                        {userMessages} user{" "}
                        {userMessages === 1 ? "message" : "messages"}
                        {" · Session active"}
                      </span>
                    </div>

                    <button
                      type="button"
                      className="zen-icon-button"
                      onClick={newTask}
                      title="New chat"
                    >
                      <Plus size={17} />
                    </button>
                  </div>

                  <div className="zen-messages">
                    {messages
                      .filter(
                        (message) =>
                          !searchText ||
                          message.text
                            .toLowerCase()
                            .includes(searchText.toLowerCase()),
                      )
                      .map((message, index) => (
                        <div
                          className={`zen-message ${message.role}`}
                          key={`${index}-${message.role}`}
                        >
                          <div
                            className={`zen-message-avatar ${message.role}`}
                          >
                            {message.role === "user" ? (
                              "You"
                            ) : (
                              <Sparkles size={16} />
                            )}
                          </div>

                          <div className="zen-message-content">
                            <div className="zen-message-meta">
                              <strong>
                                {message.role === "user"
                                  ? "You"
                                  : "DevPilot"}
                              </strong>
                              <span>
                                {message.role === "user"
                                  ? "Your message"
                                  : "Agent response"}
                              </span>
                            </div>

                            <p>{message.text}</p>
                          </div>
                        </div>
                      ))}

                    {isSending && (
                      <div className="zen-message assistant">
                        <div className="zen-message-avatar assistant">
                          <Sparkles size={16} />
                        </div>

                        <div className="zen-message-content">
                          <div className="zen-message-meta">
                            <strong>DevPilot</strong>
                            <span>Working on your request</span>
                          </div>

                          <div className="zen-thinking">
                            <LoaderCircle
                              size={15}
                              className="zen-spin"
                            />
                            Inspecting context and reasoning…
                          </div>
                        </div>
                      </div>
                    )}

                    {apiError && (
                      <div className="zen-error" role="alert">
                        <ShieldCheck size={16} />
                        <span>{apiError}</span>
                        <button
                          type="button"
                          aria-label="Dismiss error"
                          onClick={() => setApiError("")}
                        >
                          <X size={14} />
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}
              
              {patchReviewOpen && (
                <div
                  className="zen-patch-window"
                  style={
                    patchWindowPosition
                      ? {
                          left: patchWindowPosition.left,
                          top: patchWindowPosition.top,
                        }
                      : undefined
                  }
                >
                  <div
                    className="zen-patch-window-header"
                    onPointerDown={startPatchDrag}
                    onPointerMove={movePatchWindow}
                    onPointerUp={(event) => {
                      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
                        event.currentTarget.releasePointerCapture(event.pointerId);
                      }
                    }}
                    onPointerCancel={(event) => {
                      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
                        event.currentTarget.releasePointerCapture(event.pointerId);
                      }
                    }}
                  >
                    <div className="zen-patch-window-title">
                      <GitPullRequest size={18} />
                      <div>
                        <strong>Patch Review</strong>
                        <span>Review changes before applying</span>
                      </div>
                    </div>

                    <button
                      type="button"
                      className="zen-icon-button"
                      aria-label="Close Patch Review"
                      onClick={() => setPatchReviewOpen(false)}
                    >
                      <X size={17} />
                    </button>
                  </div>

                  <div className="zen-patch-window-body">
                    <label htmlFor="patch-file-path">
                      Project-relative file path
                    </label>
                    <input
                      id="patch-file-path"
                      value={patchFilePath}
                      onChange={(event) => setPatchFilePath(event.target.value)}
                      placeholder="app/example.py"
                      disabled={patchBusy}
                    />

                    <label htmlFor="patch-issue">Describe the issue</label>
                    <textarea
                      id="patch-issue"
                      value={patchIssue}
                      onChange={(event) => setPatchIssue(event.target.value)}
                      placeholder="Describe the bug and expected behavior..."
                      disabled={patchBusy}
                      rows={4}
                    />

                    <button
                      type="button"
                      className="zen-patch-generate-button"
                      onClick={() => void createPatchProposal()}
                      disabled={
                        patchBusy || !patchFilePath.trim() || !patchIssue.trim()
                      }
                    >
                      {patchBusy ? "Processing..." : "Generate proposal"}
                    </button>

                    {patchProposal && (
                      <section className="zen-patch-diff">
                        <h4>Proposed diff — not applied</h4>
                        <p>File: {patchProposal.file_path}</p>
                        <pre>{patchProposal.diff}</pre>

                        <div className="zen-patch-actions">
                          <button
                            type="button"
                            onClick={() => void approvePatch()}
                            disabled={patchBusy}
                          >
                            {patchBusy ? "Processing..." : "Approve and apply"}
                          </button>

                          <button
                            type="button"
                            onClick={() => void cancelPatch()}
                            disabled={patchBusy}
                          >
                            Cancel proposal
                          </button>
                        </div>
                      </section>
                    )}

                    {patchStatus && (
                      <p className="zen-patch-status" role="status">
                        {patchStatus}
                      </p>
                    )}
                  </div>
                </div>
              )}

              <div className="zen-composer-wrap">
                <div className="zen-composer">
                  

  
<div className="zen-attach-menu-wrap">
  <button
    type="button"
    className="zen-plus-button"
    aria-label="Attach files and images"
    aria-expanded={uploadMenuOpen}
    onClick={() => setUploadMenuOpen((open: boolean) => !open)}
  >
    <Plus size={20} />
  </button>

  {uploadMenuOpen && (
    <div className="zen-attach-dropdown">
      <button
        type="button"
        className="zen-attach-option"
        onClick={() => {
          setUploadMenuOpen(false);
          fileInputRef.current?.click();
        }}
      >
        <Paperclip size={18} />
        <span>Attach files &amp; images</span>
      </button>
    </div>
  )}
</div>

{uploadError && (
  <p className="zen-upload-error" role="alert">
    {uploadError}
  </p>
)}

{uploadedItems.length > 0 && (
  <div className="zen-upload-list">
    {uploadedItems.map((item) => (
      <div className="zen-upload-item" key={item.id}>
        {item.previewUrl ? (
          <img
            className="zen-upload-thumbnail"
            src={item.previewUrl}
            alt={item.file.name}
          />
        ) : (
          <span className="zen-upload-file-icon">
            <FileText size={20} />
          </span>
        )}

        <span className="zen-upload-details">
          <strong>{item.file.name}</strong>
          <small>{formatFileSize(item.file.size)}</small>
        </span>

        <button
          type="button"
          className="zen-upload-remove"
          aria-label={`Remove ${item.file.name}`}
          onClick={() => removeUploadedItem(item.id)}
        >
          <X size={15} />
        </button>
      </div>
    ))}
  </div>
)}


                  <textarea
                    value={prompt}
                    onChange={(event) =>
                      setPrompt(event.target.value)
                    }
                    onKeyDown={handlePromptKey}
                    placeholder="Ask DevPilot to understand, debug, or improve your code…"
                    rows={2}
                    aria-label="Message DevPilot"
                  />

                  <div className="zen-composer-footer">
                    <div className="zen-composer-left">
                      <button
                        type="button"
                        className="zen-composer-option"
                        onClick={() =>
                          setShowContext((shown) => !shown)
                        }
                      >
                        <Plus size={15} />
                        Context
                      </button>

                      <span className="zen-composer-sep" />

                      <span className="zen-model-chip">
                        <span className="zen-model-dot" />
                        Configured local model
                      </span>
                    </div>

                    <div className="zen-composer-right">
                      <span className="zen-enter-hint">
                        Shift + Enter for new line
                      </span>

                      <button
                        type="button"
                        className="zen-send-button"
                        disabled={!prompt.trim() || isSending}
                        onClick={() => void sendMessage()}
                      >
                        {isSending ? (
                          <LoaderCircle
                            size={16}
                            className="zen-spin"
                          />
                        ) : (
                          <Send size={15} />
                        )}

                        <span>
                          {isSending ? "Working" : "Send"}
                        </span>
                      </button>
                    </div>
                  </div>
                </div>

                <div className="zen-composer-note">
                  <ShieldCheck size={13} />
                  <span>
                    Review changes before applying. Your workspace
                    controls remain in charge.
                  </span>
                  <span className="zen-note-shortcut">
                    <Command size={12} />
                    Enter
                  </span>
                </div>
              </div>
              
{showContext && (
  <div className="zen-context-panel">
    <div className="zen-context-header">
      <div>
        <h3>Context settings</h3>
        <p>Choose what DevPilot should consider for your task.</p>
      </div>
      <button
        type="button"
        className="zen-context-close"
        aria-label="Close context settings"
        onClick={() => setShowContext(false)}
      >
        <X size={17} />
      </button>
    </div>

    <label className="zen-context-option">
      <input type="checkbox" defaultChecked />
      <span className="zen-context-option-icon">
        <Files size={18} />
      </span>
      <span className="zen-context-option-copy">
        <strong>Project overview</strong>
        <small>Project structure, languages, frameworks, and dependencies.</small>
      </span>
    </label>

    <label className="zen-context-option">
      <input type="checkbox" defaultChecked />
      <span className="zen-context-option-icon">
        <FileText size={18} />
      </span>
      <span className="zen-context-option-copy">
        <strong>Relevant source files</strong>
        <small>Use related code files to understand the task.</small>
      </span>
    </label>

    <label className="zen-context-option">
      <input type="checkbox" defaultChecked />
      <span className="zen-context-option-icon">
        <Paperclip size={18} />
      </span>
      <span className="zen-context-option-copy">
        <strong>Attached files &amp; images</strong>
        <small>Reference uploaded documents, screenshots, and logs.</small>
      </span>
    </label>

    <div className="zen-context-instructions">
      <label htmlFor="zen-custom-instructions">
        Custom instructions
      </label>
      <textarea
        id="zen-custom-instructions"
        rows={3}
        placeholder="e.g. Use Java 21, follow existing code style, and explain changes before applying them."
      />
    </div>

    <p className="zen-context-footnote">
      <ShieldCheck size={14} />
      These are display controls for now; context selection is not yet connected to the AI backend.
    </p>
  </div>
)}

            </section>

            <aside className="zen-history-panel">
              <div className="zen-history-heading">
                <div>
                  <MessageSquare size={17} />
                  <strong>Conversations</strong>
                </div>
                <span>{conversations.length}</span>
              </div>

              <button type="button" className="zen-history-new" onClick={() => void newTask()} disabled={isSending}>
                <Plus size={16} />
                <span>New conversation</span>
              </button>

              <label className="zen-history-search">
                <Search size={15} />
                <input
                  value={historySearch}
                  onChange={(event) => setHistorySearch(event.target.value)}
                  placeholder="Search conversations"
                  aria-label="Search conversations"
                />
                {historySearch && (
                  <button type="button" onClick={() => setHistorySearch("")} aria-label="Clear search">
                    <X size={13} />
                  </button>
                )}
              </label>

              <div className="zen-history-list">
                {historyLoading && conversations.length === 0 ? (
                  <div className="zen-history-empty"><LoaderCircle size={16} className="zen-spin" /> Loading history…</div>
                ) : conversations.filter((item) => `${item.title} ${item.preview}`.toLowerCase().includes(historySearch.toLowerCase())).length === 0 ? (
                  <div className="zen-history-empty">No conversations found.</div>
                ) : (
                  conversations
                    .filter((item) => `${item.title} ${item.preview}`.toLowerCase().includes(historySearch.toLowerCase()))
                    .map((item) => (
                      <div className={`zen-history-item ${activeConversationId === item.id ? "active" : ""}`} key={item.id}>
                        {renamingConversationId === item.id ? (
                          <form className="zen-history-rename" onSubmit={(event) => { event.preventDefault(); void renameConversation(item.id); }}>
                            <input value={renameValue} onChange={(event) => setRenameValue(event.target.value)} autoFocus maxLength={120} />
                            <button type="submit" aria-label="Save title"><Check size={14} /></button>
                            <button type="button" aria-label="Cancel rename" onClick={() => setRenamingConversationId(null)}><X size={14} /></button>
                          </form>
                        ) : (
                          <>
                            <button type="button" className="zen-history-select" onClick={() => { void loadConversation(item.id); setActivePage("Workspace"); }}>
                              <span className="zen-history-item-title">{item.title}</span>
                              <span className="zen-history-preview">{item.preview || "No messages yet"}</span>
                              <span className="zen-history-date">{new Date(item.updated_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</span>
                            </button>
                            <div className="zen-history-actions">
                              <button type="button" title="Rename conversation" aria-label="Rename conversation" onClick={() => { setRenamingConversationId(item.id); setRenameValue(item.title); }}><MoreHorizontal size={15} /></button>
                              <button type="button" title="Delete conversation" aria-label="Delete conversation" onClick={() => void deleteConversation(item.id)}><X size={14} /></button>
                            </div>
                          </>
                        )}
                      </div>
                    ))
                )}
              </div>

              <div className="zen-history-footer">
                <ShieldCheck size={14} />
                <span>Your history is private to your account and saved in PostgreSQL.</span>
              </div>
            </aside>
          </div>
        ) : activePage === "Conversations" ? (
          <section className="zen-page-placeholder">
            <MessageSquare size={24} />
            <h2>Conversations</h2>
            <p>
              Your saved conversations are available in the history panel beside the workspace. Select any conversation to continue where you left off.
            </p>
            <button
              type="button"
              className="zen-new-task"
              onClick={newTask}
            >
              <Plus size={16} />
              Start a new chat
            </button>
          </section>
        ) : activePage === "Code review" ? (
          <section className="zen-page-placeholder">
            <GitPullRequest size={24} />
            <h2>Code Review</h2>
            <p>
              Ask DevPilot to inspect your project and explain
              potential code quality issues with evidence.
            </p>
            <button
              type="button"
              className="zen-new-task"
              onClick={() => {
                setActivePage("Workspace");
                setPrompt(starters[2].prompt);
              }}
            >
              <GitPullRequest size={16} />
              Prepare code review request
            </button>
          </section>
        ) : activePage === "Activity history" ? (
          <section className="zen-page-placeholder">
            <History size={24} />
            <h2>Activity History</h2>
            <p>
              Detailed execution history is not yet recorded.
              Your current conversation remains available in Workspace.
            </p>
            <button
              type="button"
              className="zen-new-task"
              onClick={() => setActivePage("Workspace")}
            >
              <MessageSquare size={16} />
              Return to workspace
            </button>
          </section>
        ) : (
          <section className="zen-page-placeholder">
            <Settings2 size={24} />
            <h2>Settings</h2>
            <p>
              DevPilot uses the local API endpoint configured
              for this frontend.
            </p>
            <div className="zen-runtime-row">
              <span>API endpoint</span>
              <strong>{API_BASE_URL}</strong>
            </div>
            <button
              type="button"
              className="zen-new-task"
              onClick={() => setActivePage("Workspace")}
            >
              Return to workspace
            </button>
          </section>
        )}

        <footer className="zen-statusbar">
          <div>
            <span>
              <span className="zen-live-dot" />
              Workspace ready
            </span>
            <span>
              <GitBranch size={13} />
              Local project
            </span>
          </div>

          <div>
            <span>
              <ShieldCheck size={13} />
              Developer-controlled workflow
            </span>
            <span>
              <Clock3 size={13} />
              {isSending ? "Agent working…" : "Standing by"}
            </span>
          </div>
        </footer>
      </main>
    </div>
  );
}

export default App;
