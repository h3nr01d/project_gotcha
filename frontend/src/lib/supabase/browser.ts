"use client";

import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";

import { supabaseConfig } from "@/lib/auth/config";

let client: SupabaseClient | null = null;

/** Browser Supabase client for auth calls only. Never use it to query tables. */
export function getBrowserSupabase(): SupabaseClient | null {
  if (client) return client;
  const cfg = supabaseConfig();
  if (!cfg) return null;
  client = createBrowserClient(cfg.url, cfg.anonKey);
  return client;
}
