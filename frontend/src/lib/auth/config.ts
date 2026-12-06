/**
 * Public Supabase settings, used for sign-in only (DEC: the browser never queries tables).
 * The anon key is public by design; RLS with no policies plus revoked grants keep tables closed.
 */
export type SupabaseConfig = { url: string; anonKey: string };

export function supabaseConfig(): SupabaseConfig | null {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  return url && anonKey ? { url, anonKey } : null;
}

/** Backend base URL, without a trailing slash. */
export function apiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
}
