/**
 * Response shapes served by the backend (`backend/app/api/schemas.py`, PRO-31) after the
 * PR #16 scope change: departments (DEC-026), annual exposure by risk class (DEC-024) and a
 * required pay period per upload (DEC-026). Keep in step with docs/api_contract.md.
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
  /** First day of the pay month, `YYYY-MM-01` (DEC-026). */
  pay_period: string;
  total_rows: number;
  status: UploadStatus;
  error: string | null;
  attempts: number;
  created_at: string;
  completed_at: string | null;
}

/** Row/column problem the parser accepted or rejected. Never carries the cell value. */
export interface UploadIssue {
  row: number | null;
  column: string | null;
  type: string;
  message: string;
}

/** 202 body of `POST /api/uploads`: the queued upload plus parser warnings (FR-003). */
export interface UploadCreated extends Upload {
  /** First 200 warnings; `quality` has the full counts per issue type. */
  warnings: UploadIssue[];
  quality: Record<string, number>;
  dropped_columns: string[];
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface DepartmentBreakdown {
  department: string;
  total_employees: number;
  flagged_count: number;
}

export interface AnalysisSummary {
  upload_id: string;
  total_employees: number;
  flagged_count: number;
  /** Uncapped estimated annual exposure per risk class, in naira. Not loss (DEC-024). */
  estimated_annual_exposure: { high_risk: number; review_required: number };
  classification_counts: Record<Classification, number>;
  /** Count per stable rule code, e.g. `{ "SHARED_ACCOUNT": 14 }`. */
  fraud_breakdown: Record<string, number>;
  department_breakdown: DepartmentBreakdown[];
  /** Date the rules measured against (last day of the pay month), `YYYY-MM-DD`. */
  as_of: string | null;
  /** Rule codes not run because the file lacked the columns they need. */
  rules_skipped: string[];
  rule_config: Record<string, unknown> | null;
  analysis_duration_seconds: number;
  processed_at: string | null;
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
  department: string;
  salary: number;
  bank_account: string;
  bank_name: string | null;
  bank_code: string | null;
  biometric_id: string | null;
  attendance_rate: number | null;
  employment_date: string | null;
  /** Null until the upload's analysis has run. */
  fraud_score: number | null;
  classification: Classification | null;
  red_flags: RedFlag[];
  rules: string[];
  review_status: ReviewStatus;
  /** Reason code for the current decision (PRO-53); null while OPEN. */
  review_reason: string | null;
  review_note: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export type Role = "auditor" | "approver" | "admin";

/** GET /api/me (PRO-40): who is signed in and which review changes they may make. */
export interface Me {
  id: string;
  roles: Role[];
  /** For each current status, the statuses this user may move a case to. Missing = none. */
  review_actions: Partial<Record<ReviewStatus, ReviewStatus[]>>;
}

/** PATCH /api/employees/{id}/review body (FR-024). */
export interface ReviewInput {
  status: ReviewStatus;
  /** The status the reviewer saw; the backend refuses with 409 if it has changed. */
  expected_status: ReviewStatus;
  /** Required for CLEARED, CONFIRMED_GHOST and ESCALATED; left out for a reopen (PRO-53). */
  reason_code?: string;
  note: string;
}

/** One fixed reason a reviewer can give (PRO-53, DEC-034 Proposed). */
export interface ReasonCode {
  code: string;
  label: string;
}

/** GET /api/review/reason-codes: the codes allowed for each decision. A status not listed takes none. */
export interface ReasonCodes {
  statuses: Partial<Record<ReviewStatus, ReasonCode[]>>;
}

/** One review decision from the audit log, oldest first. */
export interface ReviewEntry {
  from_status: ReviewStatus | null;
  to_status: ReviewStatus | null;
  reason_code: string | null;
  note: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export interface ReviewHistory {
  items: ReviewEntry[];
}

/** GET /api/uploads/{id}/network (FR-025, PRO-39). */
export interface GraphComponent {
  id: number;
  employees: number;
  accounts: number;
  biometrics: number;
  flagged: number;
  high_risk: number;
  max_score: number | null;
}

export type GraphNodeKind = "employee" | "account" | "biometric";

export interface GraphNode {
  id: string;
  kind: GraphNodeKind;
  component: number;
  /** Employee ref, masked account (`******1234`) or "Shared biometric ID". */
  label: string;
  employee_id: string | null;
  row_number: number | null;
  department: string | null;
  classification: Classification | null;
  fraud_score: number | null;
  review_status: ReviewStatus | null;
  rules: string[];
  holders: number | null;
  bank: string | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  kind: "account" | "biometric";
  component: number;
}

export interface NetworkGraph {
  upload_id: string;
  include_unflagged: boolean;
  total_components: number;
  components: GraphComponent[];
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface NetworkFilters {
  include_unflagged?: boolean;
  limit?: number;
}

export interface Bank {
  code: string;
  name: string;
}

export interface EmployeeFilters {
  classification?: Classification;
  rule?: string;
  review_status?: ReviewStatus;
  /** Only REVIEW_REQUIRED and HIGH_RISK rows. */
  flagged?: boolean;
  limit?: number;
  offset?: number;
  sort_by?: "row_number" | "fraud_score";
  sort_order?: "asc" | "desc";
}

/** Filters the payee-list export shares with the employee list (FR-026). */
export type PayeeFilters = Pick<EmployeeFilters, "classification" | "rule" | "review_status" | "flagged">;

export type PayeeStatus = "APPROVED" | "BLOCKED";

/** `GET /api/uploads/{id}/payee-list`: what the CSV would contain (PRO-54). */
export interface PayeeListSummary {
  upload_id: string;
  total: number;
  approved: number;
  blocked: number;
  reasons: { payee_status: PayeeStatus; reason: string; count: number }[];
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
