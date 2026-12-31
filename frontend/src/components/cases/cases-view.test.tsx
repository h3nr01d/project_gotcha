// @vitest-environment jsdom
import { Suspense } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { employee, page, summary, upload } from "@/test/fixtures";

const replace = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/cases/up-1",
  useSearchParams: () => new URLSearchParams(search),
}));

const listEmployees = vi.fn();
const getAnalysis = vi.fn();
const getUpload = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: {
    listEmployees: (...a: unknown[]) => listEmployees(...a),
    getAnalysis: (...a: unknown[]) => getAnalysis(...a),
    getUpload: (...a: unknown[]) => getUpload(...a),
  },
}));

import { CasesView } from "./cases-view";

const renderView = async () => {
  let r!: ReturnType<typeof render>;
  await act(async () => {
    r = render(
    <Suspense fallback={<p>suspended</p>}>
      <CasesView params={Promise.resolve({ uploadId: "up-1" })} />
    </Suspense>,
  );
  });
  return r;
};

beforeEach(() => {
  search = "";
  getAnalysis.mockResolvedValue(summary());
  getUpload.mockResolvedValue(upload());
});
afterEach(() => {
  cleanup();
  replace.mockReset();
  listEmployees.mockReset();
  getAnalysis.mockReset();
});

describe("CasesView (FR-022)", () => {
  it("asks the server for the filters in the URL", async () => {
    search = "classification=HIGH_RISK&rule=SHARED_ACCOUNT&page=2";
    listEmployees.mockResolvedValue(page([employee()], 51, 50));
    await renderView();
    await screen.findByRole("link", { name: "EMP-A" });
    expect(listEmployees).toHaveBeenCalledWith("up-1", {
      classification: "HIGH_RISK",
      rule: "SHARED_ACCOUNT",
      review_status: undefined,
      sort_by: "fraud_score",
      sort_order: "desc",
      limit: 50,
      offset: 50,
    });
    expect(screen.getByText(/51–51 of 51 · page 2 of 2/)).toBeTruthy();
  });

  it("renders masked accounts and links to case detail", async () => {
    listEmployees.mockResolvedValue(page([employee({ bank_account: "0123456789" })]));
    const { container } = await renderView();
    const link = await screen.findByRole("link", { name: "EMP-A" });
    expect(link.getAttribute("href")).toBe("/case/emp-1");
    expect(container.textContent).not.toContain("0123456789");
    expect(screen.getByText("******6789")).toBeTruthy();
  });

  it("writes filter changes to the URL and resets to page 1", async () => {
    search = "page=3";
    listEmployees.mockResolvedValue(page([employee()], 200, 100));
    await renderView();
    await screen.findByRole("link", { name: "EMP-A" });
    fireEvent.change(screen.getByLabelText("Classification"), { target: { value: "REVIEW_REQUIRED" } });
    expect(replace).toHaveBeenCalledWith("/cases/up-1?classification=REVIEW_REQUIRED", { scroll: false });
  });

  it("offers rules that fired on this upload", async () => {
    listEmployees.mockResolvedValue(page([employee()]));
    await renderView();
    await screen.findByRole("option", { name: /DR-004/ });
    const options = screen.getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(expect.arrayContaining([expect.stringMatching(/^DR-001/), expect.stringMatching(/^DR-004/)]));
  });

  it("pages forward and disables Previous on page 1", async () => {
    listEmployees.mockResolvedValue(page([employee()], 120));
    await renderView();
    await screen.findByRole("link", { name: "EMP-A" });
    expect((screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(replace).toHaveBeenCalledWith("/cases/up-1?page=2", { scroll: false });
  });

  it("shows an empty state when nothing matches", async () => {
    search = "classification=VERIFIED";
    listEmployees.mockResolvedValue(page([], 0));
    await renderView();
    expect(await screen.findByText("No cases match these filters.")).toBeTruthy();
  });

  it("clears the filters from the empty state", async () => {
    search = "classification=HIGH_RISK&rule=SHARED_ACCOUNT";
    listEmployees.mockResolvedValue(page([]));
    await renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Clear filters" }));
    expect(replace).toHaveBeenCalledWith("/cases/up-1", { scroll: false });
  });

  it("names the upload, and still lists cases when that lookup fails", async () => {
    listEmployees.mockResolvedValue(page([employee()]));
    await renderView();
    expect(screen.getByText("synthetic-payroll.csv · Nov 2026")).toBeTruthy();
    cleanup();
    getUpload.mockRejectedValue(new Error("down"));
    await renderView();
    expect(screen.queryByText(/synthetic-payroll/)).toBeNull();
    expect(screen.getByRole("link", { name: "EMP-A" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
