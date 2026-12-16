import { useState, type FormEvent } from "react";
import { errorMessage } from "./api/errors";
import type { AuthUser } from "./auth";
import { Button, Field, Input, Tabs } from "./ui/controls";
import { Notice } from "./ui/feedback";
import { Brand, Mark } from "./ui/Mark";

type Props = {
  notice: string;
  onLogin: (email: string, password: string) => Promise<AuthUser>;
  onRegister: (email: string, password: string) => Promise<AuthUser>;
};
type Mode = "login" | "register";

const LOOP = [
  { phase: "understand", title: "Understand", text: "Ask questions about a repository and get answers that cite its files." },
  { phase: "engineer", title: "Engineer", text: "Give specialist agents a task and read the changes they propose." },
  { phase: "validate", title: "Validate", text: "Approve a patch yourself. It is tested in a sandbox and rolled back if tests fail." },
];

export function AuthScreen({ notice, onLogin, onRegister }: Props) {
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const registering = mode === "register";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await (registering ? onRegister : onLogin)(email.trim().toLowerCase(), password);
    } catch (caught) {
      setError(errorMessage(caught, registering ? "The account could not be created." : "Sign-in failed."));
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <main className="auth-form">
        <Brand />
        <div>
          <h1>{registering ? "Create your account" : "Sign in"}</h1>
          <p className="muted">Intelligent Engineering. Autonomous Innovation.</p>
        </div>
        <Tabs label="Account" value={mode} onChange={(next) => { setMode(next); setError(""); }}
          items={[{ id: "login", label: "Sign in" }, { id: "register", label: "Create account" }]} />
        {notice && !error && <Notice>{notice}</Notice>}
        <form onSubmit={(event) => void submit(event)}>
          <Field label="Email address">{(ids) => <Input {...ids} type="email" autoComplete="email" required autoFocus value={email} onChange={(event) => setEmail(event.target.value)} />}</Field>
          <Field label="Password" hint={registering ? "Use 12 to 128 characters." : undefined}>
            {(ids) => (
              <div className="input-group">
                <Input {...ids} type={visible ? "text" : "password"} autoComplete={registering ? "new-password" : "current-password"} required
                  minLength={registering ? 12 : 1} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} />
                <button type="button" onClick={() => setVisible((value) => !value)} aria-pressed={visible}>{visible ? "Hide" : "Show"}</button>
              </div>
            )}
          </Field>
          {error && <Notice tone="danger">{error}</Notice>}
          <Button type="submit" variant="primary" busy={busy}>{registering ? "Create account" : "Sign in"}</Button>
        </form>
        <p className="auth-foot">Your session is kept in a cookie that scripts on this page cannot read.</p>
      </main>
      <aside className="auth-story">
        <Mark size={220} />
        <ol>{LOOP.map((step) => <li key={step.phase} className={`phase-${step.phase}`}><strong>{step.title}</strong><p>{step.text}</p></li>)}</ol>
      </aside>
    </div>
  );
}
