import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import { supabaseConfig } from "@/lib/auth/config";
import { hasAuthCookie, isPublicPath, loginPath } from "@/lib/auth/paths";

/**
 * Route guard (FR-040). An optimistic check, as the Next 16 docs advise: it verifies the session
 * JWT from the cookie (refreshing it if needed) and redirects to /login without one. The backend
 * still verifies the bearer token on every API call (FR-041), so this is not the authorisation layer.
 */
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (isPublicPath(pathname)) return NextResponse.next();

  const toLogin = (reason?: Parameters<typeof loginPath>[1]) =>
    NextResponse.redirect(new URL(loginPath(pathname + search, reason), request.url));

  const cfg = supabaseConfig();
  if (!cfg) return toLogin("unconfigured"); // fail closed

  let response = NextResponse.next({ request });
  const supabase = createServerClient(cfg.url, cfg.anonKey, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (cookies) => {
        cookies.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        cookies.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
      },
    },
  });

  const { data, error } = await supabase.auth.getClaims();
  if (error || !data?.claims) {
    const hadSession = hasAuthCookie(request.cookies.getAll().map((c) => c.name));
    const redirect = toLogin(hadSession ? "expired" : undefined);
    response.cookies.getAll().forEach((c) => redirect.cookies.set(c)); // keep cleared/refreshed cookies
    return redirect;
  }
  return response;
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|webp)$).*)"],
};
