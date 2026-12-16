import axios, { type InternalAxiosRequestConfig } from "axios";

export const API_BASE_URL = (
  (import.meta as ImportMeta & { env?: Record<string, string> }).env?.VITE_API_BASE_URL
  || "http://127.0.0.1:8765"
).replace(/\/$/, "");

export type AuthUser = {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
};

type TokenResponse = { access_token: string; token_type: string; expires_in: number };
let accessToken: string | null = null;
let refreshInFlight: Promise<string> | null = null;

export const authApi = axios.create({ baseURL: API_BASE_URL, withCredentials: true });

let onSessionExpired: (() => void) | null = null;

/** Called once the refresh cookie is rejected, so the app can return to sign-in. */
export function setSessionExpiredHandler(handler: (() => void) | null) {
  onSessionExpired = handler;
}

function setAccessToken(token: string | null) {
  accessToken = token;
}

authApi.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

async function refreshAccessToken(): Promise<string> {
  if (!refreshInFlight) {
    refreshInFlight = axios.post<TokenResponse>(`${API_BASE_URL}/api/auth/refresh`, {}, { withCredentials: true })
      .then(({ data }) => {
        setAccessToken(data.access_token);
        return data.access_token;
      })
      .finally(() => { refreshInFlight = null; });
  }
  return refreshInFlight;
}

authApi.interceptors.response.use(
  response => response,
  async error => {
    const original = error.config as (InternalAxiosRequestConfig & { _authRetry?: boolean }) | undefined;
    const url = String(original?.url ?? "");
    if (error.response?.status !== 401 || !original || original._authRetry || url.includes("/api/auth/")) {
      return Promise.reject(error);
    }
    original._authRetry = true;
    try {
      const token = await refreshAccessToken();
      original.headers.Authorization = `Bearer ${token}`;
      return authApi(original);
    } catch (refreshError) {
      // A network failure is not proof that the session ended; only a 401 is.
      if (axios.isAxiosError(refreshError) && refreshError.response?.status === 401) {
        setAccessToken(null);
        onSessionExpired?.();
      }
      return Promise.reject(refreshError);
    }
  },
);

export async function signIn(email: string, password: string): Promise<AuthUser> {
  const { data } = await axios.post<TokenResponse>(`${API_BASE_URL}/api/auth/login`, { email, password }, { withCredentials: true });
  setAccessToken(data.access_token);
  const profile = await authApi.get<AuthUser>("/api/auth/me");
  return profile.data;
}

export async function signUp(email: string, password: string): Promise<AuthUser> {
  const { data } = await axios.post<AuthUser>(`${API_BASE_URL}/api/auth/register`, { email, password }, { withCredentials: true });
  return data;
}

export async function restoreAuthSession(): Promise<AuthUser | null> {
  try {
    await refreshAccessToken();
    const { data } = await authApi.get<AuthUser>("/api/auth/me");
    return data;
  } catch {
    setAccessToken(null);
    return null;
  }
}

export async function signOut(): Promise<void> {
  try {
    await axios.post(`${API_BASE_URL}/api/auth/logout`, {}, { withCredentials: true });
  } finally {
    setAccessToken(null);
  }
}

export async function checkHealth(signal?: AbortSignal): Promise<boolean> {
  try {
    const { data } = await axios.get<{ status?: string }>(`${API_BASE_URL}/health`, { timeout: 8000, signal });
    return data?.status === "ok";
  } catch {
    return false;
  }
}
