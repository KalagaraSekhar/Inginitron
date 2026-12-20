
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { QRCodeSVG } from "qrcode.react";
import { API_BASE_URL, authApi, updateProfile } from "../../auth";
import { errorMessage } from "../../api/errors";
import { fullTime } from "../../lib/format";
import { accountName, usernameProblem } from "../../lib/identity";
import { href, navigate, useRoute } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Avatar } from "../../ui/Avatar";
import { Button, Field, Input, Segmented } from "../../ui/controls";
import { Notice, Status } from "../../ui/feedback";

const SECTIONS = [
  { id: "profile", label: "Profile" },
  { id: "security", label: "Account security" },
  { id: "appearance", label: "Appearance" },
  { id: "chat", label: "Chat" },
  { id: "application", label: "Application" },
  { id: "connection", label: "Backend connection" },
] as const;

type SectionId = (typeof SECTIONS)[number]["id"];

type MfaStatus = {
  enabled: boolean;
  remaining_recovery_codes: number;
};

type MfaEnrollment = {
  secret: string;
  otpauth_uri: string;
  message: string;
};

type MfaEnabled = {
  enabled: boolean;
  recovery_codes: string[];
};

export function SettingsPage() {
  const part = useRoute().parts[0];

  const section: SectionId =
    SECTIONS.find((item) => item.id === part)?.id ?? "appearance";

  const views: Record<SectionId, ReactNode> = {
    profile: <Profile />,
    security: <Security />,
    appearance: <Appearance />,
    chat: <Chat />,
    application: <Application />,
    connection: <Connection />,
  };

  return (
    <Page title={section === "profile" ? "Profile" : "Settings"}>
      <div className="settings">
        <nav aria-label="Settings sections">
          {SECTIONS.map((item) => (
            <a
              key={item.id}
              href={href("settings", item.id)}
              aria-current={item.id === section ? "page" : undefined}
            >
              {item.label}
            </a>
          ))}
        </nav>

        <div className="settings-view" key={section}>
          {views[section]}
        </div>
      </div>
    </Page>
  );
}

// --------------------------------------------------
// PROFILE
// --------------------------------------------------

function Profile() {
  const { user, setUser, notify } = useWorkspace();

  const [username, setUsername] = useState(user.username ?? "");
  const [fullName, setFullName] = useState(user.full_name ?? "");
  const [editingUsername, setEditingUsername] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const name = username.trim().toLowerCase();
  const problem = usernameProblem(name);

  const changes = {
    ...(name !== user.username ? { username: name } : {}),
    ...(fullName.trim() !== (user.full_name ?? "")
      ? { full_name: fullName.trim() }
      : {}),
  };

  const changed =
  name !== (user.username ?? "") ||
  fullName.trim() !== (user.full_name ?? "");

  function cancelUsernameEdit() {
    setUsername(user.username ?? "");
    setEditingUsername(false);
    setError("");
  }

  async function save(event: FormEvent) {
    event.preventDefault();

    if (!changed || !name || problem) return;

    setBusy(true);
    setError("");

    try {
      const updated = await updateProfile(changes);

      setUser(updated);
      setUsername(updated.username);
      setFullName(updated.full_name ?? "");
      setEditingUsername(false);

      notify("success", "Profile updated successfully.");
    } catch (caught) {
      setError(
        errorMessage(caught, "Your profile could not be saved."),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="identity">
        <Avatar user={user} size={64} />

        <div>
          <h2>{user.full_name || accountName(user)}</h2>
          <p className="muted">@{accountName(user)}</p>
        </div>

        <Status tone="neutral">
          {user.role === "admin" ? "Administrator" : "Member"}
        </Status>
      </div>

      <form
        className="form settings-form"
        onSubmit={(event) => void save(event)}
      >
        <Field
          label="Username"
          error={editingUsername ? problem : undefined}
          hint="Your unique username, shown across INGINITRON. 3 to 30 characters."
        >
          {(ids) => (
            <Input
              {...ids}
              required
              maxLength={30}
              minLength={3}
              autoCapitalize="none"
              spellCheck={false}
              autoComplete="username"
              readOnly={!editingUsername || busy}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          )}
        </Field>

        {!editingUsername ? (
          <div className="actions">
            <Button
              type="button"
              onClick={() => {
                setEditingUsername(true);
                setError("");
              }}
            >
              Edit username
            </Button>
          </div>
        ) : (
          <div className="actions">
            <Button
              type="button"
              onClick={cancelUsernameEdit}
              disabled={busy}
            >
              Cancel
            </Button>
          </div>
        )}

        <Field label="Full name (optional)">
          {(ids) => (
            <Input
              {...ids}
              maxLength={100}
              autoComplete="name"
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
            />
          )}
        </Field>

        <Field
          label="Email address"
          hint="You sign in with this. It can't be changed here."
        >
          {(ids) => (
            <Input
              {...ids}
              readOnly
              value={user.email}
            />
          )}
        </Field>

        {error && <Notice tone="danger">{error}</Notice>}

        <div className="actions">
          <Button
            type="submit"
            variant="primary"
            busy={busy}
            disabled={
  busy ||
  !changed ||
  (editingUsername && Boolean(problem))
}
          >
            Save profile
          </Button>
        </div>
      </form>
    </>
  );
}
// --------------------------------------------------
// ACCOUNT SECURITY + MFA
// --------------------------------------------------

function Security() {
  const { signOut } = useWorkspace();

  const [status, setStatus] = useState<MfaStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [enrollment, setEnrollment] = useState<MfaEnrollment | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);

  const [password, setPassword] = useState("");
  const [confirmCode, setConfirmCode] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [disablePassword, setDisablePassword] = useState("");

  const [enrolling, setEnrolling] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [disabling, setDisabling] = useState(false);

  async function loadMfaStatus() {
    setLoading(true);
    setError("");

    try {
      const { data } = await authApi.get<MfaStatus>(
        "/api/auth/mfa/status",
      );

      setStatus(data);
    } catch (caught) {
      setError(
        errorMessage(caught, "Could not load MFA security status."),
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
  let cancelled = false;

  async function fetchMfaStatus() {
    try {
      const { data } = await authApi.get<MfaStatus>(
        "/api/auth/mfa/status",
      );

      if (!cancelled) {
        setStatus(data);
      }
    } catch (caught) {
      if (!cancelled) {
        setError(
          errorMessage(caught, "Could not load MFA security status."),
        );
      }
    } finally {
      if (!cancelled) {
        setLoading(false);
      }
    }
  }

  void fetchMfaStatus();

  return () => {
    cancelled = true;
  };
}, []);

  // Start enrollment after password verification.
  async function beginEnrollment(event: FormEvent) {
    event.preventDefault();

    setEnrolling(true);
    setError("");
    setSuccess("");

    try {
      const { data } = await authApi.post<MfaEnrollment>(
        "/api/auth/mfa/enroll",
        { password },
      );

      setEnrollment(data);
      setPassword("");
      setConfirmCode("");
    } catch (caught) {
      setError(
        errorMessage(caught, "Could not start MFA enrollment."),
      );
    } finally {
      setEnrolling(false);
    }
  }

  // Confirm the authenticator code and enable MFA.
  async function confirmEnrollment(event: FormEvent) {
    event.preventDefault();

    setConfirming(true);
    setError("");

    try {
      const { data } = await authApi.post<MfaEnabled>(
        "/api/auth/mfa/confirm",
        { code: confirmCode },
      );

      setRecoveryCodes(data.recovery_codes);
      setEnrollment(null);
      setConfirmCode("");

      setSuccess("Multi-factor authentication is now enabled.");

      await loadMfaStatus();
    } catch (caught) {
      setError(
        errorMessage(caught, "Authenticator verification failed."),
      );
    } finally {
      setConfirming(false);
    }
  }

  // Disable MFA with password and an authenticator/recovery code.
  async function disableMfa(event: FormEvent) {
    event.preventDefault();

    setDisabling(true);
    setError("");
    setSuccess("");

    try {
      await authApi.post("/api/auth/mfa/disable", {
        password: disablePassword,
        code: disableCode.trim(),
      });

      setDisablePassword("");
      setDisableCode("");
      setEnrollment(null);
      setRecoveryCodes([]);

      setSuccess("Multi-factor authentication has been disabled.");

      await loadMfaStatus();
    } catch (caught) {
      setError(
        errorMessage(caught, "Could not disable MFA."),
      );
    } finally {
      setDisabling(false);
    }
  }

  async function copyText(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setSuccess("Copied to clipboard.");
    } catch {
      setError("Clipboard access failed. Please copy the text manually.");
    }
  }

  async function copyRecoveryCodes() {
    await copyText(recoveryCodes.join("\n"));
  }

  return (
    <Section title="Account security">
      <dl className="facts">
        <div>
          <dt>Session</dt>
          <dd>
            Your sign-in is kept in a cookie that scripts can't read.
            It lasts up to 30 days.
          </dd>
        </div>

        <div>
          <dt>Password</dt>
          <dd>Changing or resetting a password isn't available yet.</dd>
        </div>

        <div>
          <dt>Other devices</dt>
          <dd>
            Signing out ends the session on this device only.
          </dd>
        </div>
      </dl>

      <div className="setting">
        <div>
          <strong>Multi-factor authentication</strong>
          <p className="muted">
            Add an authenticator app as an additional layer of account
            protection.
          </p>
        </div>

        {loading ? (
          <Status tone="neutral">Loading</Status>
        ) : (
          <Status tone={status?.enabled ? "success" : "neutral"}>
            {status?.enabled ? "Enabled" : "Not enabled"}
          </Status>
        )}
      </div>

      {error && (
        <Notice tone="danger" title="Security operation failed">
          {error}
        </Notice>
      )}

      {success && (
        <Notice tone="success">
          {success}
        </Notice>
      )}

      {!loading && status && !status.enabled && !enrollment && (
        <form
          className="form settings-form"
          onSubmit={(event) => void beginEnrollment(event)}
        >
          <p className="muted">
            Use an authenticator app such as Google Authenticator or
            Microsoft Authenticator. You will scan a QR code and verify
            an authenticator code before MFA is enabled.
          </p>

          <Field label="Confirm your account password">
            {(ids) => (
              <Input
                {...ids}
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            )}
          </Field>

          <div className="actions">
            <Button
              type="submit"
              variant="primary"
              busy={enrolling}
              disabled={!password}
            >
              Set up authenticator
            </Button>
          </div>
        </form>
      )}

      {enrollment && (
        <div className="form settings-form">
          <h3>Set up your authenticator</h3>

          <p className="muted">
            Scan this QR code using your authenticator app. If you
            cannot scan it, enter the manual setup key below.
          </p>

          <div
            style={{
              display: "flex",
              justifyContent: "center",
              padding: "20px",
              background: "#ffffff",
              borderRadius: "12px",
              width: "fit-content",
              margin: "0 auto",
            }}
          >
            <QRCodeSVG
              value={enrollment.otpauth_uri}
              size={210}
              level="M"
              marginSize={2}
            />
          </div>

          <Field label="Manual setup key">
            {() => (
              <div className="actions">
                <Input
                  readOnly
                  value={enrollment.secret}
                />
                <Button
                  type="button"
                  onClick={() => void copyText(enrollment.secret)}
                >
                  Copy key
                </Button>
              </div>
            )}
          </Field>

          <form
            className="form settings-form"
            onSubmit={(event) => void confirmEnrollment(event)}
          >
            <Field
              label="Authenticator verification code"
              hint="Enter the current six-digit code from your app."
            >
              {(ids) => (
                <Input
                  {...ids}
                  required
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  value={confirmCode}
                  onChange={(event) =>
                    setConfirmCode(
                      event.target.value.replace(/\D/g, "").slice(0, 6),
                    )
                  }
                />
              )}
            </Field>

            <div className="actions">
              <Button
                type="submit"
                variant="primary"
                busy={confirming}
                disabled={confirmCode.length !== 6}
              >
                Verify and enable MFA
              </Button>

              <Button
                type="button"
                onClick={() => {
                  setEnrollment(null);
                  setConfirmCode("");
                  setError("");
                }}
              >
                Cancel
              </Button>
            </div>
          </form>
        </div>
      )}

      {recoveryCodes.length > 0 && (
        <div className="form settings-form">
          <Notice tone="success" title="Save your recovery codes">
            These codes are displayed only once. Store them somewhere
            safe. Each recovery code can be used once.
          </Notice>

          <div
            className="facts"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
              gap: "10px",
            }}
          >
            {recoveryCodes.map((code) => (
              <code
                key={code}
                style={{
                  padding: "10px",
                  textAlign: "center",
                  borderRadius: "6px",
                  background: "var(--surface, #222)",
                }}
              >
                {code}
              </code>
            ))}
          </div>

          <div className="actions">
            <Button
              type="button"
              variant="primary"
              onClick={() => void copyRecoveryCodes()}
            >
              Copy all recovery codes
            </Button>

            <Button
              type="button"
              onClick={() => setRecoveryCodes([])}
            >
              I've saved these codes
            </Button>
          </div>
        </div>
      )}

      {!loading && status?.enabled && (
        <div className="form settings-form">
          <div className="setting">
            <div>
              <strong>Authenticator protection</strong>
              <p className="muted">
                Your account requires an additional verification
                code during password login.
              </p>
            </div>

            <Status tone="success">Active</Status>
          </div>

          <div className="setting">
            <div>
              <strong>Available recovery codes</strong>
              <p className="muted">
                Remaining unused backup codes.
              </p>
            </div>

            <strong>{status.remaining_recovery_codes}</strong>
          </div>

          {status.remaining_recovery_codes <= 2 && (
            <Notice tone="danger">
              You have very few recovery codes remaining. Save any
              unused codes carefully.
            </Notice>
          )}

          <form
            className="form settings-form"
            onSubmit={(event) => void disableMfa(event)}
          >
            <h3>Disable multi-factor authentication</h3>

            <p className="muted">
              Confirm your password and provide a current authenticator
              code or an unused recovery code.
            </p>

            <Field label="Account password">
              {(ids) => (
                <Input
                  {...ids}
                  type="password"
                  autoComplete="current-password"
                  required
                  value={disablePassword}
                  onChange={(event) =>
                    setDisablePassword(event.target.value)
                  }
                />
              )}
            </Field>

            <Field
              label="Authenticator or recovery code"
              hint="You can enter either a six-digit authenticator code or a recovery code."
            >
              {(ids) => (
                <Input
                  {...ids}
                  required
                  autoComplete="one-time-code"
                  value={disableCode}
                  onChange={(event) =>
                    setDisableCode(event.target.value.trim())
                  }
                />
              )}
            </Field>

            <div className="actions">
              <Button
                type="submit"
                variant="danger"
                busy={disabling}
                disabled={!disablePassword || disableCode.length < 6}
              >
                Disable MFA
              </Button>
            </div>
          </form>
        </div>
      )}

      <Button onClick={() => void signOut()}>
        Sign out of this device
      </Button>
    </Section>
  );
}

// --------------------------------------------------
// APPEARANCE
// --------------------------------------------------

function Appearance() {
  const { preferences, setPreference } = useWorkspace();

  return (
    <Section title="Appearance">
      <Setting title="Theme">
        <Segmented
          label="Theme"
          value={preferences.theme}
          onChange={(value) => setPreference("theme", value)}
          items={[
            { id: "dark", label: "Dark" },
            { id: "light", label: "Light" },
            { id: "system", label: "Match system" },
          ]}
        />
      </Setting>

      <Setting
        title="Animation"
        detail="Reduced keeps progress indicators and removes movement."
      >
        <Segmented
          label="Animation"
          value={preferences.motion}
          onChange={(value) => setPreference("motion", value)}
          items={[
            { id: "full", label: "Full" },
            { id: "reduced", label: "Reduced" },
            { id: "system", label: "Match system" },
          ]}
        />
      </Setting>
    </Section>
  );
}

// --------------------------------------------------
// CHAT
// --------------------------------------------------

function Chat() {
  const { preferences, setPreference, project, instructions } =
    useWorkspace();

  return (
    <Section title="Chat">
      <Setting
        title="Send messages with"
        detail="The other combination adds a new line."
      >
        <Segmented
          label="Send messages with"
          value={preferences.sendKey}
          onChange={(value) => setPreference("sendKey", value)}
          items={[
            { id: "enter", label: "Enter" },
            { id: "mod-enter", label: "Ctrl+Enter" },
          ]}
        />
      </Setting>

      <Setting
        title="Context panel"
        detail="The panel beside a conversation."
      >
        <Segmented
          label="Context panel"
          value={preferences.contextPanel ? "shown" : "hidden"}
          onChange={(value) =>
            setPreference("contextPanel", value === "shown")
          }
          items={[
            { id: "shown", label: "Shown" },
            { id: "hidden", label: "Hidden" },
          ]}
        />
      </Setting>

      {project && (
        <Setting
          title="Project instructions"
          detail={
            instructions.trim()
              ? `Added to each message in ${project.name}.`
              : `None for ${project.name}.`
          }
        >
          <Button onClick={() => navigate("projects", project.id)}>
            Open project
          </Button>
        </Setting>
      )}
    </Section>
  );
}

// --------------------------------------------------
// APPLICATION
// --------------------------------------------------

function Application() {
  const { preferences, setPreference } = useWorkspace();

  return (
    <Section title="Application">
      <Setting title="Sidebar">
        <Segmented
          label="Sidebar"
          value={preferences.sidebarCollapsed ? "collapsed" : "expanded"}
          onChange={(value) =>
            setPreference("sidebarCollapsed", value === "collapsed")
          }
          items={[
            { id: "expanded", label: "Expanded" },
            { id: "collapsed", label: "Collapsed" },
          ]}
        />
      </Setting>

      <Setting
        title="Diff layout"
        detail="How patch review opens a proposal."
      >
        <Segmented
          label="Diff layout"
          value={preferences.diffView}
          onChange={(value) => setPreference("diffView", value)}
          items={[
            { id: "unified", label: "Unified" },
            { id: "split", label: "Split" },
          ]}
        />
      </Setting>

      <p className="fine">Preferences are saved on this device.</p>
    </Section>
  );
}

// --------------------------------------------------
// BACKEND CONNECTION
// --------------------------------------------------

function Connection() {
  const { online, checkConnection } = useWorkspace();
  const [checkedAt, setCheckedAt] = useState<number | null>(null);

  return (
    <Section title="Backend connection">
      <dl className="facts">
        <div>
          <dt>API address</dt>
          <dd className="mono">{API_BASE_URL}</dd>
        </div>

        <div>
          <dt>Status</dt>
          <dd role="status">
            <Status
              tone={
                online === null
                  ? "neutral"
                  : online
                    ? "success"
                    : "danger"
              }
            >
              {online === null
                ? "Checking"
                : online
                  ? "Reachable"
                  : "Unreachable"}
            </Status>
          </dd>
        </div>

        {checkedAt && (
          <div>
            <dt>Last checked</dt>
            <dd>{fullTime(checkedAt)}</dd>
          </div>
        )}

        <div>
          <dt>AI model</dt>
          <dd>
            Chosen in the backend's own settings. The API doesn't
            report which one answers.
          </dd>
        </div>
      </dl>

      {online === false && (
        <Notice tone="danger" title="The API didn't answer">
          Check that the backend is running on this address. To use
          another address, set <code>VITE_API_BASE_URL</code> when
          the app is built.
        </Notice>
      )}

      <Button
        busy={online === null}
        onClick={() =>
          void checkConnection().then(() => setCheckedAt(Date.now()))
        }
      >
        Check connection
      </Button>
    </Section>
  );
}

// --------------------------------------------------
// SHARED SETTING ROW
// --------------------------------------------------

function Setting({
  title,
  detail,
  children,
}: {
  title: string;
  detail?: string;
  children: ReactNode;
}) {
  return (
    <div className="setting">
      <div>
        <strong>{title}</strong>
        {detail && <p className="muted">{detail}</p>}
      </div>

      {children}
    </div>
  );
}
