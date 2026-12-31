"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeNextPath, type LoginReason } from "@/lib/auth/paths";
import { getBrowserSupabase } from "@/lib/supabase/browser";

const REASON_TEXT: Record<LoginReason, string> = {
  expired: "Your session has expired. Sign in again to continue.",
  link: "That sign-in link is invalid or has expired. Request a new one.",
  unconfigured: "Sign-in is not configured for this environment.",
};

type State = "idle" | "sending" | "sent" | "error";

/** Why the user landed here (expired session, bad link). Reads the URL, so it renders after load. */
function ReasonNotice() {
  const reason = useSearchParams().get("reason") as LoginReason | null;
  const text = reason && REASON_TEXT[reason];
  return text ? <Notice text={text} /> : null;
}

function Notice({ text }: { text: string }) {
  return (
    <p role="alert" className="rounded-lg border border-app-border bg-white/5 px-3 py-2 text-sm text-white">
      {text}
    </p>
  );
}

export function LoginForm() {
  const [email, setEmail] = useState("");
  const [state, setState] = useState<State>("idle");
  const supabase = getBrowserSupabase();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!supabase) return;
    setState("sending");
    const next = safeNextPath(new URLSearchParams(window.location.search).get("next"));
    const redirect = new URL("/auth/callback", window.location.origin);
    redirect.searchParams.set("next", next);
    const { error } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: redirect.toString(), shouldCreateUser: false },
    });
    // Same message either way, so the form does not reveal which emails have accounts.
    setState(error && error.status !== 400 && error.status !== 422 ? "error" : "sent");
  }

  return (
    <div className="space-y-4">
      {supabase ? (
        <Suspense fallback={null}>
          <ReasonNotice />
        </Suspense>
      ) : (
        <Notice text={REASON_TEXT.unconfigured} />
      )}

      {state === "sent" ? (
        <div className="space-y-3">
          <p role="status" className="text-sm text-white">
            If that address has access, a sign-in link is on its way. Check your inbox and spam folder.
          </p>
          <Button type="button" variant="outline" onClick={() => setState("idle")}>
            Use a different email
          </Button>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-3">
          <div className="space-y-1.5">
            <label htmlFor="email" className="text-sm font-medium text-white">
              Work email
            </label>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={!supabase || state === "sending"}
            />
          </div>
          <Button type="submit" className="w-full" disabled={!supabase || state === "sending"}>
            {state === "sending" ? "Sending…" : "Email me a sign-in link"}
          </Button>
          {state === "error" && (
            <p role="alert" className="text-sm text-app-danger">
              Could not send the link. Try again in a moment.
            </p>
          )}
        </form>
      )}
    </div>
  );
}
