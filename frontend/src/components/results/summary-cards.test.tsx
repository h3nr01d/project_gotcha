// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { summary } from "@/test/fixtures";

import { SummaryCards } from "./summary-cards";

afterEach(cleanup);

const statValue = (label: string) => screen.getByText(label).nextElementSibling?.textContent;

describe("SummaryCards", () => {
  it("shows one flagged figure equal to review + high risk (FR-021)", () => {
    render(<SummaryCards summary={summary()} />);
    expect(statValue("Flagged")).toBe("10");
    expect(statValue("High risk")).toBe("4");
    expect(statValue("Review required")).toBe("6");
    expect(screen.getByText("10% of payroll")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("warns and uses the classification counts when the server disagrees (QA-005)", () => {
    render(<SummaryCards summary={summary({ flagged_count: 4 })} />);
    expect(screen.getByRole("alert").textContent).toMatch(/does not match/);
    expect(statValue("Flagged")).toBe("10");
  });

  it("shows annual exposure per risk class in naira and never calls it loss (DEC-024)", () => {
    render(<SummaryCards summary={summary()} />);
    expect(statValue("High-risk exposure")).toMatch(/₦1\.5M/);
    expect(statValue("Review exposure")).toMatch(/₦4\.2M/);
    expect(screen.queryByText(/estimated loss/i)).toBeNull();
  });
});
