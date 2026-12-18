import { useMemo } from "react";
import { ArrowRight, FlaskConical, FolderUp, GitPullRequestArrow, RotateCw, TriangleAlert, type LucideIcon } from "lucide-react";
import { displayTitle, isAnalysis } from "../../lib/analyses";
import { buildCodebase } from "../../lib/codebase";
import { plural, relativeTime } from "../../lib/format";
import { accountName } from "../../lib/identity";
import { href, navigate } from "../../lib/router";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Button } from "../../ui/controls";
import { Elapsed, EmptyState, ErrorState, EvidenceMark, Notice, Skeleton } from "../../ui/feedback";
import { Mark } from "../../ui/Logo";
import { ActivityFeed } from "../activity/ActivityFeed";
import { useActivity } from "../activity/useActivity";
import { useCheck } from "../analysis/useCheck";
import { CodeMap } from "./CodeMap";
import { Hotspots, Health, Issues, ProjectSummary, Surface } from "./Intelligence";

/** Larger projects are checked on request, so opening the overview stays quick. */
const AUTO_CHECK_FILES = 600;

function greeting(hour = new Date().getHours()): string {
  return hour < 5 ? "Good evening" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

export function OverviewPage() {
  const { project, projects, projectsLoading, projectsError, reloadProjects, user, openConversation } = useWorkspace();
  const title = `${greeting()}, ${accountName(user)}`;
  if (projectsLoading) return <Page title={title}><Skeleton rows={7} label="Loading your workspace" /></Page>;
  if (projectsError && !projects.length) return <Page title={title}><ErrorState message={projectsError} onRetry={reloadProjects} /></Page>;
  if (!project) {
    return (
      <Page title={title}>
        <EmptyState icon={FolderUp} title="Bring in your first project" action={<Button variant="primary" onClick={() => navigate("projects")}>Add a project</Button>}>
          Import a folder and INGINITRON can explain it, check it for problems and propose changes for you to approve.
        </EmptyState>
      </Page>
    );
  }
  return (
    <Page wide title={title} description={<>Working in <a href={href("projects", project.id)}>{project.name}</a></>}
      actions={<Button variant="primary" onClick={() => { openConversation(null); navigate("workspace"); }}>Start a chat</Button>}>
      <ProjectOverview key={project.id} />
    </Page>
  );
}

function ProjectOverview() {
  const { project, projects, conversations, openConversation, runs, patches, tree, selectProject, tests } = useWorkspace();
  const { events, memories, loading, error, reload } = useActivity();
  const files = tree.data?.items.filter((item) => item.kind === "file") ?? [];
  const python = files.filter((item) => item.name.endsWith(".py")).length;
  const automatic = files.length > 0 && python <= AUTO_CHECK_FILES;
  const check = useCheck("profile", automatic);
  const profile = check.data;
  const items = tree.data?.items;
  const code = useMemo(() => buildCodebase(items ?? [], profile), [items, profile]);

  const chats = (conversations.data ?? []).filter((item) => !isAnalysis(item.title));
  const running = runs.filter((run) => run.status === "running");
  const waiting = patches.filter((patch) => patch.status === "waiting" && patch.projectId === project?.id);
  const failedRuns = runs.filter((run) => run.status === "failed" && run.projectId === project?.id);
  const active = memories.data?.filter((item) => item.status === "active").length ?? 0;
  const candidates = memories.data?.filter((item) => item.status === "candidate").length ?? 0;

  const attention: { icon: LucideIcon; text: string; action: string; to: string; tone: "warning" | "danger" }[] = [];
  if (tree.data && !files.length) attention.push({ icon: FolderUp, text: "This project has no files, so there is nothing to read yet", action: "Import a folder", to: href("projects", project!.id), tone: "warning" });
  if (waiting.length) attention.push({ icon: GitPullRequestArrow, text: `${plural(waiting.length, "patch", "patches")} waiting for your approval`, action: "Review", to: href("patches", waiting[0].id), tone: "warning" });
  if (tests.result?.status === "failed") attention.push({ icon: FlaskConical, text: "The last sandbox test run did not pass", action: "See output", to: href("tests"), tone: "danger" });
  if (failedRuns.length) attention.push({ icon: TriangleAlert, text: `${plural(failedRuns.length, "agent request")} failed`, action: "See requests", to: href("agents"), tone: "danger" });

  return (
    <>
      {attention.length > 0 && (
        <section className="attention" aria-label="Needs your attention">
          <ul>{attention.map((item) => (
            <li key={item.text} className={`tone-${item.tone}`}><a href={item.to}><item.icon size={17} aria-hidden /><span>{item.text}</span><strong>{item.action}<ArrowRight size={14} aria-hidden /></strong></a></li>
          ))}</ul>
        </section>
      )}

      {tree.error && !tree.data ? <ErrorState message={tree.error} onRetry={tree.reload} /> : !tree.data ? <Skeleton rows={8} label="Reading the project" /> : files.length > 0 && (
        <>
          {profile ? <ProjectSummary code={code} profile={profile} /> : check.error ? <Notice tone="warning" title="The code could not be analysed" action={<Button size="sm" onClick={check.refresh}>Try again</Button>}>{check.error} Files are still sorted by kind, using the file list.</Notice>
            : check.loading || automatic ? <p className="reading" role="status"><Mark size={18} motion="busy" />Reading {plural(files.length, "file")} to find structure, risk and health</p>
            : <Notice title="This is a large project" action={<Button size="sm" onClick={check.refresh}>Analyse it</Button>}>Reading {python.toLocaleString()} Python files can take a while, so it starts when you ask.</Notice>}

          <Section title="Code map" aside={profile && <span className="inline-actions"><EvidenceMark level="static" />{check.at !== null && <span className="muted">Read {relativeTime(check.at)}</span>}<Button size="sm" icon={RotateCw} busy={check.loading} onClick={() => { tree.reload(); check.refresh(); }}>Read again</Button></span>}>
            {tree.data.truncated && <Notice tone="warning">Only the first 5,000 entries of this project are covered.</Notice>}
            <CodeMap code={code} measured={Boolean(profile)} />
          </Section>

          {profile && (
            <>
              {profile.errors.length > 0 && <details className="disclosure"><summary>{plural(profile.errors.length, "Python file")} could not be read</summary><ul className="plain-list mono">{profile.errors.map((item) => <li key={item}>{item}</li>)}</ul></details>}
              <div className="columns">
                <Hotspots code={code} />
                <div className="stack"><Health code={code} /><Issues code={code} profile={profile} /></div>
              </div>
              <Surface code={code} />
            </>
          )}
        </>
      )}

      {running.length > 0 && (
        <Section title="Running now">
          <ul className="feed">{running.map((run) => (
            <li key={run.id}><a href={href("agents")}><Mark size={18} motion="busy" /><span className="feed-text"><strong>{run.kind === "chat" ? "Chat request" : "AI report"}</strong><span className="truncate">{run.label}</span></span><Elapsed since={run.startedAt} /></a></li>
          ))}</ul>
        </Section>
      )}

      <div className="columns">
        <Section title="Recent activity" aside={<a href={href("activity")}>All activity</a>}>
          {error && <ErrorState message={error} onRetry={reload} />}
          {loading ? <Skeleton rows={5} /> : events.length ? <ActivityFeed events={events.slice(0, 6)} /> : !error && <p className="muted">Nothing has happened in this project yet.</p>}
        </Section>
        <div className="stack">
          <Section title="Conversations" aside={<a href={href("conversations")}>{chats.length > 4 ? `All ${chats.length}` : "All conversations"}</a>}>
            {chats.length ? <ul className="link-list">{chats.slice(0, 4).map((item) => (
              <li key={item.id}><button type="button" onClick={() => { openConversation(item.id); navigate("workspace"); }}><span className="truncate">{displayTitle(item.title)}</span><small>{relativeTime(item.updated_at)}</small></button></li>
            ))}</ul> : <p className="muted">{conversations.loading ? "Loading" : conversations.error || "Start a chat to ask about this project."}</p>}
          </Section>
          <Section title="Engineering memory" aside={<a href={href("memory")}>{active || candidates ? "Open memory" : "Add a memory"}</a>}>
            <p className="muted">{memories.error || (!memories.data ? "Loading" : !active && !candidates ? "No decisions or lessons saved for this project yet." : `${plural(active, "saved memory", "saved memories")}${candidates ? `, ${candidates} waiting for review` : ""}.`)}</p>
          </Section>
          {projects.length > 1 && (
            <Section title="Other projects" aside={<a href={href("projects")}>All projects</a>}>
              <ul className="link-list">{projects.filter((item) => item.id !== project?.id).slice(0, 4).map((item) => (
                <li key={item.id}><button type="button" onClick={() => selectProject(item.id)}><span className="truncate">{item.name}</span><small>{relativeTime(item.updated_at ?? "")}</small></button></li>
              ))}</ul>
            </Section>
          )}
        </div>
      </div>
    </>
  );
}
