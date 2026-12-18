import type { AuthUser } from "../auth";
import { initials } from "../lib/identity";

/** Generated from the account's name. The API stores no pictures. */
export function Avatar({ user, size = 30 }: { user: AuthUser; size?: number }) {
  return <span className="avatar" style={{ width: size, height: size, fontSize: size * 0.38 }} aria-hidden="true">{initials(user)}</span>;
}
