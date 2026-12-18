import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { FileCode2, Folder, MessageSquare, Plus, Search, SunMoon, type LucideIcon } from "lucide-react";
import { displayTitle, isAnalysis } from "../lib/analyses";
import { plainPreview } from "../lib/format";
import { navigate } from "../lib/router";
import { useWorkspace } from "../state/workspace";
import { NAV_ENTRIES } from "./navigation";

type Command = { id: string; group: string; label: string; detail?: string; icon: LucideIcon; run: () => void };

const PER_GROUP = 6;

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const workspace = useWorkspace();
  const { projects, project, selectProject, conversations, openConversation, tree, preferences, setPreference } = workspace;
  const [query, setQuery] = useState("");
  const [cursor, setCursor] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const listId = useId();

  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
    return () => element?.close();
  }, []);

  const results = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const commands: Command[] = [
      { id: "new", group: "Actions", label: "Start a new chat", icon: Plus, run: () => { openConversation(null); navigate("workspace"); } },
      { id: "theme", group: "Actions", label: `Switch to ${preferences.theme === "light" ? "dark" : "light"} theme`, icon: SunMoon, run: () => setPreference("theme", preferences.theme === "light" ? "dark" : "light") },
      ...NAV_ENTRIES.map((entry) => ({ id: `${entry.page}/${entry.part ?? ""}`, group: "Go to", label: entry.label, icon: entry.icon, run: () => navigate(entry.page, ...(entry.part ? [entry.part] : [])) })),
      ...projects.filter((item) => item.id !== project?.id).map((item) => ({ id: item.id, group: "Switch project", label: item.name, icon: Folder, run: () => selectProject(item.id) })),
      ...(conversations.data ?? []).filter((item) => !isAnalysis(item.title)).map((item) => ({
        id: item.id, group: "Conversations", label: displayTitle(item.title), detail: plainPreview(item.preview), icon: MessageSquare,
        run: () => { openConversation(item.id); navigate("workspace"); },
      })),
      ...(needle ? (tree.data?.items ?? []).filter((item) => item.kind === "file").map((item) => ({
        id: item.path, group: "Files", label: item.path, icon: FileCode2, run: () => navigate("files", item.path),
      })) : []),
    ];
    const seen = new Map<string, number>();
    return commands.filter((command) => {
      if (needle && !command.label.toLowerCase().includes(needle)) return false;
      const count = (seen.get(command.group) ?? 0) + 1;
      seen.set(command.group, count);
      return count <= (command.group === "Go to" ? 20 : PER_GROUP);
    });
  }, [query, projects, project, conversations.data, tree.data, preferences.theme, setPreference, selectProject, openConversation]);

  const active = Math.min(cursor, results.length - 1);

  function choose(command: Command | undefined) {
    if (!command) return;
    onClose();
    command.run();
  }

  function onKeyDown(event: KeyboardEvent) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && results.length) {
      event.preventDefault();
      const next = (active + step + results.length) % results.length;
      setCursor(next);
      document.getElementById(`${listId}-${next}`)?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(results[active]);
    }
  }

  return (
    <dialog ref={dialog} className="palette" aria-label="Search or run a command"
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onPointerDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="palette-body">
        <div className="palette-input">
          <Search size={17} aria-hidden />
          <input autoFocus value={query} placeholder="Find a page, project, conversation or file" role="combobox" aria-expanded aria-controls={listId}
            aria-activedescendant={results.length ? `${listId}-${active}` : undefined} aria-label="Search"
            onChange={(event) => { setQuery(event.target.value); setCursor(0); }} onKeyDown={onKeyDown} />
          <kbd>Esc</kbd>
        </div>
        <div className="palette-list" role="listbox" id={listId} aria-label="Results">
          {results.map((command, index) => (
            <div key={`${command.group}-${command.id}`}>
              {results[index - 1]?.group !== command.group && <p className="palette-group">{command.group}</p>}
              <button type="button" role="option" id={`${listId}-${index}`} tabIndex={-1} aria-selected={index === active}
                onPointerMove={() => setCursor(index)} onClick={() => choose(command)}>
                <command.icon size={16} aria-hidden /><span className="truncate">{command.label}</span>{command.detail && <small className="truncate">{command.detail}</small>}
              </button>
            </div>
          ))}
          {!results.length && <p className="palette-empty">Nothing matches “{query}”.</p>}
        </div>
      </div>
    </dialog>
  );
}
