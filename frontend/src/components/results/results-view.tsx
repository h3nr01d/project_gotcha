"use client";

import { use } from "react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingState } from "@/components/data/states";
import { DepartmentChart } from "@/components/results/department-chart";
import { PayeeExport } from "@/components/results/payee-export";
import { RuleChart } from "@/components/results/rule-chart";
import { SummaryCards } from "@/components/results/summary-cards";
import { Button } from "@/components/ui/button";
import { UploadHeader } from "@/components/uploads/upload-header";
import { ApiError, api } from "@/lib/api";
import { departmentChartData, ruleChartData, ruleInfoList } from "@/lib/results";
import { formatDate, formatWhen } from "@/lib/review";
import { useApi } from "@/lib/use-api";

export function ResultsView({ params }: { params: Promise<{ uploadId: string }> }) {
  const { uploadId } = use(params);
  const { data, error, loading, reload } = useApi(`analysis:${uploadId}`, () => api.getAnalysis(uploadId));
  const highRisk = data?.classification_counts.HIGH_RISK ?? 0;
  const casesHref = `/cases/${encodeURIComponent(uploadId)}`;

  return (
    <div className="space-y-6">
      <UploadHeader
        uploadId={uploadId}
        current="results"
        description={
          data && (
            <>
              {data.as_of && <>Measured to {formatDate(data.as_of)}. </>}
              {data.processed_at && <>Analysed {formatWhen(data.processed_at)}.</>}
            </>
          )
        }
        actions={
          highRisk > 0 && (
            <Button asChild>
              <Link href={`${casesHref}?classification=HIGH_RISK`}>Review high-risk cases</Link>
            </Button>
          )
        }
      />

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
