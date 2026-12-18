import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { AgentReport } from "../analysis/AgentReport";

export function ArchitecturePage() {
  const { project } = useWorkspace();
  return (
    <Page title="Architecture summary" description={`What ${project?.name} is for and how its parts connect, written by the model from your source.`}>
      <AgentReport key={project?.id} task="architecture" intro="The agent reads the main files and describes the project's purpose, modules and entry points, citing the paths it used." />
    </Page>
  );
}
