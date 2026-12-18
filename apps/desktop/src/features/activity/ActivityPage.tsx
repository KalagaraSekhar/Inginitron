import { useState } from "react";
import { Activity } from "lucide-react";
import type { ActivityEvent } from "../../lib/activity";
import { Page, Section } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Tabs } from "../../ui/controls";
import { EmptyState, ErrorState, Skeleton } from "../../ui/feedback";
import { ActivityFeed } from "./ActivityFeed";
import { useActivity } from "./useActivity";

type Filter = "all" | ActivityEvent["kind"];
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" }, { id: "chat", label: "Conversations" }, { id: "analysis", label: "AI reports" }, { id: "patch", label: "Patches" }, { id: "test", label: "Tests" }, { id: "memory", label: "Memory" },
];

export function ActivityPage() {
  const { project } = useWorkspace();
  const { events, loading, error, reload } = useActivity();
  const [filter, setFilter] = useState<Filter>("all");
  const days = new Map<string, ActivityEvent[]>();
  for (const event of events) {
    if (filter !== "all" && event.kind !== filter) continue;
    const day = new Date(event.at).toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
    days.set(day, [...(days.get(day) ?? []), event]);
  }

  return (
    <Page title="Activity" description={project ? `The latest change to each item in ${project.name}. Patch decisions and test runs are the ones made on this device.` : "Select a project to see its activity."}
      tabs={<Tabs label="Filter activity" value={filter} onChange={setFilter} items={FILTERS} />}>
      {error && <ErrorState message={error} onRetry={reload} />}
      {loading ? <Skeleton rows={6} /> : days.size ? (
        [...days].map(([day, items]) => <Section key={day} title={day}><ActivityFeed events={items} /></Section>)
      ) : !error && <EmptyState icon={Activity} title="Nothing here yet">Conversations, analyses, memories and patch decisions show up as they happen.</EmptyState>}
    </Page>
  );
}
