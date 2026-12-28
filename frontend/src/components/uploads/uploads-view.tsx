"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { RotateCw } from "lucide-react";

import { UploadStatusBadge } from "@/components/data/badges";
import { EmptyState, ErrorState, LoadingState } from "@/components/data/states";
import { DEFAULT_UPLOAD_PAGE, api } from "@/lib/api";
import { pageCount } from "@/lib/results";
import { POLL_MS, duration, formatPayPeriod, isActive, isRetrying, parsePage, uploadsOffset } from "@/lib/uploads";
import { useApi } from "@/lib/use-api";

const fmt = (iso: string) =>
  new Date(iso).toLocaleString("en-NG", { dateStyle: "medium", timeStyle: "short" });

/** Past uploads with live job status (FR-005). Polls only while a job is queued or analysing. */
export function UploadsView() {
  const router = useRouter();
  const pathname = usePathname();
  const page = parsePage(useSearchParams().get("page"));
  const list = useApi(
    `uploads:${page}`,
    () => api.listUploads({ limit: DEFAULT_UPLOAD_PAGE, offset: uploadsOffset(page) }),
    { keepPrevious: true },
  );
  const { reload } = list;
  const polling = list.data?.items.some(isActive) ?? false;

  useEffect(() => {
    if (!polling) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") reload();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [polling, reload]);

  const go = (p: number) => router.replace(p > 1 ? `${pathname}?page=${p}` : pathname, { scroll: false });
  const pages = list.data ? pageCount(list.data.total, DEFAULT_UPLOAD_PAGE) : 1;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Uploads</h1>
          <p className="text-sm text-app-muted" aria-live="polite">
            {polling ? "Analysis in progress; this list updates automatically." : "Past payroll uploads and their analysis status."}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={reload}
            disabled={list.refreshing}
            className="inline-flex items-center gap-2 rounded-lg border border-app-border px-3 py-1.5 text-sm text-white hover:bg-white/5 disabled:opacity-50"
          >
            <RotateCw className={list.refreshing ? "size-4 animate-spin" : "size-4"} aria-hidden />
            Refresh
          </button>
          <Link href="/upload" className="rounded-lg bg-app-accent px-3 py-1.5 text-sm font-medium text-black hover:bg-app-accent/90">
            New upload
          </Link>
        </div>
      </header>

      {list.loading && <LoadingState label="Loading uploads…" rows={5} />}
      {list.error !== undefined && <ErrorState error={list.error} onRetry={reload} />}

      {list.data && list.data.items.length === 0 && (
        <EmptyState title="No uploads yet.">
          <Link href="/upload" className="text-app-accent hover:underline">
            Upload a payroll CSV
          </Link>{" "}
          to start an analysis.
        </EmptyState>
      )}

      {list.data && list.data.items.length > 0 && (
        <>
          <div className="overflow-x-auto rounded-xl border border-app-border">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Uploads, newest first</caption>
              <thead className="bg-white/[0.03] text-xs uppercase tracking-wide text-app-muted">
                <tr>
                  {["File", "Pay period", "Uploaded", "Rows", "Status", "Took", "Open"].map((h) => (
                    <th key={h} scope="col" className="px-4 py-3 font-medium whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-app-border">
                {list.data.items.map((u) => {
                  const id = encodeURIComponent(u.id);
                  return (
                    <tr key={u.id} className="align-top hover:bg-white/[0.02]">
                      <th scope="row" className="px-4 py-3 font-medium text-white">
                        {u.filename}
                      </th>
                      <td className="px-4 py-3 whitespace-nowrap text-white">{formatPayPeriod(u.pay_period)}</td>
                      <td className="px-4 py-3 whitespace-nowrap text-app-muted">{fmt(u.created_at)}</td>
                      <td className="px-4 py-3 tabular-nums text-white">{u.total_rows.toLocaleString("en-NG")}</td>
                      <td className="px-4 py-3">
                        <UploadStatusBadge value={u.status} />
                        {isRetrying(u) && (
                          <span className="mt-1 block text-xs text-amber-300">Retrying (attempt {u.attempts})</span>
                        )}
                        {u.status === "failed" && (
                          <span className="mt-1 block text-xs text-app-danger">{u.error || "Analysis failed."}</span>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap text-app-muted">{duration(u.created_at, u.completed_at) || "—"}</td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {u.status === "completed" ? (
                          <span className="flex gap-3">
                            <Link href={`/results/${id}`} aria-label={`Results for ${u.filename}`} className="text-app-accent hover:underline">
                              Results
                            </Link>
                            <Link href={`/cases/${id}`} aria-label={`Cases for ${u.filename}`} className="text-app-accent hover:underline">
                              Cases
                            </Link>
                            <Link href={`/network/${id}`} aria-label={`Network for ${u.filename}`} className="text-app-accent hover:underline">
                              Network
                            </Link>
                          </span>
                        ) : (
                          <span className="text-app-muted">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {pages > 1 && (
            <nav aria-label="Pagination" className="flex items-center justify-between text-sm text-app-muted">
              <p>
                Page {page} of {pages}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  aria-label="Previous page"
                  className="rounded-lg border border-app-border px-3 py-1.5 text-white disabled:opacity-40"
                  disabled={page <= 1}
                  onClick={() => go(page - 1)}
                >
                  Previous
                </button>
                <button
                  type="button"
                  aria-label="Next page"
                  className="rounded-lg border border-app-border px-3 py-1.5 text-white disabled:opacity-40"
                  disabled={page >= pages}
                  onClick={() => go(page + 1)}
                >
                  Next
                </button>
              </div>
            </nav>
          )}
        </>
      )}
    </div>
  );
}
