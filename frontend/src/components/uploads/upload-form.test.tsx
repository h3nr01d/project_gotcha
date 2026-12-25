// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { UploadCreated } from "@/lib/api-types";
import { upload } from "@/test/fixtures";

const createUpload = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: { createUpload: (...a: unknown[]) => createUpload(...a) },
}));

import { ApiError } from "@/lib/api";

import { UploadForm } from "./upload-form";

afterEach(() => {
  cleanup();
  createUpload.mockReset();
});

const csv = (name = "synthetic.csv", body = "employee_ref\n") => new File([body], name, { type: "text/csv" });

function fill({ file = csv(), month = "2026-11" }: { file?: File | null; month?: string } = {}) {
  if (file) fireEvent.change(screen.getByLabelText("Payroll CSV"), { target: { files: [file] } });
  if (month) fireEvent.change(screen.getByLabelText("Pay period"), { target: { value: month } });
}

const submit = async () => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: /upload and analyse/i }));
  });
};

const created = (o: Partial<UploadCreated> = {}): UploadCreated => ({
  ...upload({ status: "queued", attempts: 0, completed_at: null }),
  warnings: [],
  quality: {},
  dropped_columns: [],
  ...o,
});

describe("UploadForm (FR-001, FR-002, DEC-026)", () => {
  it("requires a file and a pay period before sending", async () => {
    render(<UploadForm />);
    await submit();
    expect(createUpload).not.toHaveBeenCalled();
    expect(screen.getByText("Choose a payroll CSV file.")).toBeTruthy();
    expect(screen.getByText("Choose the pay month this file covers.")).toBeTruthy();
    expect(screen.getByLabelText("Pay period").getAttribute("aria-invalid")).toBe("true");
  });

  it("rejects a non-CSV file in the browser", async () => {
    render(<UploadForm />);
    fill({ file: csv("payroll.xlsx") });
    await submit();
    expect(createUpload).not.toHaveBeenCalled();
    expect(screen.getByText(/Choose a \.csv file/)).toBeTruthy();
  });

  it("sends the file with pay_period as YYYY-MM-01 and shows the queued upload", async () => {
    createUpload.mockResolvedValue(
      created({
        warnings: [{ row: 12, column: "bank_code", type: "unknown_bank", message: "Row 12, bank_code: bank is not in the bank list" }],
        quality: { unknown_bank: 3, missing_optional: 0 },
        dropped_columns: ["notes"],
      }),
    );
    render(<UploadForm />);
    fill();
    await submit();
    const [file, period] = createUpload.mock.calls[0];
    expect((file as File).name).toBe("synthetic.csv");
    expect(period).toBe("2026-11-01");
    expect(screen.getByRole("status").textContent).toMatch(/Upload queued.*synthetic-payroll\.csv · Nov 2026 · 100 rows/);
    expect(screen.getByText("Accepted with 1 warning")).toBeTruthy();
    expect(screen.getByText("Bank is not in the bank list")).toBeTruthy();
    expect(screen.getByText("notes")).toBeTruthy();
    expect(screen.getByText("unknown_bank")).toBeTruthy();
    expect(screen.queryByText("missing_optional")).toBeNull();
    expect(screen.getByRole("link", { name: "Track it on Uploads" }).getAttribute("href")).toBe("/uploads");
  });

  it("resets for another upload", async () => {
    createUpload.mockResolvedValue(created());
    render(<UploadForm />);
    fill();
    await submit();
    fireEvent.click(screen.getByRole("button", { name: "Upload another file" }));
    expect((screen.getByLabelText("Pay period") as HTMLInputElement).value).toBe("");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("lists a rejected file's problems by row and column, without cell values", async () => {
    createUpload.mockRejectedValue(
      new ApiError(400, "The file was not accepted: 2 problem(s) found", "err-9", [
        { row: 3, column: "salary", type: "not_a_number", message: "Row 3, salary: not a number" },
        { row: null as unknown as undefined, column: "department", type: "missing_column", message: "department: required column is missing" },
      ]),
    );
    render(<UploadForm />);
    fill();
    await submit();
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toMatch(/2 problem\(s\) found \(reference err-9\)/);
    expect(screen.getByText("Not a number")).toBeTruthy();
    expect(screen.getByText("Required column is missing")).toBeTruthy();
    // The form stays filled so the user can fix the file and resend.
    expect((screen.getByLabelText("Pay period") as HTMLInputElement).value).toBe("2026-11");
  });

  it("shows a permission error with its reference", async () => {
    createUpload.mockRejectedValue(new ApiError(403, "You do not have permission to do that.", "err-3"));
    render(<UploadForm />);
    fill();
    await submit();
    expect(screen.getByRole("alert").textContent).toBe("You do not have permission to do that. (reference err-3)");
  });

  it("sends once even if the button is pressed again while uploading", async () => {
    let resolve: (v: UploadCreated) => void = () => {};
    createUpload.mockReturnValue(new Promise<UploadCreated>((r) => (resolve = r)));
    render(<UploadForm />);
    fill();
    await submit();
    const button = screen.getByRole("button", { name: /uploading/i });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    fireEvent.submit(button.closest("form")!);
    expect(createUpload).toHaveBeenCalledTimes(1);
    await act(async () => resolve(created()));
    expect(screen.getByRole("status")).toBeTruthy();
  });

  it("offers a header-only template", () => {
    render(<UploadForm />);
    const href = screen.getByRole("link", { name: /download the template/i }).getAttribute("href")!;
    const body = decodeURIComponent(href.split(",").slice(1).join(","));
    expect(body.split("\n").filter(Boolean)).toHaveLength(1);
    expect(body).toMatch(/^employee_ref,name,department,salary,bank_account,bank_name,bank_code/);
  });
});
