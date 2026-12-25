import { describe, expect, it } from "vitest";

import { duration, fileProblem, formatPayPeriod, isActive, problemText, toPayPeriod, isRetrying, parsePage, uploadsOffset } from "./uploads";

describe("upload status helpers", () => {
  it.each([
    ["queued", true],
    ["processing", true],
    ["completed", false],
    ["failed", false],
  ] as const)("%s active=%s", (status, active) => expect(isActive({ status })).toBe(active));

  it("flags a running job after an earlier attempt as retrying", () => {
    expect(isRetrying({ status: "processing", attempts: 2 })).toBe(true);
    expect(isRetrying({ status: "processing", attempts: 1 })).toBe(false);
    expect(isRetrying({ status: "failed", attempts: 3 })).toBe(false);
  });
});

describe("paging", () => {
  it.each([
    [null, 1],
    ["2", 2],
    ["0", 1],
    ["-4", 1],
    ["abc", 1],
  ])("page %s → %i", (raw, n) => expect(parsePage(raw)).toBe(n));
  it("offsets by page size", () => expect(uploadsOffset(3, 20)).toBe(40));
});

describe("duration", () => {
  it.each([
    ["2026-12-06T12:00:00Z", "2026-12-06T12:00:42Z", "42 s"],
    ["2026-12-06T12:00:00Z", "2026-12-06T12:03:10Z", "3 min"],
    ["2026-12-06T12:00:00Z", "2026-12-06T13:05:00Z", "1 h 5 min"],
    ["2026-12-06T12:00:00Z", null, ""],
  ])("%s → %s = %s", (a, b, out) => expect(duration(a, b)).toBe(out));
});

describe("formatPayPeriod (DEC-026)", () => {
  it("shows month and year without timezone drift", () => {
    expect(formatPayPeriod("2026-11-01")).toBe("Nov 2026");
    expect(formatPayPeriod("2027-01-01")).toBe("Jan 2027");
  });
  it.each(["2026-11-15", "2026-13-01", "Nov 2026", ""])("returns %j unchanged", (v) => expect(formatPayPeriod(v)).toBe(v));
});

describe("upload form helpers", () => {
  it.each([
    ["2026-11", "2026-11-01"],
    ["2026-01", "2026-01-01"],
    ["2026-13", null],
    ["2026-00", null],
    ["2026-11-01", null],
    ["", null],
  ])("toPayPeriod(%j) = %j", (month, want) => expect(toPayPeriod(month)).toBe(want));

  it("checks extension, emptiness and size", () => {
    expect(fileProblem({ name: "a.CSV", size: 10 })).toBeNull();
    expect(fileProblem({ name: "a.xlsx", size: 10 })).toMatch(/\.csv/);
    expect(fileProblem({ name: "a.csv", size: 0 })).toMatch(/empty/);
    expect(fileProblem({ name: "a.csv", size: 10 * 1024 * 1024 + 1 })).toMatch(/larger than 10 MB/);
    expect(fileProblem({ name: "a.csv", size: 10 * 1024 * 1024 })).toBeNull();
  });

  it("drops the row/column prefix the table already shows", () => {
    expect(problemText({ row: 3, column: "salary", message: "Row 3, salary: not a number" })).toBe("Not a number");
    expect(problemText({ column: "department", message: "department: required column is missing" })).toBe("Required column is missing");
    expect(problemText({ message: "The file is not UTF-8" })).toBe("The file is not UTF-8");
    expect(problemText({ row: 4, column: "name", message: "something else" })).toBe("Something else");
    expect(problemText({ type: "value_error" })).toBe("Value_error");
  });
});
