import type { Classification, ReviewStatus, Severity } from "@/lib/api-types";

/** Flagged means "not VERIFIED", everywhere (FR-021, QA-005). */
export function isFlagged(classification: Classification): boolean {
  return classification !== "VERIFIED";
}

/** Sum of flagged classes, for checking a summary's `flagged_count`. */
export function flaggedTotal(counts: Partial<Record<Classification, number>>): number {
  return (counts.REVIEW_REQUIRED ?? 0) + (counts.HIGH_RISK ?? 0);
}

type Tone = "danger" | "warning" | "success" | "muted";

export const CLASSIFICATIONS: Record<Classification, { label: string; tone: Tone; className: string }> = {
  HIGH_RISK: { label: "High risk", tone: "danger", className: "bg-app-danger/10 text-app-danger ring-app-danger/30" },
  REVIEW_REQUIRED: {
    label: "Review required",
    tone: "warning",
    className: "bg-amber-400/10 text-amber-300 ring-amber-300/30",
  },
  VERIFIED: { label: "Verified", tone: "success", className: "bg-app-success/10 text-app-success ring-app-success/30" },
};

export const REVIEW_STATUSES: Record<ReviewStatus, string> = {
  OPEN: "Open",
  CONFIRMED_GHOST: "Confirmed ghost",
  CLEARED: "Cleared",
  ESCALATED: "Escalated",
};

export const SEVERITIES: Record<Severity, string> = { HIGH: "High", MEDIUM: "Medium", LOW: "Low" };

export interface RuleInfo {
  id: string;
  code: string;
  label: string;
}

/** Rule names from docs/detection_rules.md §2. Label by `rule`/`rule_id`, never by flag `type`. */
export const RULES: readonly RuleInfo[] = [
  { id: "DR-001", code: "GHOST_WORKER", label: "Missing biometric, near-perfect attendance" },
  { id: "DR-002", code: "DUPLICATE_IDENTITY", label: "Duplicate identity (shared biometric ID)" },
  { id: "DR-003", code: "SALARY_ANOMALY", label: "Salary anomaly" },
  { id: "DR-004", code: "SHARED_ACCOUNT", label: "Shared bank account (5+ salaries)" },
  { id: "DR-005", code: "ATTENDANCE_ANOMALY", label: "Improbable attendance" },
  { id: "DR-006", code: "SHARED_ACCOUNT_SMALL", label: "Shared bank account (2–4 records)" },
  { id: "DR-007", code: "DUPLICATE_NATIONAL_ID", label: "Shared NIN or BVN" },
  { id: "DR-008", code: "DUPLICATE_CONTACT", label: "Shared phone or email" },
  { id: "DR-009", code: "PAID_AFTER_EXIT", label: "Paid after exit" },
  { id: "DR-010", code: "NOT_IN_HR_MASTER", label: "Not in HR master" },
  { id: "DR-011", code: "NO_ATTENDANCE_RECORD", label: "No attendance record" },
  { id: "DR-012", code: "GRADE_SALARY_MISMATCH", label: "Salary outside grade band" },
  { id: "DR-013", code: "NEAR_DUPLICATE_NAME", label: "Near-duplicate name" },
  { id: "DR-014", code: "SHARED_ADDRESS", label: "Shared address" },
  { id: "DR-015", code: "ABNORMAL_PAY_CHANGE", label: "Abnormal pay change" },
  { id: "DR-016", code: "SERVICE_LIMIT_EXCEEDED", label: "Past retirement or service limit" },
  { id: "DR-017", code: "ACCOUNT_NAME_MISMATCH", label: "Account name mismatch" },
  { id: "DR-018", code: "DATA_INTEGRITY", label: "Data integrity problem" },
];

const BY_KEY = new Map<string, RuleInfo>(RULES.flatMap((r) => [[r.id, r], [r.code, r]] as [string, RuleInfo][]));

/** Rule info by code (`SHARED_ACCOUNT`) or id (`DR-004`); unknown rules still render by their raw key. */
export function ruleInfo(key: string): RuleInfo {
  return BY_KEY.get(key) ?? { id: key, code: key, label: key.replaceAll("_", " ").toLowerCase() };
}

const naira = new Intl.NumberFormat("en-NG", { style: "currency", currency: "NGN", maximumFractionDigits: 0 });
const nairaCompact = new Intl.NumberFormat("en-NG", {
  style: "currency",
  currency: "NGN",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** ₦1,250,000 (or ₦1.3M with `compact`). Non-finite input renders as an em dash. */
export function formatNaira(amount: number | null | undefined, { compact = false } = {}): string {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) return "—";
  return (compact ? nairaCompact : naira).format(amount);
}

/**
 * Defence in depth for NFR-003: the backend already masks, but if a value ever arrives
 * unmasked the UI still shows only the last four digits.
 */
export function displayAccount(value: string | null | undefined): string {
  if (!value) return "—";
  if (/^\*{6}\d{4}$/.test(value)) return value;
  const digits = value.replace(/\D/g, "");
  return digits.length >= 4 ? `******${digits.slice(-4)}` : "******";
}

/** Masks any run of 8+ digits in free text (red-flag evidence), keeping the last four. */
export function maskAccountsInText(text: string): string {
  return text.replace(/\d{8,}/g, (digits) => `******${digits.slice(-4)}`);
}
