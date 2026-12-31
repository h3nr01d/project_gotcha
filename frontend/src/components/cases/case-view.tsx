"use client";

import { use, useState } from "react";
import Link from "next/link";

import { ReviewPanel } from "@/components/cases/review-panel";
import { ClassificationBadge, ReviewBadge, SeverityBadge } from "@/components/data/badges";
import { ErrorState, LoadingState } from "@/components/data/states";
import type { Employee } from "@/lib/api-types";
import { api } from "@/lib/api";
import { displayAccount, formatNaira, maskAccountsInText, ruleInfo } from "@/lib/fraud";
import { formatDate } from "@/lib/review";
import { useApi } from "@/lib/use-api";

export function CaseView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error, loading, reload } = useApi(`employee:${id}`, () => api.getEmployee(id));
  // The record returned by a review, shown until the case is fetched again.
  const [saved, setSaved] = useState<Employee | null>(null);

  if (loading) return <LoadingState label="Loading case…" />;
  if (error) return <ErrorState error={error} onRetry={reload} notFound="This case does not exist, or you cannot see it." />;
  const e = saved?.id === id ? saved : data;
  if (!e) return null;
  return (
    <div className="space-y-6">
      <CaseDetail employee={e} />
      <ReviewPanel
        employee={e}
        onSaved={setSaved}
        onReload={() => {
          setSaved(null);
          reload();
        }}
      />
    </div>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-app-muted">{label}</dt>
      <dd className="mt-0.5 text-sm text-white">{children}</dd>
    </div>
  );
}

/** The case record and why it was flagged; ReviewPanel holds the decision. Accounts are always masked (NFR-003). */
export function CaseDetail({ employee: e }: { employee: Employee }) {
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm text-app-muted">
            <Link href={`/cases/${encodeURIComponent(e.upload_id)}`} className="text-app-accent hover:underline pointer-coarse:py-3">
              Cases
            </Link>{" "}
            <span aria-hidden>/</span> Row {e.row_number}
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-white">{e.employee_ref}</h1>
          <p className="text-sm text-app-muted">
            {e.name} · {e.department}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <ClassificationBadge value={e.classification} />
          <ReviewBadge value={e.review_status} />
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-3">
        <section aria-labelledby="score-title" className="rounded-xl border border-app-border bg-white/[0.02] p-4 lg:col-span-1">
          <h2 id="score-title" className="text-sm font-medium text-white">
            Fraud score
          </h2>
          <p className="mt-2 text-4xl font-semibold text-white tabular-nums">
            {e.fraud_score === null ? "—" : Math.round(e.fraud_score)}
            <span className="text-base font-normal text-app-muted"> / 100</span>
          </p>
          <p className="mt-1 text-xs text-app-muted">
            {e.red_flags.length} rule{e.red_flags.length === 1 ? "" : "s"} fired
          </p>
        </section>

        <section aria-labelledby="facts-title" className="rounded-xl border border-app-border bg-white/[0.02] p-4 lg:col-span-2">
          <h2 id="facts-title" className="sr-only">
            Payroll record
          </h2>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Fact label="Salary">{formatNaira(e.salary)}</Fact>
            <Fact label="Account">
              <span className="font-mono">{displayAccount(e.bank_account)}</span>
            </Fact>
            <Fact label="Bank">{e.bank_name || "—"}</Fact>
            <Fact label="Biometric ID">{e.biometric_id ? "Recorded" : "Missing"}</Fact>
            <Fact label="Attendance">{e.attendance_rate === null ? "Unknown" : `${e.attendance_rate}%`}</Fact>
            <Fact label="Employed since">{e.employment_date ? formatDate(e.employment_date) : "Unknown"}</Fact>
          </dl>
        </section>
      </div>

      <section aria-labelledby="flags-title" className="space-y-3">
        <h2 id="flags-title" className="text-lg font-semibold text-white">
          Why it was flagged
        </h2>
        {e.red_flags.length === 0 ? (
          <p className="text-sm text-app-muted">No rule fired for this record.</p>
        ) : (
          <ul className="space-y-3">
            {e.red_flags.map((f, i) => (
              <li key={`${f.rule_id}-${i}`} className="rounded-xl border border-app-border bg-white/[0.02] p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-app-muted">{f.rule_id}</span>
                  <span className="text-sm font-medium text-white">{ruleInfo(f.rule || f.rule_id).label}</span>
                  <SeverityBadge value={f.severity} />
                </div>
                <p className="mt-2 text-sm text-white">{maskAccountsInText(f.description)}</p>
                <p className="mt-1 text-sm text-app-muted">
                  <span className="sr-only">Evidence: </span>
                  {maskAccountsInText(f.evidence)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
