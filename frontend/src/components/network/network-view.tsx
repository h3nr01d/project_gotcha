"use client";

import { use, useMemo } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { ClassificationBadge } from "@/components/data/badges";
import { EmptyState, ErrorState, LoadingState } from "@/components/data/states";
import { NetworkGraphCanvas } from "@/components/network/network-graph";
import type { NetworkGraph } from "@/lib/api-types";
import { api } from "@/lib/api";
import { componentSummary, layoutGraph, parseIncludeUnflagged } from "@/lib/network";
import { useApi } from "@/lib/use-api";

/** Groups fetched at once; the API caps this at 200. */
export const NETWORK_LIMIT = 50;

/**
 * Records linked by a shared bank account or biometric ID (FR-025, BR-008). One cluster per
 * group; accounts appear masked and biometric values never reach the browser (NFR-003).
 */
export function NetworkView({ params }: { params: Promise<{ uploadId: string }> }) {
  const { uploadId } = use(params);
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams();
  const all = parseIncludeUnflagged(new URLSearchParams(search.toString()));

  const { data, error, loading, reload } = useApi(`network:${uploadId}:${all}`, () =>
    api.getNetwork(uploadId, { include_unflagged: all, limit: NETWORK_LIMIT }),
  );

  const toggle = (next: boolean) => router.replace(next ? `${pathname}?all=1` : pathname, { scroll: false });

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Network</h1>
          <p className="text-sm text-app-muted">Records paid into the same bank account or sharing a biometric ID.</p>
        </div>
        <div className="flex items-center gap-4">
          <Link href={`/results/${encodeURIComponent(uploadId)}`} className="text-sm text-app-accent hover:underline">
            Back to results
          </Link>
        </div>
      </header>

      <label className="flex items-center gap-2 text-sm text-white">
        <input type="checkbox" checked={all} onChange={(e) => toggle(e.target.checked)} className="size-4 accent-app-accent" />
        Include groups with no flagged record
      </label>

      {loading ? (
        <LoadingState label="Loading network…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} notFound="This upload does not exist, or you cannot see it." />
      ) : data ? (
        <NetworkBody graph={data} all={all} />
      ) : null}
    </div>
  );
}

export function NetworkBody({ graph, all }: { graph: NetworkGraph; all: boolean }) {
  const placed = useMemo(() => layoutGraph(graph), [graph]);

  if (graph.components.length === 0) {
    return (
      <EmptyState title={all ? "No shared accounts or biometric IDs" : "No linked flagged records"}>
        {all
          ? "No two records in this upload share a bank account or biometric ID."
          : "No flagged record shares a bank account or biometric ID. Include groups with no flagged record to see the rest."}
      </EmptyState>
    );
  }

  const shown = graph.components.length;
  return (
    <div className="space-y-4">
      <p role="status" className="text-sm text-app-muted">
        {shown === graph.total_components
          ? `${shown} linked group${shown === 1 ? "" : "s"}, largest first.`
          : `Showing the ${shown} largest of ${graph.total_components} linked groups.`}
      </p>
      <Legend />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <NetworkGraphCanvas placed={placed} edges={graph.edges} />
        <GroupList graph={graph} />
      </div>
    </div>
  );
}

function Legend() {
  const item = "flex items-center gap-1.5";
  return (
    <ul aria-label="Legend" className="flex flex-wrap gap-4 text-xs text-app-muted">
      <li className={item}>
        <span className="size-3 rounded border border-app-danger bg-app-danger/20" aria-hidden /> High risk
      </li>
      <li className={item}>
        <span className="size-3 rounded border border-amber-300 bg-amber-400/20" aria-hidden /> Review required
      </li>
      <li className={item}>
        <span className="size-3 rounded border border-app-success bg-app-success/15" aria-hidden /> Verified
      </li>
      <li className={item}>
        <span className="h-0.5 w-5 bg-[#60a5fa]" aria-hidden /> Shared account
      </li>
      <li className={item}>
        <span className="h-0 w-5 border-t-2 border-dashed border-[#f0abfc]" aria-hidden /> Shared biometric ID
      </li>
    </ul>
  );
}

/** The same groups as text: every record links to its case. */
function GroupList({ graph }: { graph: NetworkGraph }) {
  return (
    <ol aria-label="Linked groups" className="max-h-[560px] space-y-3 overflow-y-auto pr-1">
      {graph.components.map((c) => {
        const members = graph.nodes.filter((n) => n.component === c.id);
        const employees = members.filter((n) => n.kind === "employee");
        const links = members.filter((n) => n.kind !== "employee");
        return (
          <li key={c.id} className="rounded-xl border border-app-border bg-white/[0.02] p-3">
            <h2 className="text-sm font-medium text-white">Group {c.id}</h2>
            <p className="text-xs text-app-muted">{componentSummary(c)}</p>
            <ul className="mt-2 space-y-1 text-xs text-app-muted">
              {links.map((l) => (
                <li key={l.id}>
                  {l.kind === "account" ? (
                    <>
                      Account <span className="font-mono text-white">{l.label}</span>
                      {l.bank ? ` at ${l.bank}` : ""}: {l.holders} records
                    </>
                  ) : (
                    <>Shared biometric ID: {l.holders} records</>
                  )}
                </li>
              ))}
            </ul>
            <ul className="mt-2 space-y-1">
              {employees.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-2 text-sm">
                  <Link
                    href={`/case/${encodeURIComponent(e.employee_id ?? "")}`}
                    className="text-app-accent hover:underline"
                  >
                    {e.label}
                  </Link>
                  <span className="flex items-center gap-2">
                    {e.fraud_score !== null && <span className="text-xs text-app-muted tabular-nums">{e.fraud_score}</span>}
                    <ClassificationBadge value={e.classification} />
                  </span>
                </li>
              ))}
            </ul>
          </li>
        );
      })}
    </ol>
  );
}
