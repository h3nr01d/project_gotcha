"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";

import { getBrowserSupabase } from "@/lib/supabase/browser";

export function SignOutButton() {
  const [busy, setBusy] = useState(false);

  async function signOut() {
    setBusy(true);
    // Local scope clears this browser even if the network call fails. SessionWatcher sees
    // SIGNED_OUT and leaves for /login (in every open tab).
    const { error } = (await getBrowserSupabase()?.auth.signOut({ scope: "local" })) ?? {};
    if (error) setBusy(false);
  }

  return (
    <button
      type="button"
      onClick={signOut}
      disabled={busy}
      className="ml-auto inline-flex items-center gap-2 rounded-md px-2.5 py-1.5 pointer-coarse:min-h-11 text-sm text-app-muted hover:bg-white/5 hover:text-white disabled:opacity-50"
    >
      <LogOut className="size-4" aria-hidden />
      Sign out
    </button>
  );
}
