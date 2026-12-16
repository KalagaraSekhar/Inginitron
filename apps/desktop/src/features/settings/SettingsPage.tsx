import { API_BASE_URL } from "../../auth";
import { href } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button, Segmented } from "../../ui/controls";
import { Notice, Status } from "../../ui/feedback";

export function SettingsPage() {
  const { user, signOut, preferences, setPreference, online, project, instructions } = useWorkspace();
  return (
    <Page title="Settings" description="Preferences are saved in this browser.">
      <Section title="Profile">
        <dl className="facts">
          <div><dt>Email</dt><dd>{user.email}</dd></div>
          <div><dt>Role</dt><dd>{user.role === "admin" ? "Administrator" : "Member"}</dd></div>
          <div><dt>Account</dt><dd>{user.is_active ? "Active" : "Inactive"}</dd></div>
        </dl>
      </Section>
      <Section title="Security">
        <dl className="facts">
          <div><dt>Session</dt><dd>The access token stays in memory and is never stored. The refresh token is in a cookie that scripts can't read.</dd></div>
          <div><dt>Password</dt><dd>Changing a password or ending other sessions isn't available: the API has no endpoint for it.</dd></div>
        </dl>
        <Button onClick={() => void signOut()}>Sign out of this device</Button>
      </Section>
      <Section title="Preferences">
        <div className="settings-grid">
          <div><strong>Theme</strong><p className="muted">INGINITRON is designed dark first.</p></div>
          <Segmented label="Theme" value={preferences.theme} onChange={(value) => setPreference("theme", value)} items={[{ id: "dark", label: "Dark" }, { id: "light", label: "Light" }, { id: "system", label: "Match system" }]} />
          <div><strong>Send messages with</strong><p className="muted">The other combination adds a new line.</p></div>
          <Segmented label="Send messages with" value={preferences.sendKey} onChange={(value) => setPreference("sendKey", value)} items={[{ id: "enter", label: "Enter" }, { id: "mod-enter", label: "Ctrl+Enter" }]} />
          <div><strong>Diff layout</strong><p className="muted">How patch review opens a proposal.</p></div>
          <Segmented label="Diff layout" value={preferences.diffView} onChange={(value) => setPreference("diffView", value)} items={[{ id: "unified", label: "Unified" }, { id: "split", label: "Split" }]} />
        </div>
      </Section>
      <Section title="Project">
        {project ? <p>{project.name} {instructions.trim() ? "adds your instructions to every message." : "has no extra instructions."} <a href={href("projects", project.id)}>Open project configuration</a></p> : <p className="muted">No project is selected. <a href={href("projects")}>Go to projects</a></p>}
      </Section>
      <Section title="AI and connection">
        <dl className="facts">
          <div><dt>API address</dt><dd className="mono">{API_BASE_URL}</dd></div>
          <div><dt>API status</dt><dd><Status tone={online === null ? "neutral" : online ? "success" : "danger"}>{online === null ? "Checking" : online ? "Reachable" : "Unreachable"}</Status></dd></div>
        </dl>
        <Notice title="Provider and model are set on the server">The API doesn't report which model answers, so it isn't shown here. Provider keys never reach this app.</Notice>
      </Section>
    </Page>
  );
}
