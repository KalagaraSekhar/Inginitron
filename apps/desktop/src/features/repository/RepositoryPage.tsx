import { navigate, useRoute } from "../../lib/router";
import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { Tabs } from "../../ui/controls";
import { AnalysisPanel } from "../analysis/AnalysisPanel";
import { useAnalysis } from "../analysis/useAnalysis";
import { DependenciesTab } from "./DependenciesTab";
import { ExplorerTab } from "./ExplorerTab";
import { ImpactTab } from "./ImpactTab";

const TABS = [
  { id: "files", label: "Files" }, { id: "dependencies", label: "Dependencies" }, { id: "impact", label: "Change impact" }, { id: "summary", label: "Summary" },
] as const;
type Tab = (typeof TABS)[number]["id"];

export function RepositoryPage() {
  const { project } = useWorkspace();
  const { parts } = useRoute();
  const tab: Tab = TABS.find((item) => item.id === parts[0])?.id ?? "files";
  return (
    <Page wide title="Repository" description={`What is in ${project?.name} and how it fits together.`}
      tabs={<Tabs label="Repository views" panelId="repository-panel" value={tab} onChange={(next) => navigate("repository", next)} items={[...TABS]} />}>
      <div id="repository-panel" role="tabpanel" key={project?.id}>
        {tab === "files" && <ExplorerTab path={parts[0] === "files" ? parts[1] ?? null : null} />}
        {tab === "dependencies" && <DependenciesTab />}
        {tab === "impact" && <ImpactTab key={parts[1]} initial={parts[1] ?? ""} />}
        {tab === "summary" && <SummaryTab />}
      </div>
    </Page>
  );
}

function SummaryTab() {
  const analysis = useAnalysis("summary");
  return (
    <AnalysisPanel analysis={analysis} evidence="agent" intro="The agent reads the project's main files and describes its purpose, modules and entry points."
      limits="Written by the model from the files it chose to read. Check the cited paths before relying on a claim." />
  );
}
