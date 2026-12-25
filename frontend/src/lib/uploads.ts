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

/** "Nov 2026" for a `YYYY-MM-01` pay period (DEC-026); the raw value if it is not one. Timezone-proof. */
export function formatPayPeriod(value: string): string {
  const m = /^(\d{4})-(\d{2})-01$/.exec(value);
  const month = m ? Number(m[2]) : 0;
  if (!m || month < 1 || month > 12) return value;
  return new Date(Date.UTC(Number(m[1]), month - 1, 1)).toLocaleString("en-NG", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

// --- Upload form (PRO-36, FR-001, FR-002, DEC-026) ------------------------------------------

/**
 * Mirrors the backend's default MAX_UPLOAD_MB so oversized files fail before sending.
 * The server's limit is the authority: a deployment with a different limit still answers 413.
 */
export const MAX_UPLOAD_MB = 10;

/** Columns the parser accepts, in template order. One of bank_name or bank_code is required. */
export const TEMPLATE_COLUMNS = [
  "employee_ref",
  "name",
  "department",
  "salary",
  "bank_account",
  "bank_name",
  "bank_code",
  "biometric_id",
  "attendance_rate",
  "employment_date",
] as const;

export const REQUIRED_COLUMNS = ["employee_ref", "name", "department", "salary", "bank_account"] as const;

/** Header-only template: no data rows, so it can never carry personal data. */
export function templateHref(): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(`${TEMPLATE_COLUMNS.join(",")}\n`)}`;
}

/** `<input type="month">` gives `YYYY-MM`; the API wants the first day, `YYYY-MM-01`. Null if invalid. */
export function toPayPeriod(month: string): string | null {
  const m = /^(\d{4})-(\d{2})$/.exec(month);
  if (!m) return null;
  const mm = Number(m[2]);
  return mm >= 1 && mm <= 12 ? `${m[1]}-${m[2]}-01` : null;
}

/** A reason the file cannot be sent, or null. Checks only what the browser can know cheaply. */
export function fileProblem(file: Pick<File, "name" | "size">, maxMb = MAX_UPLOAD_MB): string | null {
  if (!/\.csv$/i.test(file.name)) return "Choose a .csv file. Export spreadsheets as CSV (comma-separated) first.";
  if (file.size === 0) return "The file is empty.";
  if (file.size > maxMb * 1024 * 1024) return `The file is larger than ${maxMb} MB.`;
  return null;
}

/**
 * The problem text without the "Row 12, salary: " prefix the backend adds, since the table
 * already shows row and column. Falls back to the issue type.
 */
export function problemText(issue: { row?: number | null; column?: string | null; message?: string; msg?: string; type?: string }): string {
  const text = issue.message || issue.msg || issue.type || "Problem";
  const where = [issue.row ? `Row ${issue.row}` : "", issue.column ?? ""].filter(Boolean).join(", ");
  const stripped = where && text.startsWith(`${where}: `) ? text.slice(where.length + 2) : text;
  return stripped.charAt(0).toUpperCase() + stripped.slice(1);
}
