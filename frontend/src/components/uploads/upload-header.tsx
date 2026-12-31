"use client";

import Link from "next/link";

import { api } from "@/lib/api";
import { formatPayPeriod } from "@/lib/uploads";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const TABS = [
  { key: "results", label: "Results" },
  { key: "cases", label: "Cases" },
  { key: "network", label: "Network" },
] as const;

type Props = {
  uploadId: string;
  current: (typeof TABS)[number]["key"];
  description?: React.ReactNode;
  actions?: React.ReactNode;
};

/** Title, file name and tabs shared by the three pages about one upload. */
export function UploadHeader({ uploadId, current, description, actions }: Props) {
  // Only labels the page: if it fails, the page's own request reports the problem.
  const { data: upload } = useApi(`upload:${uploadId}`, () => api.getUpload(uploadId));
  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <p className="min-h-5 text-sm break-words text-app-muted">
            {upload && `${upload.filename} · ${formatPayPeriod(upload.pay_period)}`}
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-white">{TABS.find((t) => t.key === current)?.label}</h1>
          {description && <p className="text-sm text-app-muted">{description}</p>}
        </div>
        {actions}
      </header>
      <nav aria-label="This upload" className="flex gap-1 border-b border-app-border">
        {TABS.map(({ key, label }) => (
          <Link
            key={key}
            href={`/${key}/${encodeURIComponent(uploadId)}`}
            aria-current={key === current ? "page" : undefined}
            className={cn(
              "-mb-px inline-flex items-center border-b-2 px-3 py-2 text-sm font-medium pointer-coarse:min-h-11",
              key === current ? "border-app-accent text-white" : "border-transparent text-app-muted hover:text-white",
            )}
          >
            {label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
