// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PayeeListSummary } from "@/lib/api-types";

const getPayeeSummary = vi.fn();
const downloadPayeeList = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: {
    getPayeeSummary: (...a: unknown[]) => getPayeeSummary(...a),
    downloadPayeeList: (...a: unknown[]) => downloadPayeeList(...a),
  },
}));
const saveBlob = vi.fn();
vi.mock("@/lib/download", () => ({ saveBlob: (...a: unknown[]) => saveBlob(...a) }));

import { ApiError } from "@/lib/api";

import { PayeeExport, PayeeExportButton } from "./payee-export";

afterEach(() => {
  cleanup();
  getPayeeSummary.mockReset();
  downloadPayeeList.mockReset();
  saveBlob.mockReset();
});

const summary = (o: Partial<PayeeListSummary> = {}): PayeeListSummary => ({
  upload_id: "up-1",
  total: 100,
  approved: 88,
  blocked: 12,
  reasons: [
    { payee_status: "APPROVED", reason: "Verified; no rule reached the review threshold", count: 87 },
    { payee_status: "APPROVED", reason: "Cleared by a reviewer", count: 1 },
    { payee_status: "BLOCKED", reason: "Flagged for review; not yet reviewed", count: 7 },
    { payee_status: "BLOCKED", reason: "High risk; not yet reviewed", count: 4 },
    { payee_status: "BLOCKED", reason: "Confirmed ghost worker by a reviewer", count: 1 },
  ],
  ...o,
});

const file = { blob: new Blob(["row_number\r\n"], { type: "text/csv" }), filename: "payee-list-2026-11-up1.csv" };

const renderPanel = async () => {
  await act(async () => {
    render(<PayeeExport uploadId="up-1" />);
  });
};

const statValue = (label: string) => screen.getByText(label, { selector: "dt" }).nextElementSibling?.textContent;

describe("PayeeExport (FR-026, DEC-029)", () => {
  it("shows approved and blocked counts, each reason, and how many are unreviewed", async () => {
    getPayeeSummary.mockResolvedValue(summary());
    await renderPanel();
    expect(getPayeeSummary).toHaveBeenCalledWith("up-1");
    expect(statValue("Approved")).toBe("88");
    expect(statValue("Blocked")).toBe("12");
    expect(screen.getAllByRole("row")).toHaveLength(1 + 5);
    expect(screen.getByRole("note").textContent).toMatch(/^11 flagged records are not yet reviewed and blocked/);
    expect(screen.getByText(/match rows to your payroll by employee ref/)).toBeTruthy();
  });

  it("has no unreviewed note when every flagged record is reviewed", async () => {
    getPayeeSummary.mockResolvedValue(
      summary({ reasons: [{ payee_status: "APPROVED", reason: "Cleared by a reviewer", count: 100 }] }),
    );
    await renderPanel();
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("downloads the CSV once and saves it under the server's name", async () => {
    getPayeeSummary.mockResolvedValue(summary());
    let resolve: (v: typeof file) => void = () => {};
    downloadPayeeList.mockReturnValue(new Promise((r) => (resolve = r)));
    await renderPanel();

    const button = screen.getByRole("button", { name: "Download payee list (CSV)" });
    fireEvent.click(button);
    fireEvent.click(screen.getByRole("button", { name: "Preparing…" }));
    expect(downloadPayeeList).toHaveBeenCalledTimes(1);
    expect(downloadPayeeList).toHaveBeenCalledWith("up-1", {});

    await act(async () => resolve(file));
    expect(saveBlob).toHaveBeenCalledWith(file.blob, "payee-list-2026-11-up1.csv");
    expect(screen.getByRole("button", { name: "Download payee list (CSV)" })).toBeTruthy();
  });

  it("shows a failed download with its reference and lets the user try again", async () => {
    getPayeeSummary.mockResolvedValue(summary());
    downloadPayeeList.mockRejectedValueOnce(new ApiError(500, "Something went wrong on the server.", "err-7"));
    await renderPanel();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Download payee list (CSV)" }));
    });
    expect(screen.getByRole("alert").textContent).toBe("Something went wrong on the server. (reference err-7)");
    expect(saveBlob).not.toHaveBeenCalled();

    downloadPayeeList.mockResolvedValueOnce(file);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Download payee list (CSV)" }));
    });
    expect(saveBlob).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a counts error with a retry", async () => {
    getPayeeSummary.mockRejectedValueOnce(new ApiError(503, "Service unavailable", "err-8"));
    await renderPanel();
    expect(screen.getByRole("alert").textContent).toMatch(/Service unavailable \(reference err-8\)/);
    getPayeeSummary.mockResolvedValueOnce(summary());
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    });
    expect(statValue("Approved")).toBe("88");
  });

  it("never shows an account number (NFR-003)", async () => {
    getPayeeSummary.mockResolvedValue(summary());
    await renderPanel();
    expect(document.body.textContent).not.toMatch(/\d{10}/);
  });
});

describe("PayeeExportButton", () => {
  it("exports with the cases page's filters", async () => {
    downloadPayeeList.mockResolvedValue(file);
    render(<PayeeExportButton uploadId="up-1" filters={{ classification: "HIGH_RISK", review_status: "OPEN" }} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Export these cases" }));
    });
    expect(downloadPayeeList).toHaveBeenCalledWith("up-1", { classification: "HIGH_RISK", review_status: "OPEN" });
    expect(saveBlob).toHaveBeenCalledWith(file.blob, file.filename);
  });
});
