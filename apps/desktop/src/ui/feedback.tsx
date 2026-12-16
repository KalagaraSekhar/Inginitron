import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, X, type LucideIcon } from "lucide-react";
import { errorMessage } from "../api/errors";
import type { Toast } from "../state/workspace";
import { duration } from "../lib/format";
import { Button, IconButton } from "./controls";

export type Tone = "neutral" | "understand" | "engineer" | "validate" | "success" | "warning" | "danger";

export const Badge = ({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) => <span className={`badge tone-${tone}`}>{children}</span>;

export function Status({ tone, pulse = false, children }: { tone: Tone; pulse?: boolean; children: ReactNode }) {
  return <span className={`status tone-${tone}`}><i className={pulse ? "dot pulse" : "dot"} aria-hidden />{children}</span>;
}

export type Evidence = "agent" | "static" | "verified" | "record";

const EVIDENCE: Record<Evidence, { label: string; detail: string }> = {
  agent: { label: "AI response, not verified", detail: "Written by the model. Check it against the source before acting on it." },
  static: { label: "Static analysis, relayed by the agent", detail: "Read from source text without running it. The agent repeated the tool's output, so compare it with the full reply." },
  verified: { label: "Verified by sandbox tests", detail: "The server ran the test suite and returned this result directly." },
  record: { label: "Saved record", detail: "Read directly from the INGINITRON API." },
};

/** How far a statement on screen can be trusted: the ring fills as evidence gets stronger. */
export function EvidenceMark({ level, label }: { level: Evidence; label?: string }) {
  const { label: text, detail } = EVIDENCE[level];
  return (
    <span className={`evidence evidence-${level}`} title={detail}>
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
        <circle cx="6" cy="6" r="4.75" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray={level === "agent" ? "2.2 1.5" : undefined} />
        {level === "static" && <path d="M6 1.25a4.75 4.75 0 0 0 0 9.5z" fill="currentColor" />}
        {(level === "verified" || level === "record") && <circle cx="6" cy="6" r="3" fill="currentColor" />}
      </svg>
      {label ?? text}
    </span>
  );
}

export function Notice({ tone = "neutral", title, children, action }: { tone?: "neutral" | "warning" | "danger" | "success"; title?: string; children?: ReactNode; action?: ReactNode }) {
  const Icon = tone === "success" ? CheckCircle2 : tone === "neutral" ? Info : AlertTriangle;
  return (
    <div className={`notice notice-${tone}`} role={tone === "danger" ? "alert" : undefined}>
      <Icon size={16} aria-hidden />
      <div>{title && <strong>{title}</strong>}{children && <div>{children}</div>}</div>
      {action && <div className="notice-action">{action}</div>}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <Icon size={22} aria-hidden />
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action && <div className="empty-action">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <Notice tone="danger" action={onRetry && <Button size="sm" onClick={onRetry}>Try again</Button>}>{message}</Notice>;
}

export function Skeleton({ rows = 3, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div className="skeleton" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, index) => <span key={index} style={{ width: `${92 - ((index * 17) % 40)}%` }} />)}
    </div>
  );
}

export function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span className="tabular">{duration(now - since)}</span>;
}

export function ToastRegion({ toasts, onDismiss }: { toasts: Toast[]; onDismiss: (id: string) => void }) {
  return (
    <div className="toasts" aria-live="polite" aria-relevant="additions">
      {toasts.map((toast) => <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />)}
    </div>
  );
}

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: string) => void }) {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (held) return;
    const timer = setTimeout(() => onDismiss(toast.id), toast.tone === "error" ? 10_000 : 5_000);
    return () => clearTimeout(timer);
  }, [held, toast.id, toast.tone, onDismiss]);
  const Icon = toast.tone === "success" ? CheckCircle2 : toast.tone === "error" ? AlertTriangle : Info;
  return (
    <div className={`toast toast-${toast.tone}`} onPointerEnter={() => setHeld(true)} onPointerLeave={() => setHeld(false)} onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
      <Icon size={16} aria-hidden />
      <p>{toast.text}</p>
      <IconButton icon={X} label="Dismiss" tip="left" onClick={() => onDismiss(toast.id)} />
    </div>
  );
}

export function Dialog({ title, description, onClose, children, footer, wide = false, locked = false }: {
  title: string; description?: ReactNode; onClose: () => void; children?: ReactNode; footer?: ReactNode; wide?: boolean; locked?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={ref} className={`dialog${wide ? " dialog-wide" : ""}`} aria-label={title}
      onCancel={(event) => { event.preventDefault(); if (!locked) onClose(); }}
      onPointerDown={(event) => { if (event.target === event.currentTarget && !locked) onClose(); }}>
      <div className="dialog-body">
        <header><h2>{title}</h2><IconButton icon={X} label="Close" tip="left" disabled={locked} onClick={onClose} /></header>
        {description && <div className="dialog-text">{description}</div>}
        {children}
        {footer && <footer>{footer}</footer>}
      </div>
    </dialog>
  );
}

/** Runs `onConfirm`, keeps the dialog open on failure, and shows why it failed. */
export function ConfirmDialog({ title, children, confirmLabel, danger = false, onConfirm, onClose }: {
  title: string; children: ReactNode; confirmLabel: string; danger?: boolean; onConfirm: () => Promise<void>; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function confirm() {
    setBusy(true);
    setError("");
    try {
      await onConfirm();
      onClose();
    } catch (caught) {
      setError(errorMessage(caught, "That did not work. Try again."));
      setBusy(false);
    }
  }
  return (
    <Dialog title={title} description={children} onClose={onClose} locked={busy}
      footer={<><Button onClick={onClose} disabled={busy}>Cancel</Button><Button variant={danger ? "danger" : "primary"} busy={busy} onClick={() => void confirm()}>{confirmLabel}</Button></>}>
      {error && <Notice tone="danger">{error}</Notice>}
    </Dialog>
  );
}
