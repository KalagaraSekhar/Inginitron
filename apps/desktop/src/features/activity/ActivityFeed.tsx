import { BookMarked, FlaskConical, FolderKanban, GitPullRequest, MessageSquare, ScanSearch, type LucideIcon } from "lucide-react";
import type { ActivityEvent } from "../../lib/activity";
import { fullTime, relativeTime } from "../../lib/format";
import type { Page } from "../../lib/router";
import { href } from "../../lib/router";

const ICONS: Record<ActivityEvent["kind"], LucideIcon> = {
  project: FolderKanban, chat: MessageSquare, analysis: ScanSearch, memory: BookMarked, patch: GitPullRequest, test: FlaskConical,
};

export function ActivityFeed({ events }: { events: ActivityEvent[] }) {
  return (
    <ul className="feed">
      {events.map((event) => {
        const Icon = ICONS[event.kind];
        const [page, ...rest] = event.target;
        return (
          <li key={event.id}><a href={href(page as Page, ...rest)}>
            <Icon size={15} aria-hidden /><span className="feed-text"><strong>{event.title}</strong><span className="truncate">{event.detail}</span></span>
            <time title={fullTime(event.at)}>{relativeTime(event.at)}</time>
          </a></li>
        );
      })}
    </ul>
  );
}
