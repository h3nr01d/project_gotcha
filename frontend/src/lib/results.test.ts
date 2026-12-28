import { describe, expect, it } from "vitest";

import {
  casesQueryString,
  flaggedMismatch,
  departmentChartData,
  pageCount,
  parseCasesQuery,
  percent,
  ruleChartData,
  ruleInfoList,
  toEmployeeFilters,
} from "./results";

describe("ruleChartData", () => {
  it("labels by rule, sorts by count, drops zeros", () => {
    const rows = ruleChartData({ fraud_breakdown: { SALARY_ANOMALY: 3, SHARED_ACCOUNT: 9, GHOST_WORKER: 0 } });
    expect(rows.map((r) => [r.id, r.count])).toEqual([
      ["DR-004", 9],
      ["DR-003", 3],
    ]);
    expect(rows[0].label).toMatch(/Shared bank account/);
  });
  it("handles an empty breakdown", () => expect(ruleChartData({ fraud_breakdown: {} })).toEqual([]));
});

describe("departmentChartData", () => {
  const m = (department: string, total: number, flagged: number) => ({
    department,
    total_employees: total,
    flagged_count: flagged,
  });
  it("sorts by flagged and splits flagged/clear", () => {
    const rows = departmentChartData({ department_breakdown: [m("A", 10, 1), m("B", 5, 4)] });
    expect(rows).toEqual([
      { department: "B", flagged: 4, clear: 1, total: 5 },
      { department: "A", flagged: 1, clear: 9, total: 10 },
    ]);
  });
  it("folds the tail into Other", () => {
    const many = Array.from({ length: 10 }, (_, i) => m(`M${i}`, 10, 10 - i));
    const rows = departmentChartData({ department_breakdown: many }, 4);
    expect(rows).toHaveLength(4);
    expect(rows[3]).toEqual({ department: "Other (7)", flagged: 7 + 6 + 5 + 4 + 3 + 2 + 1, clear: 3 + 4 + 5 + 6 + 7 + 8 + 9, total: 70 });
  });
});

describe("flaggedMismatch (QA-005)", () => {
  const counts = { VERIFIED: 90, REVIEW_REQUIRED: 6, HIGH_RISK: 4 };
  it("is null when counts agree", () => expect(flaggedMismatch({ flagged_count: 10, classification_counts: counts })).toBeNull());
  it("reports disagreement", () =>
    expect(flaggedMismatch({ flagged_count: 4, classification_counts: counts })).toEqual({ reported: 4, expected: 10 }));
});

describe("percent", () => {
  it.each([
    [0, 0, "0%"],
    [5, 100, "5.0%"],
    [25, 100, "25%"],
    [1, 3, "33%"],
  ])("%i of %i is %s", (a, b, out) => expect(percent(a, b)).toBe(out));
});

describe("cases query", () => {
  it("parses valid filters and defaults", () => {
    const q = parseCasesQuery(new URLSearchParams("classification=HIGH_RISK&rule=SHARED_ACCOUNT&review_status=OPEN&page=3"));
    expect(q).toEqual({ classification: "HIGH_RISK", rule: "SHARED_ACCOUNT", review_status: "OPEN", sort: "fraud_score", order: "desc", page: 3 });
  });
  it("ignores invalid values", () => {
    const q = parseCasesQuery(new URLSearchParams("classification=BAD&rule=<script>&review_status=x&page=-2&sort=zzz"));
    expect(q).toEqual({ classification: undefined, rule: undefined, review_status: undefined, sort: "fraud_score", order: "desc", page: 1 });
  });
  it("defaults row_number sort to ascending", () => {
    expect(parseCasesQuery(new URLSearchParams("sort=row_number")).order).toBe("asc");
  });
  it("round-trips and omits defaults", () => {
    const q = parseCasesQuery(new URLSearchParams("classification=REVIEW_REQUIRED&sort=row_number&page=2"));
    expect(casesQueryString(q)).toBe("?classification=REVIEW_REQUIRED&sort=row_number&page=2");
    expect(casesQueryString(parseCasesQuery(new URLSearchParams()))).toBe("");
  });
  it("maps to API filters with offset", () => {
    const f = toEmployeeFilters(parseCasesQuery(new URLSearchParams("page=3")), 50);
    expect(f).toMatchObject({ limit: 50, offset: 100, sort_by: "fraud_score", sort_order: "desc" });
  });
  it("counts pages", () => {
    expect(pageCount(0, 50)).toBe(1);
    expect(pageCount(101, 50)).toBe(3);
  });
});

describe("ruleInfoList", () => {
  it("labels skipped rule codes in rule-ID order", () => {
    expect(ruleInfoList(["SHARED_ACCOUNT", "GHOST_WORKER"])).toBe(
      "DR-001 Missing biometric, near-perfect attendance, DR-004 Shared bank account (5+ salaries)",
    );
  });
  it("is empty for no codes", () => expect(ruleInfoList([])).toBe(""));
});
