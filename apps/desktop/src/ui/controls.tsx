import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type KeyboardEvent, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { LoaderCircle, Search, X, type LucideIcon } from "lucide-react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
  icon?: LucideIcon;
  busy?: boolean;
};

export function Button({ variant = "secondary", size = "md", icon: Icon, busy = false, children, className = "", disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" {...rest} disabled={disabled || busy} aria-busy={busy || undefined} className={`btn btn-${variant} btn-${size} ${className}`}>
      {busy ? <LoaderCircle size={15} className="spin" aria-hidden /> : Icon && <Icon size={15} aria-hidden />}
      {children}
    </button>
  );
}

type IconButtonProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "aria-label"> & {
  icon: LucideIcon; label: string; tip?: "top" | "bottom" | "left"; pressed?: boolean;
};

export function IconButton({ icon: Icon, label, tip = "bottom", pressed, className = "", ...rest }: IconButtonProps) {
  return (
    <button type="button" {...rest} aria-label={label} aria-pressed={pressed} data-tip={label} data-tip-side={tip} className={`icon-btn ${className}`}>
      <Icon size={16} aria-hidden />
    </button>
  );
}

type FieldProps = { label: string; hint?: ReactNode; error?: string; children: (ids: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean }) => ReactNode };

export function Field({ label, hint, error, children }: FieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children({ id, "aria-describedby": hint || error ? noteId : undefined, "aria-invalid": error ? true : undefined })}
      {(error || hint) && <p id={noteId} className={error ? "field-error" : "field-hint"}>{error || hint}</p>}
    </div>
  );
}

export const Input = ({ className = "", ...rest }: InputHTMLAttributes<HTMLInputElement>) => <input {...rest} className={`input ${className}`} />;
export const Textarea = ({ className = "", ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...rest} className={`input textarea ${className}`} />;
export const Select = ({ className = "", ...rest }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...rest} className={`input select ${className}`} />;

export function SearchInput({ value, onChange, label, placeholder }: { value: string; onChange: (value: string) => void; label: string; placeholder?: string }) {
  return (
    <div className="search-input">
      <Search size={15} aria-hidden />
      <input value={value} onChange={(event) => onChange(event.target.value)} aria-label={label} placeholder={placeholder ?? label}
        onKeyDown={(event) => { if (event.key === "Escape" && value) { event.stopPropagation(); onChange(""); } }} />
      {value && <button type="button" aria-label="Clear" onClick={() => onChange("")}><X size={14} aria-hidden /></button>}
    </div>
  );
}

export type TabItem<T extends string> = { id: T; label: string; count?: number };

/** `panelId` points at the element the tabs control. */
export function Tabs<T extends string>({ items, value, onChange, label, panelId }: {
  items: TabItem<T>[]; value: T; onChange: (value: T) => void; label: string; panelId?: string;
}) {
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = items.findIndex((item) => item.id === value);
    const last = items.length - 1;
    const next = { ArrowRight: index === last ? 0 : index + 1, ArrowLeft: index === 0 ? last : index - 1, Home: 0, End: last }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    onChange(items[next].id);
    event.currentTarget.querySelectorAll<HTMLButtonElement>("[role=tab]")[next]?.focus();
  }
  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {items.map((item) => (
        <button key={item.id} type="button" role="tab" aria-selected={item.id === value} aria-controls={panelId}
          tabIndex={item.id === value ? 0 : -1} onClick={() => onChange(item.id)}>
          {item.label}{item.count !== undefined && <span className="count">{item.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Segmented<T extends string>({ items, value, onChange, label }: { items: { id: T; label: string }[]; value: T; onChange: (value: T) => void; label: string }) {
  const name = useId();
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {items.map((item) => (
        <label key={item.id}>
          <input type="radio" name={name} checked={item.id === value} onChange={() => onChange(item.id)} />
          <span>{item.label}</span>
        </label>
      ))}
    </div>
  );
}

export type MenuItem = { label: string; icon?: LucideIcon; onSelect: () => void; danger?: boolean; active?: boolean; detail?: string };

export function Menu({ trigger, items, label, align = "start", side = "bottom", className = "", footer }: {
  trigger: ReactNode; items: MenuItem[]; label: string; align?: "start" | "end"; side?: "top" | "bottom"; className?: string; footer?: MenuItem[];
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    root.current?.querySelector<HTMLButtonElement>("[role=menuitem]")?.focus();
    const onPointer = (event: PointerEvent) => { if (!root.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (!open) return;
    if (event.key === "Escape") {
      event.stopPropagation();
      setOpen(false);
      button.current?.focus();
      return;
    }
    if (event.key === "Tab") { setOpen(false); return; }
    const options = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("[role=menuitem]")];
    const index = options.indexOf(document.activeElement as HTMLButtonElement);
    const next = { ArrowDown: (index + 1) % options.length, ArrowUp: (index - 1 + options.length) % options.length, Home: 0, End: options.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    options[next]?.focus();
  }

  const render = (item: MenuItem, key: string) => (
    <button key={key} type="button" role="menuitem" tabIndex={-1} className={`${item.danger ? "danger" : ""} ${item.active ? "active" : ""}`}
      aria-current={item.active || undefined} onClick={() => { setOpen(false); button.current?.focus(); item.onSelect(); }}>
      {item.icon && <item.icon size={15} aria-hidden />}
      <span className="truncate">{item.label}</span>
      {item.detail && <small>{item.detail}</small>}
    </button>
  );

  return (
    <div className={`menu ${className}`} ref={root} onKeyDown={onKeyDown}>
      <button ref={button} type="button" className="menu-trigger" aria-haspopup="menu" aria-expanded={open} aria-label={label} onClick={() => setOpen((value) => !value)}>
        {trigger}
      </button>
      {open && (
        <div className={`menu-list menu-${align} menu-${side}`} role="menu" aria-label={label}>
          {items.length > 0 && <div className="menu-scroll">{items.map((item, index) => render(item, `i${index}`))}</div>}
          {footer && <div className="menu-footer">{footer.map((item, index) => render(item, `f${index}`))}</div>}
        </div>
      )}
    </div>
  );
}
