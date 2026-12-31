"use client";

import { Suspense, useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { X } from "lucide-react";

import { NAV_ITEMS, activeNavItem } from "@/lib/nav";
import { cn } from "@/lib/utils";

type SidebarProps = { open: boolean; onClose: () => void };

export function Sidebar({ open, onClose }: SidebarProps) {
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (open) closeButton.current?.focus();
  }, [open]);

  return (
    <aside
      id="app-sidebar"
      className={cn(
        "fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-app-border bg-app-sidebar md:visible md:sticky md:top-0 md:h-screen md:shrink-0 md:translate-x-0",
        // Hidden once closed, so its links leave the tab order. Not animated on open: focus moves in at once.
        open ? "translate-x-0 transition-transform" : "invisible -translate-x-full transition-[transform,visibility]",
      )}
    >
      <div className="flex h-14 items-center justify-between px-5">
        <Link href="/upload" className="text-base font-semibold tracking-tight text-white" onClick={onClose}>
          Gotcha
        </Link>
        <button
          ref={closeButton}
          type="button"
          onClick={onClose}
          aria-label="Close navigation"
          className="-mr-2 inline-flex size-11 items-center justify-center rounded-md text-app-muted hover:text-white md:hidden"
        >
          <X className="size-5" aria-hidden />
        </button>
      </div>

      <nav aria-label="Main" className="flex-1 px-3 py-2">
        {/* Reading the URL suspends on routes with runtime params (Next 16): links render first, highlight after. */}
        <Suspense fallback={<NavLinks onClose={onClose} />}>
          <ActiveNavLinks onClose={onClose} />
        </Suspense>
      </nav>
    </aside>
  );
}

function ActiveNavLinks({ onClose }: { onClose: () => void }) {
  return <NavLinks onClose={onClose} activeHref={activeNavItem(usePathname())?.href} />;
}

function NavLinks({ onClose, activeHref }: { onClose: () => void; activeHref?: string }) {
  return (
    <ul className="space-y-1">
      {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
        const isActive = activeHref === href;
        return (
          <li key={href}>
            <Link
              href={href}
              onClick={onClose}
              aria-current={isActive ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors pointer-coarse:min-h-11",
                isActive ? "bg-app-accent/10 text-app-accent" : "text-app-muted hover:bg-white/5 hover:text-white",
              )}
            >
              <Icon className="size-4" aria-hidden />
              {label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
