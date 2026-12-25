import type { AnalysisSummary, Employee, GraphNode, NetworkGraph, Page } from "@/lib/api-types";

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

/** A two-group network: three records on one masked account, two sharing a biometric ID. */
export function networkGraph(overrides: Partial<NetworkGraph> = {}): NetworkGraph {
  const emp = (n: number, component: number, classification: GraphNode["classification"], score: number | null): GraphNode => ({
    id: `emp-e${n}`,
    kind: "employee",
    component,
    label: `EMP-${n}`,
    employee_id: `e${n}`,
    row_number: n,
    department: "Example Department",
    classification,
    fraud_score: score,
    review_status: "OPEN",
    rules: [],
    holders: null,
    bank: null,
  });
  const link = (id: string, kind: "account" | "biometric", component: number, label: string, holders: number): GraphNode => ({
    id,
    kind,
    component,
    label,
    employee_id: null,
    row_number: null,
    department: null,
    classification: null,
    fraud_score: null,
    review_status: null,
    rules: [],
    holders,
    bank: kind === "account" ? "Example Bank" : null,
  });
  return {
    upload_id: "up-1",
    include_unflagged: false,
    total_components: 2,
    components: [
      { id: 1, employees: 3, accounts: 1, biometrics: 0, flagged: 3, high_risk: 2, max_score: 90 },
      { id: 2, employees: 2, accounts: 0, biometrics: 1, flagged: 1, high_risk: 0, max_score: 45 },
    ],
    nodes: [
      emp(1, 1, "HIGH_RISK", 90),
      emp(2, 1, "HIGH_RISK", 80),
      emp(3, 1, "REVIEW_REQUIRED", 50),
      link("acc-1", "account", 1, "******1234", 3),
      emp(4, 2, "REVIEW_REQUIRED", 45),
      emp(5, 2, "VERIFIED", 0),
      link("bio-1", "biometric", 2, "Shared biometric ID", 2),
    ],
    edges: [
      { id: "emp-e1--acc-1", source: "emp-e1", target: "acc-1", kind: "account", component: 1 },
      { id: "emp-e2--acc-1", source: "emp-e2", target: "acc-1", kind: "account", component: 1 },
      { id: "emp-e3--acc-1", source: "emp-e3", target: "acc-1", kind: "account", component: 1 },
      { id: "emp-e4--bio-1", source: "emp-e4", target: "bio-1", kind: "biometric", component: 2 },
      { id: "emp-e5--bio-1", source: "emp-e5", target: "bio-1", kind: "biometric", component: 2 },
    ],
    ...overrides,
  };
}
