import type { Classification, ReviewStatus, Severity, UploadStatus } from "@/lib/api-types";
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

const UPLOAD_STATUS: Record<UploadStatus, { label: string; className: string }> = {
  queued: { label: "Queued", className: "bg-white/5 text-white ring-white/15" },
  processing: { label: "Analysing", className: "bg-app-accent/10 text-app-accent ring-app-accent/30" },
  completed: { label: "Completed", className: "bg-app-success/10 text-app-success ring-app-success/30" },
  failed: { label: "Failed", className: "bg-app-danger/10 text-app-danger ring-app-danger/30" },
};

export function UploadStatusBadge({ value }: { value: UploadStatus }) {
  const s = UPLOAD_STATUS[value] ?? { label: value, className: UPLOAD_STATUS.queued.className };
  return <span className={cn(base, s.className)}>{s.label}</span>;
}
