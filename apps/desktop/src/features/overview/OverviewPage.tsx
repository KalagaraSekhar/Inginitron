import type { ReactNode } from "react";
import { ArrowRight, FolderKanban, FolderUp } from "lucide-react";
import { displayTitle, isAnalysis } from "../../lib/analyses";
import { plural, relativeTime } from "../../lib/format";
import { parseDependencies, parseFindings, readCount } from "../../lib/reports";
import { href, navigate } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { Elapsed, EmptyState, ErrorState, Skeleton, Status } from "../../ui/feedback";
import { Mark } from "../../ui/Mark";
import { ActivityFeed } from "../activity/ActivityFeed";
import { useActivity } from "../activity/useActivity";
import { useAnalysis, type Analysis } from "../analysis/useAnalysis";

export function OverviewPage() {
  const workspace = useWorkspace();
  const { project, projects, projectsLoading, projectsError, reloadProjects, conversations, openConversation, runs, patches, patchLog, tree, selectProject, user } = workspace;
  const { events, memories, loading, error, reload } = useActivity();
  const dependencies = useAnalysis("dependencies");
  const quality = useAnalysis("quality");
  const security = useAnalysis("security");

  if (projectsLoading) return <Page title="Overview"><Skeleton rows={7} label="Loading your workspace" /></Page>;
  if (projectsError && !projects.length) return <Page title="Overview"><ErrorState message={projectsError} onRetry={reloadProjects} /></Page>;
  if (!project) {
    return (
      <Page title={`Welcome, ${user.email.split("@")[0]}`}>
        <EmptyState icon={FolderUp} title="Bring in your first project" action={<Button variant="primary" onClick={() => navigate("projects")}>Add a project</Button>}>
          Import a folder and INGINITRON can explain it, look for problems and propose changes for you to approve.
        </EmptyState>
      </Page>
    );
  }

  const files = tree.data?.items.filter((item) => item.kind === "file") ?? [];
  const chats = (conversations.data ?? []).filter((item) => !isAnalysis(item.title));
  const running = runs.filter((run) => run.status === "running");
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project.id);
  const lastPatch = patchLog.find((entry) => entry.projectId === project.id);
  const active = memories.data?.filter((item) => item.status === "active").length ?? 0;
  const candidates = memories.data?.filter((item) => item.status === "candidate").length ?? 0;
  const atLimit = memories.data?.length === 50 ? "+" : "";

  const next = waiting.length
    ? { text: `${plural(waiting.length, "patch", "patches")} waiting for your decision`, label: "Review", to: href("patches", waiting[0].id) }
    : tree.data && !files.length
      ? { text: "This project has no files yet, so the agent has nothing to read", label: "Import a folder", to: href("projects", project.id) }
      : null;

  return (
    <Page wide title={project.name} description={project.description || `Welcome back. Updated ${relativeTime(project.updated_at ?? "")}.`}
      actions={<Button variant="primary" onClick={() => { openConversation(null); navigate("workspace"); }}>Start a chat</Button>}>
      {next && <a className="next-action" href={next.to}><span>{next.text}</span><strong>{next.label}<ArrowRight size={15} aria-hidden /></strong></a>}

      <div className="loop">
        <LoopColumn phase="understand" title="Understand">
          <Fact label="Files" value={tree.error ? "Unavailable" : tree.data ? `${files.length.toLocaleString()}${tree.data.truncated ? "+" : ""}` : "Loading"} to={href("repository")} />
          <Fact label="Dependency map" {...analysisFact(dependencies, (reply) => {
            const report = parseDependencies(reply);
            return report.reportedEdges !== null || report.edges.length ? plural(report.reportedEdges ?? report.edges.length, "link") : null;
          })} to={href("repository", "dependencies")} />
          <Fact label="Memory" value={memories.error ? "Unavailable" : memories.data ? `${active}${atLimit} active, ${candidates}${atLimit} to review` : "Loading"} to={href("memory")} />
        </LoopColumn>
        <LoopColumn phase="engineer" title="Engineer">
          <Fact label="Conversations" value={conversations.data ? chats.length.toLocaleString() : conversations.error ? "Unavailable" : "Loading"} to={href("conversations")} />
          <Fact label="Agent" value={running.length ? <Status tone="engineer" pulse>Running</Status> : <Status tone="neutral">Idle</Status>} to={href("agents")} />
          <Fact label="Last chat" value={chats[0] ? relativeTime(chats[0].updated_at) : "None yet"} to={href("workspace")} />
        </LoopColumn>
        <LoopColumn phase="validate" title="Validate">
          <Fact label="Code quality" {...analysisFact(quality, findingsFact)} to={href("quality")} />
          <Fact label="Security scan" {...analysisFact(security, findingsFact)} to={href("quality", "security")} />
          <Fact label="Patches" value={waiting.length ? `${waiting.length} waiting` : lastPatch ? `Last decision ${relativeTime(lastPatch.resolvedAt ?? lastPatch.createdAt)}` : "None yet"} to={href("patches")} />
        </LoopColumn>
      </div>

      {running.length > 0 && (
        <Section title="Running now">
          <ul className="feed">{running.map((run) => (
            <li key={run.id}><a href={href("agents")}><Mark size={16} active /><span className="feed-text"><strong>{run.kind === "chat" ? "Chat request" : "Analysis"}</strong><span className="truncate">{run.label}</span></span><Elapsed since={run.startedAt} /></a></li>
          ))}</ul>
        </Section>
      )}

      <div className="columns">
        <Section title="Recent activity" aside={<a href={href("activity")}>All activity</a>}>
          {error && <ErrorState message={error} onRetry={reload} />}
          {loading ? <Skeleton rows={5} /> : events.length ? <ActivityFeed events={events.slice(0, 7)} /> : !error && <p className="muted">Nothing has happened in this project yet.</p>}
        </Section>
        <div>
          <Section title="Recent conversations" aside={<a href={href("conversations")}>All conversations</a>}>
            {chats.length ? <ul className="link-list">{chats.slice(0, 4).map((item) => (
              <li key={item.id}><button type="button" onClick={() => { openConversation(item.id); navigate("workspace"); }}><span className="truncate">{displayTitle(item.title)}</span><small>{relativeTime(item.updated_at)}</small></button></li>
            ))}</ul> : <p className="muted">{conversations.loading ? "Loading" : "Start a chat to ask about this project."}</p>}
          </Section>
          {projects.length > 1 && (
            <Section title="Other projects" aside={<a href={href("projects")}>All projects</a>}>
              <ul className="link-list">{projects.filter((item) => item.id !== project.id).slice(0, 4).map((item) => (
                <li key={item.id}><button type="button" onClick={() => selectProject(item.id)}><FolderKanban size={15} aria-hidden /><span className="truncate">{item.name}</span><small>{relativeTime(item.updated_at ?? "")}</small></button></li>
              ))}</ul>
            </Section>
          )}
        </div>
      </div>
    </Page>
  );
}

function findingsFact(reply: string): string | null {
  const count = readCount(reply, "Findings") ?? readCount(reply, "Findings (including informational)") ?? (parseFindings(reply).length || null);
  return count === null ? null : plural(count, "finding");
}

/** Shows a number only when a saved report really contains it. */
function analysisFact(analysis: Analysis, read: (reply: string) => string | null): { value: string; note?: string } {
  if (analysis.run?.status === "running") return { value: "Running" };
  if (analysis.reply === null) return { value: analysis.loading ? "Loading" : "Not run yet" };
  return { value: read(analysis.reply) ?? "See reply", note: analysis.ranAt ? relativeTime(analysis.ranAt) : undefined };
}

function LoopColumn({ phase, title, children }: { phase: string; title: string; children: ReactNode }) {
  return <section className={`loop-column phase-${phase}`}><h2>{title}</h2><ul>{children}</ul></section>;
}

function Fact({ label, value, note, to }: { label: string; value: ReactNode; note?: string; to: string }) {
  return <li><a href={to}><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</a></li>;
}
