import { ShieldCheck } from "lucide-react";
import { plural } from "../../lib/format";
import { Page } from "../../shell/Page";
import { useWorkspace } from "../../state/workspace";
import { EmptyState } from "../../ui/feedback";
import { CheckFrame } from "../analysis/CheckFrame";
import { useCheck } from "../analysis/useCheck";
import { FindingsTable } from "./FindingsTable";

const COPY = {
  quality: {
    title: "Code quality",
    description: "Long functions, high complexity and repeated code in Python files.",
    limits: "Python only. Complexity is approximate and duplicates are exact structural matches, so treat each finding as a place to look, not a defect.",
  },
  security: {
    title: "Security analysis",
    description: "Risky patterns in Python files, such as eval, shell commands and hardcoded secrets.",
    limits: "Pattern matching, not a security audit. It doesn't trace data flow or prove that something can be exploited, and code without findings isn't proven safe.",
  },
};

export function FindingsPage({ kind }: { kind: "quality" | "security" }) {
  const { project } = useWorkspace();
  const quality = useCheck("quality", kind === "quality");
  const security = useCheck("security", kind === "security");
  const check = kind === "quality" ? quality : security;
  const { title, description, limits } = COPY[kind];
  return (
    <Page wide title={title} description={description}>
      <CheckFrame key={`${project?.id}:${kind}`} check={check} limits={limits}>
        {(data) => data.findings.length
          ? <FindingsTable findings={data.findings} filesAnalyzed={data.files_analyzed} />
          : <EmptyState icon={ShieldCheck} title={data.files_analyzed ? "No findings" : "No Python files to check"}>{data.files_analyzed ? `${plural(data.files_analyzed, "Python file")} read.` : "This check only reads Python."}</EmptyState>}
      </CheckFrame>
    </Page>
  );
}
