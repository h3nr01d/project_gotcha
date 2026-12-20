"use client";

import { use, useId } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { ClassificationBadge, ReviewBadge } from "@/components/data/badges";
import { EmptyState, ErrorState, LoadingState } from "@/components/data/states";
import { PayeeExportButton } from "@/components/results/payee-export";
import { DEFAULT_EMPLOYEE_PAGE, api } from "@/lib/api";
import { CLASSIFICATIONS, REVIEW_STATUSES, displayAccount, formatNaira, ruleInfo } from "@/lib/fraud";
import { type CasesQuery, casesQueryString, pageCount, parseCasesQuery, toEmployeeFilters } from "@/lib/results";
import { useApi } from "@/lib/use-api";

const selectClass =
  "h-9 rounded-lg border border-app-border bg-app-bg px-2 text-sm text-white focus-visible:outline-2 focus-visible:outline-app-accent";

export function CasesView({ params }: { params: Promise<{ uploadId: string }> }) {
  const { uploadId } = use(params);
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams();
  const query = parseCasesQuery(new URLSearchParams(search.toString()));
  const qs = casesQueryString(query);
  const ids = useId();

  const list = useApi(`employees:${uploadId}${qs}`, () => api.listEmployees(uploadId, toEmployeeFilters(query)));
  const summary = useApi(`analysis:${uploadId}`, () => api.getAnalysis(uploadId));
  const ruleCodes = Object.keys(summary.data?.fraud_breakdown ?? {}).sort((a, b) => ruleInfo(a).id.localeCompare(ruleInfo(b).id));

  const update = (patch: Partial<CasesQuery>) => {
    const next = { ...query, page: 1, ...patch };
    router.replace(`${pathname}${casesQueryString(next)}`, { scroll: false });
  };

  const pages = list.data ? pageCount(list.data.total) : 1;
  const firstRow = list.data && list.data.total > 0 ? (query.page - 1) * DEFAULT_EMPLOYEE_PAGE + 1 : 0;
  const lastRow = list.data ? firstRow + list.data.items.length - (list.data.items.length ? 1 : 0) : 0;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-white">Cases</h1>
        <div className="flex items-center gap-4">
          <Link href={`/results/${encodeURIComponent(uploadId)}`} className="text-sm text-app-accent hover:underline">
            Back to results
          </Link>
          <PayeeExportButton
            uploadId={uploadId}
            filters={{ classification: query.classification, rule: query.rule, review_status: query.review_status }}
          />
        </div>
      </header>

      <form role="search" aria-label="Filter cases" className="flex flex-wrap items-end gap-3" onSubmit={(e) => e.preventDefault()}>
        <label className="space-y-1 text-xs text-app-muted" htmlFor={`${ids}-class`}>
          <span className="block">Classification</span>
          <select
            id={`${ids}-class`}
            className={selectClass}
            value={query.classification ?? ""}
            onChange={(e) => update({ classification: (e.target.value || undefined) as CasesQuery["classification"] })}
          >
            <option value="">All</option>
            {Object.entries(CLASSIFICATIONS).map(([v, c]) => (
              <option key={v} value={v}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-xs text-app-muted" htmlFor={`${ids}-rule`}>
          <span className="block">Rule</span>
          <select id={`${ids}-rule`} className={selectClass} value={query.rule ?? ""} onChange={(e) => update({ rule: e.target.value || undefined })}>
            <option value="">All rules</option>
            {[...new Set([...ruleCodes, ...(query.rule ? [query.rule] : [])])].map((code) => (
              <option key={code} value={code}>
                {ruleInfo(code).id} {ruleInfo(code).label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-xs text-app-muted" htmlFor={`${ids}-review`}>
          <span className="block">Review</span>
          <select
            id={`${ids}-review`}
            className={selectClass}
            value={query.review_status ?? ""}
            onChange={(e) => update({ review_status: (e.target.value || undefined) as CasesQuery["review_status"] })}
          >
            <option value="">Any status</option>
            {Object.entries(REVIEW_STATUSES).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-xs text-app-muted" htmlFor={`${ids}-sort`}>
          <span className="block">Sort</span>
          <select
            id={`${ids}-sort`}
            className={selectClass}
            value={`${query.sort}:${query.order}`}
            onChange={(e) => {
              const [sort, order] = e.target.value.split(":") as [CasesQuery["sort"], CasesQuery["order"]];
              update({ sort, order });
            }}
          >
            <option value="fraud_score:desc">Highest score first</option>
            <option value="fraud_score:asc">Lowest score first</option>
            <option value="row_number:asc">File order</option>
          </select>
        </label>
      </form>

      {list.loading && <LoadingState label="Loading cases…" rows={6} />}
      {list.error !== undefined && <ErrorState error={list.error} onRetry={list.reload} notFound="This upload does not exist, or you cannot see it." />}

      {list.data && list.data.items.length === 0 && <EmptyState title="No cases match these filters." />}

      {list.data && list.data.items.length > 0 && (
        <>
          <div className="overflow-x-auto rounded-xl border border-app-border">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">
                Cases {firstRow} to {lastRow} of {list.data.total}
              </caption>
              <thead className="bg-white/[0.03] text-xs uppercase tracking-wide text-app-muted">
                <tr>
                  {["Row", "Employee", "Department", "Salary", "Account", "Score", "Classification", "Rules", "Review"].map((h) => (
                    <th key={h} scope="col" className="px-4 py-3 font-medium whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-app-border">
                {list.data.items.map((e) => (
                  <tr key={e.id} className="hover:bg-white/[0.02]">
                    <td className="px-4 py-3 tabular-nums text-app-muted">{e.row_number}</td>
                    <th scope="row" className="px-4 py-3 font-medium">
                      <Link href={`/case/${encodeURIComponent(e.id)}`} className="text-app-accent hover:underline">
                        {e.employee_ref}
                      </Link>
                      <span className="block text-xs font-normal text-app-muted">{e.name}</span>
                    </th>
                    <td className="px-4 py-3 text-white">{e.department}</td>
                    <td className="px-4 py-3 tabular-nums text-white">{formatNaira(e.salary)}</td>
                    <td className="px-4 py-3 font-mono text-xs text-white">{displayAccount(e.bank_account)}</td>
                    <td className="px-4 py-3 tabular-nums text-white">{e.fraud_score === null ? "—" : Math.round(e.fraud_score)}</td>
                    <td className="px-4 py-3">
                      <ClassificationBadge value={e.classification} />
                    </td>
                    <td className="px-4 py-3 text-xs text-app-muted">{e.rules.map((r) => ruleInfo(r).id).join(", ") || "—"}</td>
                    <td className="px-4 py-3">
                      <ReviewBadge value={e.review_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <nav aria-label="Pagination" className="flex items-center justify-between text-sm text-app-muted">
            <p aria-live="polite">
              {firstRow}–{lastRow} of {list.data.total.toLocaleString("en-NG")} · page {query.page} of {pages}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                className="rounded-lg border border-app-border px-3 py-1.5 text-white disabled:opacity-40"
                aria-label="Previous page"
                disabled={query.page <= 1}
                onClick={() => update({ page: query.page - 1 })}
              >
                Previous
              </button>
              <button
                type="button"
                className="rounded-lg border border-app-border px-3 py-1.5 text-white disabled:opacity-40"
                aria-label="Next page"
                disabled={query.page >= pages}
                onClick={() => update({ page: query.page + 1 })}
              >
                Next
              </button>
            </div>
          </nav>
        </>
      )}
    </div>
  );
}
