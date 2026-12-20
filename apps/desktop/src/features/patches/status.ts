
import type { PatchStatus } from "../../state/workspace";
import type { Tone } from "../../ui/feedback";

export const PATCH_STATUS: Record<
  PatchStatus,
  { label: string; tone: Tone; pulse?: boolean }
> = {
  waiting: {
    label: "Ready for manual application",
    tone: "success",
  },
  applying: {
    label: "Applying and testing",
    tone: "engineer",
    pulse: true,
  },
  rejecting: {
    label: "Rejecting",
    tone: "neutral",
    pulse: true,
  },
  applied: {
    label: "Applied, tests passed",
    tone: "success",
  },
  rolled_back: {
    label: "Rolled back",
    tone: "danger",
  },
  critical: {
    label: "Needs manual recovery",
    tone: "danger",
  },
  not_applied: {
    label: "Not applied",
    tone: "danger",
  },
  unknown: {
    label: "Outcome unknown",
    tone: "warning",
  },
  rejected: {
    label: "Rejected",
    tone: "neutral",
  },
  expired: {
    label: "Expired",
    tone: "neutral",
  },
};
