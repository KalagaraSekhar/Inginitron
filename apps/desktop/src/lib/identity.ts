type Account = { email: string; username?: string | null; full_name?: string | null };

/** The name shown everywhere. A server without usernames still gets a sensible label. */
export const accountName = (user: Account) => user.username || user.email.split("@")[0];

export function initials(user: Account): string {
  const words = (user.full_name || accountName(user)).split(/[\s_.-]+/).filter(Boolean);
  const letters = words.length > 1 ? words[0][0] + words.at(-1)![0] : (words[0] ?? "?").slice(0, 2);
  return letters.toUpperCase();
}

/** Mirrors `app/auth/usernames.py`, so people see problems before submitting. The server decides. */
export function usernameProblem(value: string): string {
  const name = value.trim().toLowerCase();
  if (!name) return "";
  if (!/^[a-z]/.test(name)) return "Start with a letter.";
  if (!/^[a-z0-9_-]+$/.test(name)) return "Use only letters, numbers, hyphens and underscores.";
  if (name.length < 3 || name.length > 30) return "Use 3 to 30 characters.";
  return "";
}

export type PasswordRule = { label: string; met: boolean };

/** Mirrors the checks in `app/auth/schemas.py`. */
export function passwordRules(password: string, username: string, email: string): PasswordRule[] {
  const lowered = password.toLowerCase();
  const personal = [username.trim().toLowerCase(), email.trim().toLowerCase().split("@")[0]].filter((part) => part.length >= 4);
  return [
    { label: "12 characters or more", met: password.length >= 12 },
    { label: "At least 5 different characters", met: new Set(password).size >= 5 },
    { label: "Doesn't contain your username or email name", met: password.length > 0 && !personal.some((part) => lowered.includes(part)) },
  ];
}
