import axios from "axios";

type ValidationIssue = { loc?: unknown[]; msg?: string };

function detailToText(detail: unknown): string | null {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = (detail as ValidationIssue[])
      .map((issue) => {
        const field = issue.loc?.filter((part) => part !== "body" && part !== "query").join(".");
        return issue.msg ? (field ? `${field}: ${issue.msg}` : issue.msg) : null;
      })
      .filter((part): part is string => part !== null);
    return parts.length ? parts.join(" ") : null;
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  return null;
}

/** The framework's own 404 for an unknown address. The API's 404s name what is missing. */
export function isMissingRoute(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 404 && (error.response.data as { detail?: unknown } | undefined)?.detail === "Not Found";
}

/** FastAPI returns `detail` as a string, a list of validation issues, or an object. */
export function errorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    if (isMissingRoute(error)) return "The running backend is an older version that doesn't have this feature. Stop it and start it again from the updated project folder.";
    const detail = detailToText((error.response?.data as { detail?: unknown } | undefined)?.detail);
    if (detail) return detail;
    if (error.code === "ECONNABORTED") return "The request timed out before the server answered.";
    if (!error.response) return "Can't reach the INGINITRON API. Check that the backend is running.";
    return `${fallback} (HTTP ${error.response.status})`;
  }
  return error instanceof Error && error.message ? error.message : fallback;
}

/** True when the server answered, so the outcome of the request is known. */
export function serverResponded(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response !== undefined;
}
