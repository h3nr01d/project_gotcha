import type { AnalysisSummary, Classification, EmployeeFilters, ReviewStatus } from "@/lib/api-types";
import { DEFAULT_EMPLOYEE_PAGE } from "@/lib/api";
import { CLASSIFICATIONS, REVIEW_STATUSES, flaggedTotal, ruleInfo } from "@/lib/fraud";

export interface RuleBar {
  code: string;
  id: string;
  label: string;
  count: number;
}

/** Per-rule counts, largest first, labelled by rule (never by flag `type`). */
export function ruleChartData(summary: Pick<AnalysisSummary, "fraud_breakdown">): RuleBar[] {
  return Object.entries(summary.fraud_breakdown ?? {})
    .filter(([, count]) => count > 0)
    .map(([code, count]) => {
      const info = ruleInfo(code);
      return { code, id: info.id, label: info.label, count };
    })
    .sort((a, b) => b.count - a.count || a.id.localeCompare(b.id));
}

/** "DR-001 Label, DR-003 Label" for rule codes, in rule-ID order. */
export function ruleInfoList(codes: string[]): string {
  return codes
    .map((c) => ruleInfo(c))
    .sort((a, b) => a.id.localeCompare(b.id))
    .map((i) => `${i.id} ${i.label}`)
    .join(", ");
}

export interface DepartmentBar {
  department: string;
  flagged: number;
  clear: number;
  total: number;
}

/** Departments with the most flagged records first; the rest are summed into "Other". */
export function departmentChartData(summary: Pick<AnalysisSummary, "department_breakdown">, limit = 8): DepartmentBar[] {
  const rows = [...(summary.department_breakdown ?? [])]
    .map((m) => ({
      department: m.department,
      flagged: m.flagged_count,
      clear: Math.max(0, m.total_employees - m.flagged_count),
      total: m.total_employees,
    }))
    .sort((a, b) => b.flagged - a.flagged || b.total - a.total || a.department.localeCompare(b.department));
  if (rows.length <= limit) return rows;
  const rest = rows.slice(limit - 1);
  const other = rest.reduce(
    (acc, r) => ({ ...acc, flagged: acc.flagged + r.flagged, clear: acc.clear + r.clear, total: acc.total + r.total }),
    { department: `Other (${rest.length})`, flagged: 0, clear: 0, total: 0 },
  );
  return [...rows.slice(0, limit - 1), other];
}

/**
 * QA-005 guard: `flagged_count` must equal REVIEW_REQUIRED + HIGH_RISK. Returns the
 * recomputed total when they disagree, so the UI can warn instead of showing two numbers.
 */
export function flaggedMismatch(summary: Pick<AnalysisSummary, "flagged_count" | "classification_counts">) {
  const expected = flaggedTotal(summary.classification_counts ?? {});
  return expected === summary.flagged_count ? null : { reported: summary.flagged_count, expected };
}

export function percent(part: number, whole: number): string {
  if (!whole) return "0%";
  const p = (part / whole) * 100;
  return `${p < 10 && p > 0 ? p.toFixed(1) : Math.round(p)}%`;
}

// --- Cases list state in the URL --------------------------------------------------------

export interface CasesQuery {
  classification?: Classification;
  rule?: string;
  review_status?: ReviewStatus;
  sort: "fraud_score" | "row_number";
  order: "asc" | "desc";
  page: number;
}

const isClassification = (v: string | null): v is Classification => !!v && v in CLASSIFICATIONS;
const isReviewStatus = (v: string | null): v is ReviewStatus => !!v && v in REVIEW_STATUSES;

/** Read filters from the URL, ignoring anything invalid (shareable, back-button friendly). */
export function parseCasesQuery(params: URLSearchParams): CasesQuery {
  const classification = params.get("classification");
  const review = params.get("review_status");
  const rule = params.get("rule");
  const page = Number.parseInt(params.get("page") ?? "1", 10);
  return {
    classification: isClassification(classification) ? classification : undefined,
    review_status: isReviewStatus(review) ? review : undefined,
    rule: rule && /^[A-Z0-9_-]{2,40}$/.test(rule) ? rule : undefined,
    sort: params.get("sort") === "row_number" ? "row_number" : "fraud_score",
    order: params.get("order") === "asc" ? "asc" : params.get("order") === "desc" ? "desc" : params.get("sort") === "row_number" ? "asc" : "desc",
    page: Number.isFinite(page) && page > 0 ? page : 1,
  };
}

/** Write filters back, leaving defaults out so URLs stay short. */
export function casesQueryString(q: CasesQuery): string {
  const params = new URLSearchParams();
  if (q.classification) params.set("classification", q.classification);
  if (q.rule) params.set("rule", q.rule);
  if (q.review_status) params.set("review_status", q.review_status);
  if (q.sort !== "fraud_score") params.set("sort", q.sort);
  const defaultOrder = q.sort === "row_number" ? "asc" : "desc";
  if (q.order !== defaultOrder) params.set("order", q.order);
  if (q.page > 1) params.set("page", String(q.page));
  const s = params.toString();
  return s ? `?${s}` : "";
}

export function toEmployeeFilters(q: CasesQuery, pageSize = DEFAULT_EMPLOYEE_PAGE): EmployeeFilters {
  return {
    classification: q.classification,
    rule: q.rule,
    review_status: q.review_status,
    sort_by: q.sort,
    sort_order: q.order,
    limit: pageSize,
    offset: (q.page - 1) * pageSize,
  };
}

export function pageCount(total: number, pageSize = DEFAULT_EMPLOYEE_PAGE): number {
  return Math.max(1, Math.ceil(total / pageSize));
}
