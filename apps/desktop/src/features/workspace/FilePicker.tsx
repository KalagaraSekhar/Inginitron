import { useState } from "react";
import { useWorkspace } from "../../state/workspace";
import { Button, SearchInput } from "../../ui/controls";
import { Dialog, ErrorState, Skeleton } from "../../ui/feedback";

const LIMIT = 200;

export function FilePicker({ selected, onChange, onClose }: { selected: string[]; onChange: (files: string[]) => void; onClose: () => void }) {
  const { tree } = useWorkspace();
  const [query, setQuery] = useState("");
  const files = (tree.data?.items ?? []).filter((item) => item.kind === "file");
  const matches = files.filter((item) => item.path.toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <Dialog title="Point the agent at project files" onClose={onClose}
      description="Their paths are added to your message and the agent is asked to read them first."
      footer={<Button variant="primary" onClick={onClose}>{selected.length ? `Use ${selected.length} selected` : "Done"}</Button>}>
      <SearchInput label="Filter files" value={query} onChange={setQuery} />
      {tree.error && <ErrorState message={tree.error} onRetry={tree.reload} />}
      {tree.loading && !tree.data ? <Skeleton rows={6} /> : (
        <div className="picker" role="group" aria-label="Files">
          {matches.slice(0, LIMIT).map((item) => (
            <label key={item.path}>
              <input type="checkbox" checked={selected.includes(item.path)} onChange={(event) => onChange(event.target.checked ? [...selected, item.path] : selected.filter((path) => path !== item.path))} />
              <span className="truncate">{item.path}</span>
            </label>
          ))}
          {!matches.length && <p className="muted">{files.length ? "No file matches that filter." : "This project has no files yet."}</p>}
          {matches.length > LIMIT && <p className="muted">Showing the first {LIMIT} of {matches.length.toLocaleString()}. Filter to narrow the list.</p>}
        </div>
      )}
    </Dialog>
  );
}
