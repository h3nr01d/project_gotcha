import type { AnalysisSummary, Employee, Page } from "@/lib/api-types";

/** Synthetic records only: invented refs, masked accounts, no real names or numbers. */
export function employee(overrides: Partial<Employee> = {}): Employee {
  return {
    id: "emp-1",
    upload_id: "up-1",
    row_number: 7,
    employee_ref: "EMP-A",
    name: "Test Person A",
    department: "Example Department",
    salary: 100000,
    bank_account: "******1234",
    bank_name: "Example Bank",
    bank_code: "TEST-001",
    biometric_id: null,
    attendance_rate: 99.8,
    employment_date: "2020-01-15",
    fraud_score: 95,
    classification: "HIGH_RISK",
    red_flags: [
      {
        rule: "SHARED_ACCOUNT",
        rule_id: "DR-004",
        type: "NETWORK",
        severity: "HIGH",
        description: "Bank account receives 5 salaries",
        evidence: "Account ******1234 linked to 5 employees",
      },
    ],
    rules: ["SHARED_ACCOUNT"],
    review_status: "OPEN",
    review_reason: null,
    review_note: null,
    reviewed_by: null,
    reviewed_at: null,
    ...overrides,
  };
}

export function summary(overrides: Partial<AnalysisSummary> = {}): AnalysisSummary {
  return {
    upload_id: "up-1",
    total_employees: 100,
    flagged_count: 10,
    estimated_annual_exposure: { high_risk: 1500000, review_required: 4200000 },
    classification_counts: { VERIFIED: 90, REVIEW_REQUIRED: 6, HIGH_RISK: 4 },
    fraud_breakdown: { SHARED_ACCOUNT: 5, GHOST_WORKER: 3 },
    department_breakdown: [{ department: "Example Department", total_employees: 100, flagged_count: 10 }],
    as_of: "2026-11-30",
    rules_skipped: [],
    rule_config: null,
    analysis_duration_seconds: 0.4,
    processed_at: "2026-12-06T12:00:02Z",
    ...overrides,
  };
}

export function page<T>(items: T[], total = items.length, offset = 0): Page<T> {
  return { items, total, limit: 50, offset };
}

export function upload(overrides: Partial<import("@/lib/api-types").Upload> = {}): import("@/lib/api-types").Upload {
  return {
    id: "up-1",
    filename: "synthetic-payroll.csv",
    pay_period: "2026-11-01",
    total_rows: 100,
    status: "completed",
    error: null,
    attempts: 1,
    created_at: "2026-12-06T12:00:00Z",
    completed_at: "2026-12-06T12:00:42Z",
    ...overrides,
  };
}
