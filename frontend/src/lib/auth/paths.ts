/** Routes reachable without a session (FR-040: every app route except sign-in needs one). */
export const PUBLIC_PATHS = ["/login", "/auth/callback"] as const;

export const DEFAULT_AFTER_LOGIN = "/upload";

export type LoginReason = "expired" | "link" | "unconfigured";

export function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/**
 * Where to send the user after sign-in. Only same-origin absolute paths are allowed, so a
 * crafted `?next=` cannot redirect to another site (`//evil.example`, `https://…`, `/\evil`).
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) {
    return DEFAULT_AFTER_LOGIN;
  }
  if (isPublicPath(raw.split(/[?#]/, 1)[0])) return DEFAULT_AFTER_LOGIN;
  return raw;
}

/** `/login?next=…&reason=…` for a path the user was trying to reach. */
export function loginPath(next?: string, reason?: LoginReason): string {
  const params = new URLSearchParams();
  const target = safeNextPath(next);
  if (target !== DEFAULT_AFTER_LOGIN) params.set("next", target);
  if (reason) params.set("reason", reason);
  const qs = params.toString();
  return qs ? `/login?${qs}` : "/login";
}

/** True if the request carries a Supabase auth cookie (chunked cookies included). */
export function hasAuthCookie(names: Iterable<string>): boolean {
  for (const name of names) if (/^sb-.+-auth-token(\.\d+)?$/.test(name)) return true;
  return false;
}
