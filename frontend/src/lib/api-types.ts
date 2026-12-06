/**
 * Response shapes from docs/api_contract.md (PRO-31, draft in PR #13). Keep in step with it.
 * Account numbers arrive masked (`******1234`, NFR-003); the UI must never unmask them.
 */

export type UploadStatus = "queued" | "processing" | "completed" | "failed";
export type Classification = "VERIFIED" | "REVIEW_REQUIRED" | "HIGH_RISK";
export type ReviewStatus = "OPEN" | "CONFIRMED_GHOST" | "CLEARED" | "ESCALATED";
export type Severity = "HIGH" | "MEDIUM" | "LOW";
/** Kept for compatibility only: label fraud types by `rule`, never by `type` (detection_rules.md §3). */
export type FlagType = "ATTENDANCE" | "BIOMETRIC" | "SALARY" | "NETWORK";

export interface Upload {
  id: string;
  filename: string;
  total_rows: number;
  status: UploadStatus;
  error: string | null;
  attempts: number;
  created_at: string;
  completed_at: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface MinistryBreakdown {
  ministry: string;
  total_employees: number;
  flagged_count: number;
}

export interface AnalysisSummary {
  upload_id: string;
  total_employees: number;
  flagged_count: number;
  estimated_loss: number;
  classification_counts: Record<Classification, number>;
  /** Count per stable rule code, e.g. `{ "SHARED_ACCOUNT": 14 }`. */
  fraud_breakdown: Record<string, number>;
  ministry_breakdown: MinistryBreakdown[];
  analysis_duration_seconds: number;
  processed_at: string;
}

export interface RedFlag {
  rule: string;
  rule_id: string;
  type: FlagType;
  severity: Severity;
  description: string;
  evidence: string;
}

export interface Employee {
  id: string;
  upload_id: string;
  row_number: number;
  employee_ref: string;
  name: string;
  ministry: string;
  salary: number;
  bank_account: string;
  bank_name: string;
  bank_code: string;
  biometric_id: string | null;
  attendance_rate: number | null;
  employment_date: string | null;
  fraud_score: number;
  classification: Classification;
  red_flags: RedFlag[];
  rules: string[];
  review_status: ReviewStatus;
  review_note: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export interface Bank {
  code: string;
  name: string;
}

export interface EmployeeFilters {
  classification?: Classification;
  rule?: string;
  review_status?: ReviewStatus;
  limit?: number;
  offset?: number;
  sort_by?: "row_number" | "fraud_score";
  sort_order?: "asc" | "desc";
}

export interface PageParams {
  limit?: number;
  offset?: number;
}

/** Field-level problem in a validation error. Never contains the submitted value. */
export interface FieldError {
  loc?: (string | number)[];
  row?: number;
  column?: string;
  msg?: string;
  message?: string;
  type?: string;
}
