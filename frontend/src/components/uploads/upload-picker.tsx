"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "@/components/data/states";
import { api } from "@/lib/api";
import { formatPayPeriod } from "@/lib/uploads";
import { useApi } from "@/lib/use-api";

/** Cases and networks belong to one upload: choose which completed one to open. */
export function UploadPicker({ base }: { base: "/cases" | "/network" }) {
  const { data, error, loading, reload } = useApi("uploads:1", () => api.listUploads());

  if (loading) return <LoadingState label="Loading uploads…" rows={3} />;
  if (error !== undefined) return <ErrorState error={error} onRetry={reload} />;
  const completed = data?.items.filter((u) => u.status === "completed") ?? [];
  if (completed.length === 0) {
    return (
      <EmptyState title="No analysed uploads to show yet.">
        <Link href="/upload" className="text-app-accent hover:underline">
          Upload a payroll CSV
        </Link>
        , or check progress on{" "}
        <Link href="/uploads" className="text-app-accent hover:underline">
          Uploads
        </Link>
        .
      </EmptyState>
    );
  }
  return (
    <div className="max-w-2xl space-y-3">
      <ul aria-label="Analysed uploads" className="divide-y divide-app-border overflow-hidden rounded-xl border border-app-border bg-white/[0.02]">
        {completed.map((u) => (
          <li key={u.id}>
            <Link
              href={`${base}/${encodeURIComponent(u.id)}`}
              className="flex items-center justify-between gap-4 px-4 py-3 hover:bg-white/5 focus-visible:-outline-offset-2"
            >
              <span className="min-w-0">
                <span className="block text-sm font-medium break-words text-white">{u.filename}</span>
                <span className="block text-xs text-app-muted">
                  {formatPayPeriod(u.pay_period)} · {u.total_rows.toLocaleString("en-NG")} rows
                </span>
              </span>
              <ChevronRight className="size-4 shrink-0 text-app-muted" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
      {data && data.total > data.items.length && (
        <p className="text-sm text-app-muted">
          These are your most recent uploads. Find older ones on{" "}
          <Link href="/uploads" className="text-app-accent hover:underline">
            Uploads
          </Link>
          .
        </p>
      )}
    </div>
  );
}
