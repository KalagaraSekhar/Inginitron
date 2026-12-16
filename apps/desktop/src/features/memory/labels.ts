import type { MemoryStatus, MemoryType } from "../../api/memories";
import type { Tone } from "../../ui/feedback";

export const TYPE_LABELS: Record<MemoryType, string> = {
  architecture: "Architecture", convention: "Convention", debugging: "Debugging", patch_rationale: "Patch rationale",
  configuration: "Configuration", workflow: "Workflow", other: "Other",
};
export const STATUS_LABELS: Record<MemoryStatus, string> = {
  candidate: "Candidate", active: "Active", superseded: "Superseded", archived: "Archived",
};
export const STATUS_TONES: Record<MemoryStatus, Tone> = {
  candidate: "warning", active: "success", superseded: "neutral", archived: "neutral",
};
