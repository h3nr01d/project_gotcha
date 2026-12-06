"use client";

import { useEffect } from "react";

import { redirectToLogin } from "@/lib/backend";
import { getBrowserSupabase } from "@/lib/supabase/browser";

/** Leaves the app as soon as the session ends in this tab or another (sign-out or failed refresh). */
export function SessionWatcher() {
  useEffect(() => {
    const supabase = getBrowserSupabase();
    if (!supabase) return;
    const { data } = supabase.auth.onAuthStateChange((event) => {
      if (event === "SIGNED_OUT") redirectToLogin();
    });
    return () => data.subscription.unsubscribe();
  }, []);
  return null;
}
