import type { Upload } from "@/lib/api-types";
import { DEFAULT_UPLOAD_PAGE } from "@/lib/api";

/** How often the list refreshes while any upload is still queued or analysing. */
export const POLL_MS = 5000;

export function isActive(u: Pick<Upload, "status">): boolean {
  return u.status === "queued" || u.status === "processing";
}

/** A job that is running again after an earlier attempt stopped (lease expiry, FR-005). */
export function isRetrying(u: Pick<Upload, "status" | "attempts">): boolean {
  return isActive(u) && u.attempts > 1;
}

export function parsePage(raw: string | null): number {
  const n = Number.parseInt(raw ?? "1", 10);
  return Number.isFinite(n) && n > 0 ? n : 1;
}

export function uploadsOffset(page: number, pageSize = DEFAULT_UPLOAD_PAGE): number {
  return (page - 1) * pageSize;
}

/** "2 min" / "1 h 5 min" between two ISO times; empty when unknown. */
export function duration(startIso: string, endIso: string | null): string {
  if (!endIso) return "";
  const secs = Math.max(0, Math.round((Date.parse(endIso) - Date.parse(startIso)) / 1000));
  if (!Number.isFinite(secs)) return "";
  if (secs < 60) return `${secs} s`;
  const mins = Math.round(secs / 60);
  return mins < 60 ? `${mins} min` : `${Math.floor(mins / 60)} h ${mins % 60} min`;
}
