import type { ReactNode } from "react";
import { FolderKanban } from "lucide-react";
import { navigate } from "../lib/router";
import { useWorkspace } from "../state/workspace";
import { Button } from "../ui/controls";
import { EmptyState, ErrorState, Skeleton } from "../ui/feedback";

export function Page({ title, description, actions, tabs, children, wide = false }: {
  title: string; description?: ReactNode; actions?: ReactNode; tabs?: ReactNode; children: ReactNode; wide?: boolean;
}) {
  return (
    <div className={`page${wide ? " page-wide" : ""}`}>
      <header className="page-head">
        <div><h1>{title}</h1>{description && <p>{description}</p>}</div>
        {actions && <div className="page-actions">{actions}</div>}
      </header>
      {tabs}
      {children}
    </div>
  );
}

export function Section({ title, aside, children, className = "" }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`section ${className}`}>
      <header className="section-head"><h2>{title}</h2>{aside}</header>
      {children}
    </section>
  );
}

/** Renders children only once a project is selected. */
export function RequireProject({ children }: { children: ReactNode }) {
  const { project, projectsLoading, projectsError, reloadProjects } = useWorkspace();
  if (project) return children;
  if (projectsLoading) return <div className="page"><Skeleton rows={5} label="Loading projects" /></div>;
  if (projectsError) return <div className="page"><ErrorState message={projectsError} onRetry={reloadProjects} /></div>;
  return (
    <div className="page">
      <EmptyState icon={FolderKanban} title="Add a project first" action={<Button variant="primary" onClick={() => navigate("projects")}>Go to projects</Button>}>
        This area works on the files of one project. Import a folder or create an empty project to begin.
      </EmptyState>
    </div>
  );
}
