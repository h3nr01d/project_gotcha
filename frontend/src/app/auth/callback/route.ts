import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { supabaseConfig } from "@/lib/auth/config";
import { loginPath, safeNextPath } from "@/lib/auth/paths";

/** Magic-link landing: exchange the one-time code for a session cookie, then continue. */
export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  const next = safeNextPath(request.nextUrl.searchParams.get("next"));
  const cfg = supabaseConfig();

  if (code && cfg) {
    const store = await cookies();
    const supabase = createServerClient(cfg.url, cfg.anonKey, {
      cookies: {
        getAll: () => store.getAll(),
        setAll: (list) => list.forEach(({ name, value, options }) => store.set(name, value, options)),
      },
    });
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) return NextResponse.redirect(new URL(next, request.url));
  }
  return NextResponse.redirect(new URL(loginPath(next, cfg ? "link" : "unconfigured"), request.url));
}
