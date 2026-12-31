import { describe, expect, it } from "vitest";

import { activeNavItem, pageLabel } from "./nav";

describe("activeNavItem", () => {
  it.each([
    ["/upload", "Upload"],
    ["/uploads", "Uploads"],
    ["/uploads/abc", "Uploads"],
    ["/cases", "Cases"],
    ["/cases/abc", "Cases"],
    ["/case/emp1", "Cases"],
    ["/results/abc", "Cases"],
    ["/payouts", "Payouts"],
  ])("%s → %s", (path, label) => expect(activeNavItem(path)?.label).toBe(label));
  it("does not match lookalike prefixes", () => {
    expect(activeNavItem("/casework")).toBeUndefined();
    expect(activeNavItem("/login")).toBeUndefined();
  });
});

describe("pageLabel", () => {
  it.each([
    ["/results/abc", "Results"],
    ["/case/emp1", "Case"],
    ["/cases/abc", "Cases"],
    ["/nowhere", "Gotcha"],
  ])("%s → %s", (path, label) => expect(pageLabel(path)).toBe(label));
});
