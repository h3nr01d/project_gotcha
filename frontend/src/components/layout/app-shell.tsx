"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { Menu } from "lucide-react";

import { SignOutButton } from "@/components/auth/sign-out-button";
import { Sidebar } from "@/components/layout/sidebar";
import { pageLabel } from "@/lib/nav";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);

  const menuButton = useRef<HTMLButtonElement>(null);
  // Closing hides the drawer, so keyboard focus goes back to the button that opened it.
  const close = useCallback(() => {
    setOpen(false);
    menuButton.current?.focus();
  }, []);

  // Escape closes the mobile drawer.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close]);

  return (
    <div className="flex min-h-screen">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-app-accent px-3 py-2 text-sm font-semibold text-black focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to main content
      </a>

      {open && (
        <div className="fixed inset-0 z-30 bg-black/60 md:hidden" aria-hidden onClick={close} />
      )}
      <Sidebar open={open} onClose={close} />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-3 border-b border-app-border px-4 md:px-8">
          <button
            ref={menuButton}
            type="button"
            onClick={() => setOpen(true)}
            aria-label="Open navigation"
            aria-controls="app-sidebar"
            aria-expanded={open}
            className="-ml-2 inline-flex size-11 items-center justify-center rounded-md text-app-muted hover:text-white md:hidden"
          >
            <Menu className="size-5" aria-hidden />
          </button>
          <p className="text-sm text-app-muted">
            Gotcha <span aria-hidden>/</span> <span className="text-white">
              <Suspense fallback={null}>
                <PageTitle />
              </Suspense>
            </span>
          </p>
          <SignOutButton />
        </header>
        <main id="main" tabIndex={-1} className="flex-1 px-4 py-6 outline-none md:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}

function PageTitle() {
  return <>{pageLabel(usePathname())}</>;
}
