// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { page, upload } from "@/test/fixtures";

const replace = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/uploads",
  useSearchParams: () => new URLSearchParams(search),
}));

const listUploads = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: { listUploads: (...a: unknown[]) => listUploads(...a) },
}));

import { ApiError } from "@/lib/api";
import { POLL_MS } from "@/lib/uploads";

import { UploadsView } from "./uploads-view";

const renderView = async () => {
  await act(async () => {
    render(<UploadsView />);
  });
};

beforeEach(() => {
  search = "";
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  replace.mockReset();
  listUploads.mockReset();
});

describe("UploadsView (FR-005)", () => {
  it("lists uploads and links completed ones to results and cases", async () => {
    listUploads.mockResolvedValue(page([upload(), upload({ id: "up-2", filename: "queued.csv", status: "queued", completed_at: null })]));
    await renderView();
    expect(listUploads).toHaveBeenCalledWith({ limit: 20, offset: 0 });
    expect(screen.getByRole("link", { name: "Results for synthetic-payroll.csv" }).getAttribute("href")).toBe("/results/up-1");
    expect(screen.getByRole("link", { name: "Cases for synthetic-payroll.csv" }).getAttribute("href")).toBe("/cases/up-1");
    expect(screen.getByRole("link", { name: "Network for synthetic-payroll.csv" }).getAttribute("href")).toBe("/network/up-1");
    expect(screen.queryByRole("link", { name: /for queued\.csv/ })).toBeNull();
    expect(screen.getByText("Queued")).toBeTruthy();
    expect(screen.getByText("42 s")).toBeTruthy();
    expect(screen.getAllByText("Nov 2026")).toHaveLength(2);
  });

  it("shows the failure reason and a retrying note", async () => {
    listUploads.mockResolvedValue(
      page([
        upload({ id: "f", filename: "bad.csv", status: "failed", error: "Analysis failed after 3 attempts", completed_at: null }),
        upload({ id: "r", filename: "slow.csv", status: "processing", attempts: 2, completed_at: null }),
      ]),
    );
    await renderView();
    expect(screen.getByText("Analysis failed after 3 attempts")).toBeTruthy();
    expect(screen.getByText("Retrying (attempt 2)")).toBeTruthy();
    expect(screen.getByText(/updates automatically/)).toBeTruthy();
  });

  it("polls while a job is active and stops when all are done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    listUploads
      .mockResolvedValueOnce(page([upload({ status: "processing", completed_at: null })]))
      .mockResolvedValue(page([upload()]));
    await renderView();
    expect(listUploads).toHaveBeenCalledTimes(1);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS);
    });
    expect(listUploads).toHaveBeenCalledTimes(2);
    expect(screen.getByText("Completed")).toBeTruthy();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS * 3);
    });
    expect(listUploads).toHaveBeenCalledTimes(2);
  });

  it("keeps the table on screen during a refresh", async () => {
    listUploads.mockResolvedValueOnce(page([upload()])).mockReturnValue(new Promise(() => {}));
    await renderView();
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(screen.getByRole("link", { name: "Results for synthetic-payroll.csv" })).toBeTruthy();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("pages through uploads via the URL", async () => {
    search = "page=2";
    listUploads.mockResolvedValue(page([upload()], 45, 20));
    await renderView();
    expect(listUploads).toHaveBeenCalledWith({ limit: 20, offset: 20 });
    expect(screen.getByText("Page 2 of 3")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Previous page" }));
    expect(replace).toHaveBeenCalledWith("/uploads", { scroll: false });
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(replace).toHaveBeenCalledWith("/uploads?page=3", { scroll: false });
  });

  it("shows an empty state with a link to upload", async () => {
    listUploads.mockResolvedValue(page([], 0));
    await renderView();
    expect(screen.getByText("No uploads yet.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Upload a payroll CSV" }).getAttribute("href")).toBe("/upload");
  });

  it("shows errors with their reference", async () => {
    listUploads.mockRejectedValue(new ApiError(500, "Internal server error", "err-7"));
    await renderView();
    expect(screen.getByRole("alert").textContent).toMatch(/reference err-7/);
  });
});
