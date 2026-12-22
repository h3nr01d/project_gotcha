"use client";

import { use } from "react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingState } from "@/components/data/states";
import { DepartmentChart } from "@/components/results/department-chart";
import { PayeeExport } from "@/components/results/payee-export";
import { RuleChart } from "@/components/results/rule-chart";
import { SummaryCards } from "@/components/results/summary-cards";
import { ApiError, api } from "@/lib/api";
import { departmentChartData, ruleChartData, ruleInfoList } from "@/lib/results";
import { useApi } from "@/lib/use-api";

export function ResultsView({ params }: { params: Promise<{ uploadId: string }> }) {
  const { uploadId } = use(params);
  const { data, error, loading, reload } = useApi(`analysis:${uploadId}`, () => api.getAnalysis(uploadId));
  const casesHref = `/cases/${encodeURIComponent(uploadId)}`;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Results</h1>
          {data && (
            <p className="text-sm text-app-muted">
              {data.as_of && <>Measured as of {data.as_of}. </>}
              {data.processed_at && <>Analysed {new Date(data.processed_at).toLocaleString("en-NG")} </>}
              in {data.analysis_duration_seconds.toFixed(1)}s
            </p>
          )}
        </div>
        <nav aria-label="Cases shortcuts" className="flex gap-2">
          <Link href={`${casesHref}?classification=HIGH_RISK`} className="rounded-lg border border-app-border px-3 py-1.5 text-sm text-white hover:bg-white/5">
            High-risk cases
          </Link>
          <Link
            href={`/network/${encodeURIComponent(uploadId)}`}
            className="rounded-lg border border-app-border px-3 py-1.5 text-sm text-white hover:bg-white/5"
          >
            Network
          </Link>
          <Link href={casesHref} className="rounded-lg bg-app-accent px-3 py-1.5 text-sm font-medium text-black hover:bg-app-accent/90">
            All cases
          </Link>
        </nav>
      </header>

      {loading && <LoadingState label="Loading results…" />}
      {error instanceof ApiError && error.status === 409 ? (
        <EmptyState title="Analysis is not finished yet">Check the upload status on the Uploads page, then come back.</EmptyState>
      ) : (
        error !== undefined && <ErrorState error={error} onRetry={reload} notFound="This upload does not exist, or you cannot see it." />
      )}

      {data && (
        <>
          <SummaryCards summary={data} />
          {data.rules_skipped.length > 0 && (
            <p role="note" className="rounded-lg border border-app-border bg-white/[0.03] px-3 py-2 text-sm text-app-muted">
              Not checked, because the file has no column for them: {ruleInfoList(data.rules_skipped)}.
            </p>
          )}
          {data.total_employees === 0 ? (
            <EmptyState title="This upload has no employee rows." />
          ) : (
            <div className="grid gap-4 xl:grid-cols-2">
              {ruleChartData(data).length > 0 ? (
                <RuleChart data={ruleChartData(data)} />
              ) : (
                <EmptyState title="No rule fired on this upload." />
              )}
              <DepartmentChart data={departmentChartData(data)} />
            </div>
          )}
          {data.total_employees > 0 && <PayeeExport uploadId={uploadId} />}
        </>
      )}
    </div>
  );
}
