import { useState, type FormEvent } from "react";
import axios from "axios";
import { ShieldCheck, Sparkles } from "lucide-react";
import "./AuthScreen.css";
import type { AuthUser } from "./auth";

type Props = {
  onLogin: (email: string, password: string) => Promise<AuthUser>;
  onRegister: (email: string, password: string) => Promise<AuthUser>;
};

export function AuthScreen({ onLogin, onRegister }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setSuccess("");
    try {
      if (mode === "register") await onRegister(email.trim().toLowerCase(), password);
      else await onLogin(email.trim().toLowerCase(), password);
    } catch (err) {
      const message = axios.isAxiosError(err)
        ? String(err.response?.data?.detail ?? "Authentication failed. Please try again.")
        : err instanceof Error ? err.message : "Authentication failed.";
      setError(message);
    } finally { setBusy(false); }
  }

  return (
    <main className="dp-auth-shell">
      <section className="dp-auth-card">
        <div className="dp-auth-brand"><span><Sparkles size={22} /></span><div><strong>DevPilot</strong><small>THE AI ENGINEERING WORKFORCE</small></div></div>
        <div className="dp-auth-eyebrow"><ShieldCheck size={14} /> SECURE DEVELOPER ACCESS</div>
        <h1>{mode === "login" ? "Welcome back." : "Create your workspace."}</h1>
        <p className="dp-auth-subtitle">{mode === "login" ? "Sign in to continue building with your AI engineering partner." : "Create your DevPilot account to get started."}</p>
        <div className="dp-auth-tabs"><button type="button" className={mode === "login" ? "active" : ""} onClick={() => { setMode("login"); setError(""); }}>Sign in</button><button type="button" className={mode === "register" ? "active" : ""} onClick={() => { setMode("register"); setError(""); }}>Create account</button></div>
        <form onSubmit={submit}>
          <label htmlFor="dp-auth-email">Email address</label>
          <input id="dp-auth-email" type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" />
          <label htmlFor="dp-auth-password">Password</label>
          <input id="dp-auth-password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 12 : 1} maxLength={128} value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === "register" ? "At least 12 characters" : "Enter your password"} />
          {error && <p className="dp-auth-error" role="alert">{error}</p>}
          {success && <p className="dp-auth-success" role="status">{success}</p>}
          <button className="dp-auth-submit" type="submit" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in to DevPilot" : "Create account"}</button>
        </form>
        <div className="dp-auth-foot"><ShieldCheck size={14} /> Your session is protected. Refresh credentials are stored in an HttpOnly cookie.</div>
      </section>
      <div className="dp-auth-caption">ENGINEERING, WITH YOU IN CONTROL.</div>
    </main>
  );
}
