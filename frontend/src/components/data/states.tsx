import { AlertTriangle, Inbox } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, errorMessage } from "@/lib/api";

export function LoadingState({ label = "Loading…", rows = 4 }: { label?: string; rows?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-10 w-full bg-white/5" />
      ))}
    </div>
  );
}

/** Backend errors with their reference id; a retry button when retrying can help. */
export function ErrorState({
  error,
  onRetry,
  notFound = "Not found.",
}: {
  error: unknown;
  onRetry?: () => void;
  notFound?: string;
}) {
  const status = error instanceof ApiError ? error.status : 0;
  const message = status === 404 ? notFound : errorMessage(error);
  const canRetry = onRetry && status !== 403 && status !== 404;
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl border border-app-danger/30 bg-app-danger/5 p-4">
      <AlertTriangle className="mt-0.5 size-5 shrink-0 text-app-danger" aria-hidden />
      <div className="space-y-2">
        <p className="text-sm text-white">{message}</p>
        {canRetry && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            Try again
          </Button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-app-border p-10 text-center">
      <Inbox className="size-6 text-app-muted" aria-hidden />
      <p className="text-sm font-medium text-white">{title}</p>
      {children && <div className="text-sm text-app-muted">{children}</div>}
    </div>
  );
}
