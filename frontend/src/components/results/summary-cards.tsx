import type { AnalysisSummary } from "@/lib/api-types";
import { formatNaira } from "@/lib/fraud";
import { flaggedMismatch, percent } from "@/lib/results";
import { cn } from "@/lib/utils";

function Stat({ label, value, hint, tone = "text-white" }: { label: string; value: string; hint?: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-app-border bg-white/[0.02] p-4">
      <dt className="text-xs font-medium uppercase tracking-wide text-app-muted">{label}</dt>
      <dd className={cn("mt-1 text-2xl font-semibold tabular-nums", tone)}>{value}</dd>
      {hint && <dd className="mt-0.5 text-xs text-app-muted">{hint}</dd>}
    </div>
  );
}

/**
 * Headline numbers. "Flagged" is REVIEW_REQUIRED + HIGH_RISK, the same everywhere (FR-021).
 * Exposure is the uncapped estimated annual salary of each risk class, never called loss (DEC-024).
 */
export function SummaryCards({ summary }: { summary: AnalysisSummary }) {
  const counts = summary.classification_counts;
  const exposure = summary.estimated_annual_exposure;
  const mismatch = flaggedMismatch(summary);
  const n = (v: number) => v.toLocaleString("en-NG");
  return (
    <section aria-labelledby="summary-title" className="space-y-3">
      <h2 id="summary-title" className="sr-only">
        Summary
      </h2>
      {mismatch && (
        <p role="alert" className="rounded-lg border border-amber-300/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-200">
          The flagged total from the server ({n(mismatch.reported)}) does not match its classification counts (
          {n(mismatch.expected)}). Showing the classification counts; please report this.
        </p>
      )}
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-3 2xl:grid-cols-6">
        <Stat label="Employees" value={n(summary.total_employees)} />
        <Stat
          label="Flagged"
          value={n(mismatch ? mismatch.expected : summary.flagged_count)}
          hint={`${percent(mismatch ? mismatch.expected : summary.flagged_count, summary.total_employees)} of payroll`}
        />
        <Stat label="High risk" value={n(counts.HIGH_RISK ?? 0)} tone={counts.HIGH_RISK ? "text-app-danger" : undefined} />
        <Stat label="Review required" value={n(counts.REVIEW_REQUIRED ?? 0)} tone={counts.REVIEW_REQUIRED ? "text-amber-300" : undefined} />
        <Stat
          label="High-risk exposure"
          value={formatNaira(exposure?.high_risk ?? 0, { compact: true })}
          hint="Estimated per year; not a confirmed loss"
        />
        <Stat
          label="Review exposure"
          value={formatNaira(exposure?.review_required ?? 0, { compact: true })}
          hint="Estimated per year; not a confirmed loss"
        />
      </dl>
    </section>
  );
}
