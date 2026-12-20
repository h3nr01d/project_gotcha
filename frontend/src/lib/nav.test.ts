import { describe, expect, it } from "vitest";

import { activeNavItem } from "./nav";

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
