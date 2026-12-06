import { describe, expect, it } from "vitest";

import { CLASSIFICATIONS, RULES, displayAccount, flaggedTotal, formatNaira, isFlagged, ruleInfo } from "./fraud";

describe("flagged definition (FR-021)", () => {
  it("is everything except VERIFIED", () => {
    expect(isFlagged("VERIFIED")).toBe(false);
    expect(isFlagged("REVIEW_REQUIRED")).toBe(true);
    expect(isFlagged("HIGH_RISK")).toBe(true);
  });
  it("sums flagged classes", () => {
    expect(flaggedTotal({ VERIFIED: 9, REVIEW_REQUIRED: 3, HIGH_RISK: 2 })).toBe(5);
    expect(flaggedTotal({})).toBe(0);
  });
});

describe("labels", () => {
  it("covers every classification", () => {
    expect(Object.keys(CLASSIFICATIONS).sort()).toEqual(["HIGH_RISK", "REVIEW_REQUIRED", "VERIFIED"]);
  });
  it("has 18 unique rules", () => {
    expect(new Set(RULES.map((r) => r.id)).size).toBe(18);
    expect(new Set(RULES.map((r) => r.code)).size).toBe(18);
  });
  it("looks up by code or id", () => {
    expect(ruleInfo("SHARED_ACCOUNT").id).toBe("DR-004");
    expect(ruleInfo("DR-002").code).toBe("DUPLICATE_IDENTITY");
  });
  it("labels DR-001 and DR-002 differently (QA-006)", () => {
    expect(ruleInfo("DR-001").label).not.toBe(ruleInfo("DR-002").label);
  });
  it("renders unknown rules by key", () => {
    expect(ruleInfo("NEW_RULE")).toEqual({ id: "NEW_RULE", code: "NEW_RULE", label: "new rule" });
  });
});

describe("formatNaira", () => {
  it("formats naira without kobo", () => {
    expect(formatNaira(1250000)).toMatch(/^₦1,250,000$/);
  });
  it("compacts large values", () => {
    expect(formatNaira(1250000, { compact: true })).toMatch(/₦1\.3M/);
  });
  it.each([null, undefined, Number.NaN, Infinity])("renders %s as a dash", (v) => {
    expect(formatNaira(v as number)).toBe("—");
  });
});

describe("displayAccount (NFR-003)", () => {
  it("keeps already-masked values", () => expect(displayAccount("******1234")).toBe("******1234"));
  it("re-masks an unmasked value", () => expect(displayAccount("0123456789")).toBe("******6789"));
  it("never shows short values", () => expect(displayAccount("12")).toBe("******"));
  it("handles empty", () => expect(displayAccount(null)).toBe("—"));
});

describe("maskAccountsInText (NFR-003)", () => {
  it("masks long digit runs in evidence", async () => {
    const { maskAccountsInText } = await import("./fraud");
    expect(maskAccountsInText("Account 0123456789 linked to 5 employees")).toBe("Account ******6789 linked to 5 employees");
    expect(maskAccountsInText("Account ******1234 linked to 5")).toBe("Account ******1234 linked to 5");
    expect(maskAccountsInText("99.6% attendance, 5 salaries")).toBe("99.6% attendance, 5 salaries");
  });
});
