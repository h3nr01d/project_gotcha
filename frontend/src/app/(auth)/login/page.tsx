import type { Metadata } from "next";

import { LoginForm } from "@/components/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main id="main" className="flex min-h-screen items-center justify-center px-4">
      <section aria-labelledby="login-title" className="w-full max-w-sm space-y-6">
        <div className="space-y-1">
          <p className="pb-4 text-base font-semibold tracking-tight text-app-accent">Gotcha</p>
          <h1 id="login-title" className="text-2xl font-semibold tracking-tight text-white">
            Sign in
          </h1>
          <p className="text-sm text-app-muted">We will email you a one-time sign-in link.</p>
        </div>
        <LoginForm />
      </section>
    </main>
  );
}
