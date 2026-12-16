import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { ArrowUp, FileCode2, FileText, Paperclip, ScrollText, X } from "lucide-react";
import { MAX_MESSAGE_CHARS } from "../../api/conversations";
import { errorMessage } from "../../api/errors";
import { composeMessage } from "../../lib/compose";
import { formatBytes } from "../../lib/format";
import { useWorkspace, type Attachment } from "../../state/workspace";
import { Button, IconButton, Textarea } from "../../ui/controls";
import { Dialog } from "../../ui/feedback";
import { FilePicker } from "./FilePicker";

export function Composer() {
  const { draft, setDraft, instructions, preferences, sendMessage, runs, conversationId, notify, online } = useWorkspace();
  const [picking, setPicking] = useState(false);
  const [editing, setEditing] = useState(false);
  const [starting, setStarting] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const upload = useRef<HTMLInputElement>(null);

  const message = composeMessage(draft, instructions);
  const over = message.length - MAX_MESSAGE_CHARS;
  const running = runs.some((run) => run.conversationId === conversationId && run.status === "running");
  const blocked = !draft.text.trim() || over > 0 || running || starting;

  useEffect(() => {
    const element = input.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 220)}px`;
  }, [draft.text]);

  async function send() {
    if (blocked) return;
    setStarting(true);
    try {
      await sendMessage(message, draft.text);
      setDraft({ text: "", files: [], attachments: [] });
    } catch (error) {
      notify("error", errorMessage(error, "The message could not be sent."));
    } finally {
      setStarting(false);
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    const modifier = event.ctrlKey || event.metaKey;
    if (preferences.sendKey === "enter" ? !event.shiftKey : modifier) {
      event.preventDefault();
      void send();
    }
  }

  async function attach(list: FileList) {
    const added: Attachment[] = [];
    const refused: string[] = [];
    for (const file of list) {
      const text = file.size <= MAX_MESSAGE_CHARS * 4 && !file.type.startsWith("image/") ? await file.text() : null;
      if (text === null || text.includes("\u0000") || text.includes("�")) refused.push(file.name);
      else added.push({ id: crypto.randomUUID(), name: file.name, size: file.size, text });
    }
    if (added.length) setDraft({ attachments: [...draft.attachments, ...added] });
    if (refused.length) notify("error", `Not attached: ${refused.join(", ")}. The chat API accepts text only, up to ${MAX_MESSAGE_CHARS.toLocaleString()} characters in total.`);
  }

  return (
    <div className="composer-wrap">
      <div className="composer">
        {(draft.files.length > 0 || draft.attachments.length > 0) && (
          <ul className="chips" aria-label="Context sent with this message">
            {draft.files.map((path) => (
              <li key={path}><FileCode2 size={13} aria-hidden /><span className="truncate" title={path}>{path}</span>
                <button type="button" aria-label={`Remove ${path}`} onClick={() => setDraft({ files: draft.files.filter((item) => item !== path) })}><X size={13} aria-hidden /></button></li>
            ))}
            {draft.attachments.map((file) => (
              <li key={file.id}><FileText size={13} aria-hidden /><span className="truncate">{file.name}</span><small>{formatBytes(file.size)}</small>
                <button type="button" aria-label={`Remove ${file.name}`} onClick={() => setDraft({ attachments: draft.attachments.filter((item) => item.id !== file.id) })}><X size={13} aria-hidden /></button></li>
            ))}
          </ul>
        )}
        <textarea id="composer-input" ref={input} rows={2} value={draft.text} aria-label="Message" placeholder="Describe what to understand, debug or change"
          onChange={(event) => setDraft({ text: event.target.value })} onKeyDown={onKeyDown} />
        <div className="composer-bar">
          <Button size="sm" variant="ghost" icon={FileCode2} onClick={() => setPicking(true)}>Project files</Button>
          <Button size="sm" variant="ghost" icon={Paperclip} onClick={() => upload.current?.click()}>Attach text</Button>
          <Button size="sm" variant="ghost" icon={ScrollText} onClick={() => setEditing(true)}>{instructions.trim() ? "Instructions on" : "Instructions"}</Button>
          <span className={`push tabular ${over > 0 ? "over" : "muted"}`}>
            {over > 0 ? `${over.toLocaleString()} characters too long` : message.length > MAX_MESSAGE_CHARS / 2 ? `${message.length.toLocaleString()} / ${MAX_MESSAGE_CHARS.toLocaleString()}` : ""}
          </span>
          <IconButton className="send" icon={ArrowUp} label={running ? "Waiting for the current reply" : "Send"} tip="left" disabled={blocked} onClick={() => void send()} />
        </div>
      </div>
      <p className="composer-note">{online === false ? "The API is unreachable, so messages can't be delivered right now." : `${preferences.sendKey === "enter" ? "Enter sends, Shift+Enter adds a line." : "Ctrl+Enter sends, Enter adds a line."} Chat can't change files; changes go through patch review.`}</p>
      <input ref={upload} type="file" multiple hidden onChange={(event) => { if (event.target.files?.length) void attach(event.target.files); event.target.value = ""; }} />
      {picking && <FilePicker selected={draft.files} onChange={(files) => setDraft({ files })} onClose={() => setPicking(false)} />}
      {editing && <InstructionsDialog onClose={() => setEditing(false)} />}
    </div>
  );
}

export function InstructionsDialog({ onClose }: { onClose: () => void }) {
  const { instructions, setInstructions, project, notify } = useWorkspace();
  const [text, setText] = useState(instructions);
  return (
    <Dialog title={`Instructions for ${project?.name ?? "this project"}`} onClose={onClose}
      description="Added to the end of every message you send in this project. Saved in this browser only."
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" onClick={() => { setInstructions(text.trim()); notify("success", "Instructions saved."); onClose(); }}>Save instructions</Button></>}>
      <Textarea aria-label="Instructions" rows={6} maxLength={2000} value={text} onChange={(event) => setText(event.target.value)} placeholder="Example: Use Java 21, follow the existing code style, and cite file paths." />
    </Dialog>
  );
}
