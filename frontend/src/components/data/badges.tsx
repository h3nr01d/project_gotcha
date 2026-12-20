import type { Classification, ReviewStatus, Severity } from "@/lib/api-types";
import { CLASSIFICATIONS, REVIEW_STATUSES, SEVERITIES } from "@/lib/fraud";
import { cn } from "@/lib/utils";

const base = "inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset";

export function ClassificationBadge({ value }: { value: Classification | null }) {
  if (value === null) return <span className={cn(base, "bg-white/5 text-app-muted ring-white/15")}>Not scored</span>;
  const c = CLASSIFICATIONS[value];
  return <span className={cn(base, c.className)}>{c.label}</span>;
}

export function ReviewBadge({ value }: { value: ReviewStatus }) {
  return <span className={cn(base, "bg-white/5 text-white ring-white/15")}>{REVIEW_STATUSES[value]}</span>;
}

const SEVERITY_CLASS: Record<Severity, string> = {
  HIGH: "bg-app-danger/10 text-app-danger ring-app-danger/30",
  MEDIUM: "bg-amber-400/10 text-amber-300 ring-amber-300/30",
  LOW: "bg-white/5 text-app-muted ring-white/15",
};

export function SeverityBadge({ value }: { value: Severity }) {
  return <span className={cn(base, SEVERITY_CLASS[value] ?? SEVERITY_CLASS.LOW)}>{SEVERITIES[value] ?? value}</span>;
}
