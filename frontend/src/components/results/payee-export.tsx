"use client";

import { useRef, useState } from "react";
import { Download } from "lucide-react";

import { ErrorState } from "@/components/data/states";
import { api, errorMessage } from "@/lib/api";
import type { PayeeFilters } from "@/lib/api-types";
import { saveBlob } from "@/lib/download";
import { useApi } from "@/lib/use-api";

const n = (v: number) => v.toLocaleString("en-NG");
const UNREVIEWED = /not yet reviewed/i;

/** Download the payee-list CSV once per click; the button locks while it runs (each download is audited). */
function useDownload(uploadId: string, filters: PayeeFilters) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const running = useRef(false);

  async function download() {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      const { blob, filename } = await api.downloadPayeeList(uploadId, filters);
      saveBlob(blob, filename);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }
  return { busy, error, download };
}

function DownloadButton({ busy, onClick, label }: { busy: boolean; onClick: () => void; label: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className="inline-flex items-center gap-2 rounded-lg bg-app-accent px-3 py-1.5 text-sm font-medium text-black hover:bg-app-accent/90 disabled:opacity-50"
    >
      <Download className="size-4" aria-hidden />
      {busy ? "Preparing…" : label}
    </button>
  );
}

/**
 * The approved/blocked payee list (FR-026, DEC-029): what the client's payroll system pays from.
 * APPROVED = verified or cleared by a reviewer; everything else is blocked. Accounts in the
 * file are masked (DEC-030), so rows are matched on employee ref.
 */
export function PayeeExport({ uploadId }: { uploadId: string }) {
  const summary = useApi(`payee:${uploadId}`, () => api.getPayeeSummary(uploadId));
  const { busy, error, download } = useDownload(uploadId, {});
  const s = summary.data;
  const unreviewed = s?.reasons.filter((r) => UNREVIEWED.test(r.reason)).reduce((sum, r) => sum + r.count, 0) ?? 0;

  return (
    <section aria-labelledby="payee-title" className="space-y-4 rounded-xl border border-app-border bg-white/[0.02] p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="payee-title" className="text-sm font-medium text-white">
            Payee list
          </h2>
          <p className="text-xs text-app-muted">
            Pay only approved records. Account numbers in the file are masked; match rows to your payroll by employee ref.
          </p>
        </div>
        <DownloadButton busy={busy} onClick={download} label="Download payee list (CSV)" />
      </header>

      {summary.loading && <p className="text-sm text-app-muted">Counting approved and blocked records…</p>}
      {summary.error !== undefined && <ErrorState error={summary.error} onRetry={summary.reload} />}

      {s && (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:max-w-md">
            <div className="rounded-lg bg-white/[0.03] p-3">
              <dt className="text-xs font-medium uppercase tracking-wide text-app-muted">Approved</dt>
              <dd className="mt-1 text-xl font-semibold text-white tabular-nums">{n(s.approved)}</dd>
            </div>
            <div className="rounded-lg bg-white/[0.03] p-3">
              <dt className="text-xs font-medium uppercase tracking-wide text-app-muted">Blocked</dt>
              <dd className="mt-1 text-xl font-semibold text-white tabular-nums">{n(s.blocked)}</dd>
            </div>
          </dl>

          {s.reasons.length > 0 && (
            <table className="w-full max-w-2xl text-left text-sm">
              <caption className="sr-only">Payee list by reason</caption>
              <thead className="text-xs uppercase tracking-wide text-app-muted">
                <tr>
                  <th scope="col" className="py-1 pr-3 font-medium">Status</th>
                  <th scope="col" className="py-1 pr-3 font-medium">Reason</th>
                  <th scope="col" className="py-1 text-right font-medium">Records</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-app-border">
                {s.reasons.map((r) => (
                  <tr key={`${r.payee_status}:${r.reason}`}>
                    <td className="py-1.5 pr-3 text-white">{r.payee_status === "APPROVED" ? "Approved" : "Blocked"}</td>
                    <td className="py-1.5 pr-3 text-app-muted">{r.reason}</td>
                    <td className="py-1.5 text-right tabular-nums text-white">{n(r.count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {unreviewed > 0 && (
            <p role="note" className="rounded-lg border border-amber-300/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-200">
              {n(unreviewed)} flagged record{unreviewed === 1 ? " is" : "s are"} not yet reviewed and blocked. A reviewer can
              clear them in Cases to move them to approved.
            </p>
          )}
        </>
      )}

      {error && (
        <p role="alert" className="text-sm text-app-danger">
          {error}
        </p>
      )}
    </section>
  );
}

/** "Export these cases": the payee list with the cases page's current filters (FR-026). */
export function PayeeExportButton({ uploadId, filters }: { uploadId: string; filters: PayeeFilters }) {
  const { busy, error, download } = useDownload(uploadId, filters);
  return (
    <div className="flex flex-col items-end gap-1">
      <DownloadButton busy={busy} onClick={download} label="Export these cases" />
      {error && (
        <p role="alert" className="text-xs text-app-danger">
          {error}
        </p>
      )}
    </div>
  );
}
