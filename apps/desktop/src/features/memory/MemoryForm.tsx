import { useState, type FormEvent } from "react";
import { createMemory, MEMORY_TYPES, updateMemory, type EvidenceSource, type Memory, type MemoryType } from "../../api/memories";
import { errorMessage } from "../../api/errors";
import { displayTitle } from "../../lib/analyses";
import { useWorkspace } from "../../state/workspace";
import { Button, Field, Input, Segmented, Select, Textarea } from "../../ui/controls";
import { Dialog, Notice } from "../../ui/feedback";
import { TYPE_LABELS } from "./labels";

type Initial = { content?: string; conversationId?: string; source?: EvidenceSource; projectId?: string | null };
const SOURCES: { id: EvidenceSource; label: string }[] = [
  { id: "conversation", label: "A conversation" }, { id: "repository", label: "Repository source" },
  { id: "tool_result", label: "A tool result" }, { id: "manual", label: "My own knowledge" },
];

/** Creates a candidate, or edits one when `memory` is given. */
export function MemoryForm({ memory, initial = {}, onClose, onSaved }: { memory?: Memory; initial?: Initial; onClose: () => void; onSaved?: (memory: Memory) => void }) {
  const { project, conversations, notify } = useWorkspace();
  const [scope, setScope] = useState<"project" | "user">(initial.projectId === null || !project ? "user" : "project");
  const [type, setType] = useState<MemoryType>(memory?.memory_type ?? "architecture");
  const [content, setContent] = useState(memory?.content ?? initial.content ?? "");
  const [confidence, setConfidence] = useState(memory?.confidence ?? 0.8);
  const [source, setSource] = useState<EvidenceSource>(initial.source ?? "conversation");
  const [support, setSupport] = useState("");
  const [conversationId, setConversationId] = useState(initial.conversationId ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const length = content.trim().replace(/\s+/g, " ").length;
  const needsConversation = !memory && scope === "project";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      let saved: Memory;
      if (memory) {
        saved = await updateMemory(memory.id, { content, memory_type: type, confidence });
        notify("success", "Candidate updated.");
      } else {
        const result = await createMemory({ type, content, confidence, source, support: support.trim(), projectId: scope === "project" ? project!.id : null, conversationId: conversationId || null });
        saved = result.memory;
        notify(result.disposition === "conflict_candidate" ? "info" : "success", result.disposition === "conflict_candidate"
          ? "Saved as a candidate, but it may contradict an active memory. Review it before using it." : "Saved as a candidate. Activate it when you've checked it.");
      }
      onSaved?.(saved);
      onClose();
    } catch (caught) {
      setError(errorMessage(caught, "The memory could not be saved."));
      setBusy(false);
    }
  }

  return (
    <Dialog title={memory ? "Edit candidate" : "Save engineering memory"} onClose={onClose} locked={busy}
      description={memory ? undefined : "New memories start as candidates. Activate one after you've checked it."}>
      <form className="form" onSubmit={(event) => void submit(event)}>
        {!memory && project && (
          <Segmented label="Where it applies" value={scope} onChange={setScope} items={[{ id: "project", label: project.name }, { id: "user", label: "All my projects" }]} />
        )}
        <Field label="What should be remembered" hint={`${length} of 24 to 1,200 characters. State one durable fact.`}>
          {(ids) => <Textarea {...ids} required rows={5} value={content} onChange={(event) => setContent(event.target.value)} />}
        </Field>
        <div className="form-row">
          <Field label="Type">{(ids) => <Select {...ids} value={type} onChange={(event) => setType(event.target.value as MemoryType)}>{MEMORY_TYPES.map((item) => <option key={item} value={item}>{TYPE_LABELS[item]}</option>)}</Select>}</Field>
          <Field label={`Confidence: ${Math.round(confidence * 100)}%`}>{(ids) => <input {...ids} className="range" type="range" min={0.5} max={1} step={0.05} value={confidence} onChange={(event) => setConfidence(Number(event.target.value))} />}</Field>
        </div>
        {!memory && (
          <>
            <div className="form-row">
              <Field label="Evidence">{(ids) => <Select {...ids} value={source} onChange={(event) => setSource(event.target.value as EvidenceSource)}>{SOURCES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</Select>}</Field>
              <Field label={needsConversation ? "Source conversation" : "Source conversation (optional)"}>
                {(ids) => (
                  <Select {...ids} required={needsConversation} value={conversationId} onChange={(event) => setConversationId(event.target.value)}>
                    <option value="">{needsConversation ? "Choose one" : "None"}</option>
                    {(conversations.data ?? []).map((item) => <option key={item.id} value={item.id}>{displayTitle(item.title)}</option>)}
                  </Select>
                )}
              </Field>
            </div>
            <Field label="Where the evidence is (optional)" hint="For example a file and line. Text containing words like “password”, “token” or “secret” is refused by the server.">
              {(ids) => <Input {...ids} maxLength={1000} value={support} onChange={(event) => setSupport(event.target.value)} />}
            </Field>
          </>
        )}
        {needsConversation && !conversations.data?.length && <Notice>A project memory must point to a conversation in this project. Start one first, or save this for all your projects.</Notice>}
        {error && <Notice tone="danger">{error}</Notice>}
        <footer className="form-foot"><Button onClick={onClose} disabled={busy}>Cancel</Button><Button type="submit" variant="primary" busy={busy} disabled={length < 24 || length > 1200}>{memory ? "Save changes" : "Save candidate"}</Button></footer>
      </form>
    </Dialog>
  );
}
