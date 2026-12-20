
import axios, { type InternalAxiosRequestConfig } from "axios";

const LOCAL_API = "http://localhost:8765";

/**
 * The packaged Windows app is served from http://tauri.localhost.
 * Keeping the API on api.tauri.localhost makes the refresh cookie same-site.
 */
const PACKAGED_API = "http://api.tauri.localhost:8765";

type ViteRuntimeEnv = {
  VITE_API_BASE_URL?: string;
  DEV?: boolean;
  PROD?: boolean;
};

const viteEnv = (
  import.meta as ImportMeta & { env?: ViteRuntimeEnv }
).env ?? {};

function resolveApiBaseUrl(): string {
  const configured = viteEnv.VITE_API_BASE_URL?.trim();

  if (configured) {
    let parsed: URL;
    try {
      parsed = new URL(configured);
    } catch {
      throw new Error("VITE_API_BASE_URL must be a valid absolute URL.");
    }

    if (
      !["http:", "https:"].includes(parsed.protocol)
      || parsed.username
      || parsed.password
      || parsed.search
      || parsed.hash
    ) {
      throw new Error(
        "VITE_API_BASE_URL must use HTTP(S) and must not contain credentials, a query, or a fragment.",
      );
    }

    if (viteEnv.PROD && parsed.protocol !== "https:" && parsed.hostname !== "localhost") {
      throw new Error("Production VITE_API_BASE_URL must use HTTPS.");
    }

    return configured.replace(/\/$/, "");
  }

  const hostname = typeof window === "undefined"
    ? ""
    : window.location.hostname;

  if (hostname === "tauri.localhost") {
    return PACKAGED_API;
  }

  if (
    viteEnv.DEV
    && (hostname === "localhost" || hostname === "127.0.0.1")
  ) {
    return LOCAL_API;
  }

  throw new Error(
    "VITE_API_BASE_URL is required for hosted builds. Configure it with the backend API origin before building the frontend.",
  );
}

export const API_BASE_URL = resolveApiBaseUrl();

// Authenticated user profile
export type AuthUser = {
  id: string;
  email: string;
  username: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
};

// Standard access-token response
export type TokenResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
};

// MFA challenge response
export type MfaChallenge = {
  mfa_required: true;
  challenge_token: string;
  expires_in: number;
};

// Login can either authenticate directly or request MFA verification.
export type LoginResult =
  | {
      kind: "signed-in";
      user: AuthUser;
    }
  | {
      kind: "mfa-required";
      challenge: MfaChallenge;
    };

// Registration details
export type Registration = {
  username: string;
  fullName: string;
  email: string;
  password: string;
};

let accessToken: string | null = null;
let refreshInFlight: Promise<string> | null = null;

export const authApi = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
});

let onSessionExpired: (() => void) | null = null;

/** Called once the refresh cookie is rejected. */
export function setSessionExpiredHandler(
  handler: (() => void) | null,
) {
  onSessionExpired = handler;
}

function setAccessToken(token: string | null) {
  accessToken = token;
}

// Attach the access token to authenticated API requests.
authApi.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    if (accessToken) {
      config.headers.Authorization = `Bearer ${accessToken}`;
    }

    return config;
  },
);

// Refresh access token using the secure refresh cookie.
async function refreshAccessToken(): Promise<string> {
  if (!refreshInFlight) {
    refreshInFlight = axios
      .post<TokenResponse>(
        `${API_BASE_URL}/api/auth/refresh`,
        {},
        { withCredentials: true },
      )
      .then(({ data }) => {
        setAccessToken(data.access_token);
        return data.access_token;
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }

  return refreshInFlight;
}

// Handle expired access tokens.
authApi.interceptors.response.use(
  response => response,
  async error => {
    const original = error.config as
      | (InternalAxiosRequestConfig & { _authRetry?: boolean })
      | undefined;

    const url = String(original?.url ?? "");

    if (
      error.response?.status !== 401
      || !original
      || original._authRetry
      || url.includes("/api/auth/")
    ) {
      return Promise.reject(error);
    }

    original._authRetry = true;

    try {
      const token = await refreshAccessToken();

      original.headers.Authorization = `Bearer ${token}`;

      return authApi(original);
    } catch (refreshError) {
      // A network failure alone does not mean the session has expired.
      if (
        axios.isAxiosError(refreshError)
        && refreshError.response?.status === 401
      ) {
        setAccessToken(null);
        onSessionExpired?.();
      }

      return Promise.reject(refreshError);
    }
  },
);

// Login: supports both normal authentication and MFA challenges.
export async function signIn(
  email: string,
  password: string,
): Promise<LoginResult> {
  // Prevent a previous user's access token from being reused.
  setAccessToken(null);

  const { data } = await axios.post<
    TokenResponse | MfaChallenge
  >(
    `${API_BASE_URL}/api/auth/login`,
    { email, password },
    { withCredentials: true },
  );

  // MFA-enabled account: wait for authenticator verification.
  if ("mfa_required" in data && data.mfa_required === true) {
    return {
      kind: "mfa-required",
      challenge: data,
    };
  }

  // Normal login: explicitly narrow the response to TokenResponse.
  const tokenData = data as TokenResponse;

  setAccessToken(tokenData.access_token);

  try {
    const profile = await authApi.get<AuthUser>(
      "/api/auth/me",
    );

    return {
      kind: "signed-in",
      user: profile.data,
    };
  } catch (error) {
    setAccessToken(null);
    throw error;
  }
}

// Verify MFA challenge using an authenticator or recovery code.
export async function verifyMfaLogin(
  challengeToken: string,
  code: string,
): Promise<AuthUser> {
  setAccessToken(null);

  const { data } = await axios.post<TokenResponse>(
    `${API_BASE_URL}/api/auth/mfa/verify-login`,
    {
      challenge_token: challengeToken,
      code,
    },
    { withCredentials: true },
  );

  setAccessToken(data.access_token);

  try {
    const profile = await authApi.get<AuthUser>(
      "/api/auth/me",
    );

    return profile.data;
  } catch (error) {
    setAccessToken(null);
    throw error;
  }
}

// Register a new user.
export async function signUp({
  username,
  fullName,
  email,
  password,
}: Registration): Promise<AuthUser> {
  const { data } = await axios.post<AuthUser>(
    `${API_BASE_URL}/api/auth/register`,
    {
      username,
      email,
      password,
      full_name: fullName || null,
    },
    { withCredentials: true },
  );

  return data;
}

// Update the authenticated user's profile.
export async function updateProfile(
  changes: {
    username?: string;
    full_name?: string;
  },
): Promise<AuthUser> {
  const { data } = await authApi.patch<AuthUser>(
    "/api/auth/me",
    changes,
  );

  return data;
}

// Restore an existing authenticated session.
export async function restoreAuthSession(): Promise<AuthUser | null> {
  try {
    await refreshAccessToken();

    const { data } = await authApi.get<AuthUser>(
      "/api/auth/me",
    );

    return data;
  } catch {
    setAccessToken(null);
    return null;
  }
}

// Sign out and clear the local access token.
export async function signOut(): Promise<void> {
  try {
    await axios.post(
      `${API_BASE_URL}/api/auth/logout`,
      {},
      { withCredentials: true },
    );
  } finally {
    setAccessToken(null);
  }
}

// Check whether the backend API is reachable.
export async function checkHealth(
  signal?: AbortSignal,
): Promise<boolean> {
  try {
    const { data } = await axios.get<{ status?: string }>(
      `${API_BASE_URL}/health`,
      {
        timeout: 8000,
        signal,
      },
    );

    return data?.status === "ok";
  } catch {
    return false;
  }
}
