import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Check, Circle, Pause, Play } from "lucide-react";
import { errorMessage } from "../../api/errors";
import type { Registration, AuthUser, LoginResult} from "../../auth";
import { passwordRules, usernameProblem } from "../../lib/identity";
import { useHash } from "../../lib/router";
import { Button, Field, IconButton, Input } from "../../ui/controls";
import { Notice } from "../../ui/feedback";
import { Logo } from "../../ui/Logo";
import { Scene } from "./Scene";

const REGISTER = "#/register";
const SIGN_IN = "#/sign-in";

const LOOP = [
  { phase: "understand", title: "Understand", text: "Ask about a repository and get answers that cite its files." },
  { phase: "engineer", title: "Engineer", text: "Hand a task to specialist agents and read what they propose." },
  { phase: "validate", title: "Validate", text: "Approve each patch yourself. It's tested, or rolled back." },
];

type Props = {
  notice: string;
  onLogin: (email: string, password: string) => Promise<LoginResult>;
  onVerifyMfa: (
    challengeToken: string,
    code: string,
  ) => Promise<AuthUser>;
  onRegister: (details: Registration) => Promise<void>;
};

export function AuthScreen({ notice, onLogin, onRegister,onVerifyMfa }: Props) {
  const registering = useHash() === REGISTER;
  const stage = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(() => document.documentElement.dataset.motion !== "reduced");
  return (
    // The scene is drawn for a dark room, so this page stays dark in every theme.
    <div className="auth" data-theme="dark">
      <Scene anchor={stage} playing={playing} />
      <section className="auth-story" aria-label="About INGINITRON">
        <Logo height={30} motion="enter" />
        <div className="auth-stage" ref={stage} />
        <div className="auth-pitch">
          <p className="auth-statement">Intelligent Engineering.<br />Autonomous Innovation.</p>
          <ul>{LOOP.map((step) => <li key={step.phase} className={`phase-${step.phase}`}><strong>{step.title}</strong><span>{step.text}</span></li>)}</ul>
        </div>
      </section>
      <main className="auth-panel">
        <div className="auth-card" key={registering ? "register" : "login"}>
          <div className="auth-card-logo"><Logo height={26} /></div>
          {registering ? <RegisterForm onRegister={onRegister} /> : <LoginForm notice={notice} onLogin={onLogin} onVerifyMfa={onVerifyMfa}/>}
        </div>
      </main>
      <IconButton className="auth-pause" icon={playing ? Pause : Play} label={playing ? "Pause animation" : "Play animation"} tip="left" onClick={() => setPlaying(!playing)} />
    </div>
  );
}

/** Runs a form's request once, keeping its error and busy state in one place. */
function useSubmit(action: () => Promise<void>, fallback: string) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (caught) {
      setError(errorMessage(caught, fallback));
      setBusy(false);
    }
  }
  return { busy, error, submit: (event: FormEvent) => void submit(event) };
}

function LoginForm({
  notice,
  onLogin,
  onVerifyMfa,
}: Pick<Props, "notice" | "onLogin" | "onVerifyMfa">) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challengeToken, setChallengeToken] = useState("");
  const [code, setCode] = useState("");
  const [recoveryMode, setRecoveryMode] = useState(false);

  const login = useSubmit(async () => {
    const result = await onLogin(
      email.trim().toLowerCase(),
      password,
    );

    if (result.kind === "mfa-required") {
      setChallengeToken(result.challenge.challenge_token);
      setCode("");
    }
  }, "Sign-in failed.");

  const verify = useSubmit(async () => {
    await onVerifyMfa(challengeToken, code.trim());
  }, "MFA verification failed.");

  if (challengeToken) {
    return (
      <>
        <header>
          <h1>Two-factor authentication</h1>
          <p>
            Enter your authenticator code to securely access
            your engineering workspace.
          </p>
        </header>

        <form onSubmit={verify.submit}>
          <Field
            label={recoveryMode ? "Recovery code" : "Authenticator code"}
          >
            {(ids) => (
              <Input
                {...ids}
                type="text"
                name="mfa-code"
                autoComplete="one-time-code"
                required
                maxLength={recoveryMode ? 128 : 6}
                value={code}
                onChange={(event) => setCode(event.target.value)}
              />
            )}
          </Field>

          {verify.error && (
            <Notice tone="danger">{verify.error}</Notice>
          )}

          <Button
            type="submit"
            variant="primary"
            busy={verify.busy}
          >
            {verify.busy ? "Verifying" : "Verify and sign in"}
          </Button>
        </form>

        <p className="auth-switch">
          <button
            type="button"
            onClick={() => {
              setRecoveryMode(!recoveryMode);
              setCode("");
            }}
          >
            {recoveryMode
              ? "Use authenticator code"
              : "Use a recovery code"}
          </button>
        </p>

        <p className="auth-switch">
          <button
            type="button"
            onClick={() => {
              setChallengeToken("");
              setCode("");
              setRecoveryMode(false);
            }}
          >
            Back to sign in
          </button>
        </p>
      </>
    );
  }

  return (
    <>
      <header>
        <h1>Welcome back</h1>
        <p>Sign in to your engineering workspace.</p>
      </header>

      {notice && !login.error && <Notice>{notice}</Notice>}

      <form onSubmit={login.submit}>
        <Field label="Email address">
          {(ids) => (
            <Input
              {...ids}
              type="email"
              name="email"
              autoComplete="email"
              required
              autoFocus
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          )}
        </Field>

        <PasswordField
          label="Password"
          autoComplete="current-password"
          value={password}
          onChange={setPassword}
        />

        {login.error && (
          <Notice tone="danger">{login.error}</Notice>
        )}

        <Button
          type="submit"
          variant="primary"
          busy={login.busy}
        >
          {login.busy ? "Signing in" : "Sign in"}
        </Button>
      </form>

      <p className="auth-switch">
        New to INGINITRON? <a href={REGISTER}>Create an account</a>
      </p>
    </>
  );
}

function RegisterForm({ onRegister }: Pick<Props, "onRegister">) {
  const [details, setDetails] = useState<Registration>({ username: "", fullName: "", email: "", password: "" });
  const [confirmation, setConfirmation] = useState("");
  const [tried, setTried] = useState(false);
  const set = (change: Partial<Registration>) => setDetails((current) => ({ ...current, ...change }));

  const username = details.username.trim().toLowerCase();
  const nameProblem = usernameProblem(username);
  const rules = passwordRules(details.password, username, details.email);
  const mismatch = confirmation.length > 0 && confirmation !== details.password;
  const valid = Boolean(username) && !nameProblem && rules.every((rule) => rule.met) && confirmation === details.password;

  const { busy, error, submit } = useSubmit(
    () => onRegister({ ...details, username, fullName: details.fullName.trim(), email: details.email.trim().toLowerCase() }),
    "The account could not be created.",
  );
  function onSubmit(event: FormEvent) {
    setTried(true);
    if (valid) submit(event); else event.preventDefault();
  }

  return (
    <>
      <header><h1>Create your account</h1><p>Your projects, chats and memory stay private to you.</p></header>
      <form onSubmit={onSubmit}>
        <div className="form-row">
          <Field label="Username" error={nameProblem} hint="Shown across the app">
            {(ids) => <Input {...ids} name="username" autoComplete="username" required autoFocus maxLength={30} autoCapitalize="none" spellCheck={false} value={details.username} onChange={(event) => set({ username: event.target.value })} />}
          </Field>
          <Field label="Full name" hint="Optional">
            {(ids) => <Input {...ids} name="name" autoComplete="name" maxLength={100} value={details.fullName} onChange={(event) => set({ fullName: event.target.value })} />}
          </Field>
        </div>
        <Field label="Email address" hint="You sign in with this">
          {(ids) => <Input {...ids} type="email" name="email" autoComplete="email" required value={details.email} onChange={(event) => set({ email: event.target.value })} />}
        </Field>
        <PasswordField label="Password" autoComplete="new-password" value={details.password} onChange={(password) => set({ password })}>
          <ul className="rules" aria-label="Password requirements">
            {rules.map((rule) => (
              <li key={rule.label} className={rule.met ? "met" : tried ? "unmet" : undefined}>
                {rule.met ? <Check size={13} aria-hidden /> : <Circle size={13} aria-hidden />}{rule.label}<span className="sr-only">{rule.met ? " (met)" : " (not met)"}</span>
              </li>
            ))}
          </ul>
        </PasswordField>
        <PasswordField label="Confirm password" autoComplete="new-password" value={confirmation} onChange={setConfirmation} error={mismatch ? "The passwords don't match." : ""} />
        {error && <Notice tone="danger">{error}</Notice>}
        <Button type="submit" variant="primary" busy={busy}>{busy ? "Creating your account" : "Create account"}</Button>
      </form>
      <p className="auth-switch">Already have an account? <a href={SIGN_IN}>Sign in</a></p>
    </>
  );
}

function PasswordField({ label, value, onChange, autoComplete, error, children }: {
  label: string; value: string; onChange: (value: string) => void; autoComplete: string; error?: string; children?: ReactNode;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="password">
      <Field label={label} error={error}>
        {(ids) => (
          <div className="input-group">
            <Input {...ids} type={visible ? "text" : "password"} autoComplete={autoComplete} required maxLength={128} value={value} onChange={(event) => onChange(event.target.value)} />
            <button type="button" aria-pressed={visible} aria-label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`} onClick={() => setVisible(!visible)}>{visible ? "Hide" : "Show"}</button>
          </div>
        )}
      </Field>
      {children}
    </div>
  );
}
