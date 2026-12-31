import type { Metadata } from "next";
import Link from "next/link";

import { Button } from "@/components/ui/button";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <main id="main" className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-white">Page not found</h1>
        <p className="text-sm text-app-muted">The link may be wrong, or the page may have moved.</p>
      </div>
      <Button asChild>
        <Link href="/uploads">Go to Uploads</Link>
      </Button>
    </main>
  );
}
