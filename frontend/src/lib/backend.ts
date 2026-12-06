"use client";

import { apiBaseUrl } from "@/lib/auth/config";
import { loginPath } from "@/lib/auth/paths";
import { getBrowserSupabase } from "@/lib/supabase/browser";

export class SessionExpiredError extends Error {
  constructor() {
    super("Session expired");
    this.name = "SessionExpiredError";
  }
}

/** Send the user to sign-in, coming back to the current page afterwards. */
export function redirectToLogin(reason?: Parameters<typeof loginPath>[1]): void {
  const here = window.location.pathname + window.location.search;
  window.location.assign(loginPath(here, reason));
}

/**
 * fetch() to the backend with the session's access token as a Bearer header (FR-040/041).
 * getSession() refreshes an expired access token first. A 401 means the session is gone:
 * sign out locally and go to /login. PRO-35 builds the typed API client on top of this.
 */
export async function backendFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const supabase = getBrowserSupabase();
  const token = supabase ? (await supabase.auth.getSession()).data.session?.access_token : undefined;
  if (!supabase || !token) {
    redirectToLogin(supabase ? "expired" : "unconfigured");
    throw new SessionExpiredError();
  }

  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${apiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`, { ...init, headers });

  if (res.status === 401) {
    await supabase.auth.signOut({ scope: "local" });
    redirectToLogin("expired");
    throw new SessionExpiredError();
  }
  return res;
}
