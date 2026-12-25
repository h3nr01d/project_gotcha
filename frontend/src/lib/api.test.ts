import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const backendFetch = vi.fn();
vi.mock("@/lib/backend", () => ({ backendFetch: (...a: unknown[]) => backendFetch(...a) }));

import { ApiError, MAX_EMPLOYEE_PAGE, api, attachmentName, errorMessage } from "./api";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("api client", () => {
  beforeEach(() => {
    backendFetch.mockReset();
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("lists uploads with default paging", async () => {
    backendFetch.mockResolvedValue(json({ items: [], total: 0, limit: 20, offset: 0 }));
    const page = await api.listUploads();
    expect(backendFetch).toHaveBeenCalledWith("/api/uploads?limit=20&offset=0", {});
    expect(page.total).toBe(0);
  });

  it("builds employee filters, drops empty ones and caps the page size", async () => {
    backendFetch.mockResolvedValue(json({ items: [], total: 0, limit: 500, offset: 0 }));
    await api.listEmployees("u/1", {
      classification: "HIGH_RISK",
      rule: "",
      review_status: "OPEN",
      limit: 9999,
      offset: -5,
      sort_by: "fraud_score",
      sort_order: "desc",
    });
    const url = new URL(backendFetch.mock.calls[0][0], "http://x");
    expect(url.pathname).toBe("/api/uploads/u%2F1/employees");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      classification: "HIGH_RISK",
      review_status: "OPEN",
      sort_by: "fraud_score",
      sort_order: "desc",
      limit: String(MAX_EMPLOYEE_PAGE),
      offset: "0",
    });
  });

  it("sends the flagged filter as a boolean string", async () => {
    backendFetch.mockResolvedValue(json({ items: [], total: 0, limit: 50, offset: 0 }));
    await api.listEmployees("u1", { flagged: true });
    const url = new URL(backendFetch.mock.calls[0][0], "http://x");
    expect(url.searchParams.get("flagged")).toBe("true");
  });

  it.each([
    ["getUpload", () => api.getUpload("abc"), "/api/uploads/abc"],
    ["getAnalysis", () => api.getAnalysis("abc"), "/api/uploads/abc/analysis"],
    ["getEmployee", () => api.getEmployee("e1"), "/api/employees/e1"],
  ])("%s hits the contract path", async (_n, call, path) => {
    backendFetch.mockResolvedValue(json({}));
    await call();
    expect(backendFetch.mock.calls[0][0]).toBe(path);
  });

  it("unwraps the bank list", async () => {
    backendFetch.mockResolvedValue(json({ items: [{ code: "TEST-001", name: "Example Bank" }] }));
    expect(await api.listBanks()).toEqual([{ code: "TEST-001", name: "Example Bank" }]);
  });

  it("uploads multipart with fields `file` and `pay_period` (DEC-026)", async () => {
    backendFetch.mockResolvedValue(json({ id: "u1", status: "queued" }, 202));
    const file = new File(["employee_id\n"], "synthetic.csv", { type: "text/csv" });
    const up = await api.createUpload(file, "2026-11-01");
    const [path, init] = backendFetch.mock.calls[0];
    expect(path).toBe("/api/uploads");
    expect(init.method).toBe("POST");
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
    expect((init.body as FormData).get("pay_period")).toBe("2026-11-01");
    expect(up.status).toBe("queued");
  });

  it("raises ApiError with error_id and a safe message", async () => {
    backendFetch.mockResolvedValue(json({ detail: "Upload not found", status_code: 404, error_id: "err-1" }, 404));
    const err = await api.getUpload("x").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 404, detail: "Upload not found", errorId: "err-1" });
    expect(errorMessage(err)).toBe("Upload not found (reference err-1)");
  });

  it("keeps validation field errors", async () => {
    const detail = [{ loc: ["query", "limit"], msg: "too large", type: "value_error" }];
    backendFetch.mockResolvedValue(json({ detail, status_code: 422 }, 422));
    const err = await api.listUploads().catch((e) => e);
    expect(err.detail).toBe("Some fields are invalid.");
    expect(err.fieldErrors).toEqual(detail);
  });

  it("falls back to a generic message for non-JSON errors", async () => {
    backendFetch.mockResolvedValue(new Response("<html>bad gateway</html>", { status: 500 }));
    const err = await api.getUpload("x").catch((e) => e);
    expect(err.detail).toBe("Something went wrong on the server.");
    expect(err.errorId).toBeNull();
  });

  it("retries a GET on 503 then succeeds", async () => {
    backendFetch.mockResolvedValueOnce(new Response("", { status: 503 })).mockResolvedValueOnce(json({ id: "a" }));
    const p = api.getUpload("a");
    await vi.runAllTimersAsync();
    expect(await p).toEqual({ id: "a" });
    expect(backendFetch).toHaveBeenCalledTimes(2);
  });

  it("retries a GET on a network error at most twice", async () => {
    backendFetch.mockRejectedValue(new TypeError("Failed to fetch"));
    const p = api.getUpload("a").catch((e) => e);
    await vi.runAllTimersAsync();
    expect(await p).toBeInstanceOf(TypeError);
    expect(backendFetch).toHaveBeenCalledTimes(3);
    expect(errorMessage(await p)).toMatch(/Could not reach the server/);
  });

  it("never retries a write", async () => {
    backendFetch.mockResolvedValue(new Response("", { status: 503 }));
    const p = api.createUpload(new File(["x"], "a.csv"), "2026-11-01").catch((e) => e);
    await vi.runAllTimersAsync();
    expect((await p).status).toBe(503);
    expect(backendFetch).toHaveBeenCalledTimes(1);
  });

  it("never retries a write after a network error", async () => {
    backendFetch.mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api.createUpload(new File(["x"], "a.csv"), "2026-11-01")).rejects.toBeInstanceOf(TypeError);
    expect(backendFetch).toHaveBeenCalledTimes(1);
  });

  it("does not retry 4xx", async () => {
    backendFetch.mockResolvedValue(json({ detail: "Forbidden", status_code: 403 }, 403));
    await expect(api.getUpload("a")).rejects.toMatchObject({ status: 403 });
    expect(backendFetch).toHaveBeenCalledTimes(1);
  });
});

describe("payee list (FR-026, PRO-54)", () => {
  beforeEach(() => backendFetch.mockReset());

  it("asks for counts with the same filters as the case list", async () => {
    backendFetch.mockResolvedValue(json({ upload_id: "u1", total: 0, approved: 0, blocked: 0, reasons: [] }));
    await api.getPayeeSummary("u1", { classification: "HIGH_RISK", rule: undefined, flagged: true });
    expect(backendFetch).toHaveBeenCalledWith("/api/uploads/u1/payee-list?classification=HIGH_RISK&flagged=true", {});
  });

  it("downloads the CSV with the server's filename", async () => {
    backendFetch.mockResolvedValue(
      new Response("\ufeffrow_number\r\n", {
        status: 200,
        headers: { "Content-Type": "text/csv", "Content-Disposition": 'attachment; filename="payee-list-2026-11-abcd1234.csv"' },
      }),
    );
    const { blob, filename } = await api.downloadPayeeList("u1", { review_status: "OPEN" });
    expect(backendFetch.mock.calls[0][0]).toBe("/api/uploads/u1/payee-list.csv?review_status=OPEN");
    expect(filename).toBe("payee-list-2026-11-abcd1234.csv");
    expect(await blob.text()).toContain("row_number");
  });

  it("never retries a download, since each one is audited", async () => {
    backendFetch.mockResolvedValue(new Response("", { status: 503 }));
    await expect(api.downloadPayeeList("u1")).rejects.toMatchObject({ status: 503 });
    expect(backendFetch).toHaveBeenCalledTimes(1);
  });

  it("raises the envelope's message when the list is not ready", async () => {
    backendFetch.mockResolvedValue(
      json({ detail: "Payee list is not available: upload is processing", status_code: 409, error_id: "e1" }, 409),
    );
    const err = await api.downloadPayeeList("u1").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(errorMessage(err)).toBe("Payee list is not available: upload is processing (reference e1)");
  });

  it.each([
    ['attachment; filename="payee-list-2026-11-abcd1234.csv"', "payee-list-2026-11-abcd1234.csv"],
    ["attachment; filename=plain.csv", "plain.csv"],
    ['attachment; filename="../../etc/passwd.csv"', "_.._etc_passwd.csv"],
    ['attachment; filename="report.exe"', "payee-list-u-1.csv"],
    [null, "payee-list-u-1.csv"],
  ])("attachmentName(%j) = %j", (header, want) => expect(attachmentName(header, "u-1")).toBe(want));
});

describe("review (FR-024, PRO-40)", () => {
  beforeEach(() => backendFetch.mockReset());

  it("reads the signed-in user's roles and actions", async () => {
    const me = { id: "u-1", roles: ["auditor"], review_actions: { OPEN: ["CLEARED"] } };
    backendFetch.mockResolvedValue(json(me));
    expect(await api.getMe()).toEqual(me);
    expect(backendFetch.mock.calls[0][0]).toBe("/api/me");
  });

  it("sends a review as JSON PATCH with the status the reviewer saw", async () => {
    backendFetch.mockResolvedValue(json({ id: "e/1", review_status: "CLEARED" }));
    await api.reviewEmployee("e/1", { status: "CLEARED", expected_status: "OPEN", note: "Checked" });
    const [path, init] = backendFetch.mock.calls[0];
    expect(path).toBe("/api/employees/e%2F1/review");
    expect(init.method).toBe("PATCH");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(init.body)).toEqual({ status: "CLEARED", expected_status: "OPEN", note: "Checked" });
  });

  it("never retries a review, even on 503", async () => {
    backendFetch.mockResolvedValue(new Response("", { status: 503 }));
    await expect(api.reviewEmployee("e1", { status: "CLEARED", expected_status: "OPEN", note: "x" })).rejects.toMatchObject({
      status: 503,
    });
    expect(backendFetch).toHaveBeenCalledTimes(1);
  });

  it("keeps the 409 detail when the case changed", async () => {
    backendFetch.mockResolvedValue(json({ detail: "The case changed", status_code: 409, error_id: "e9" }, 409));
    const err = await api.reviewEmployee("e1", { status: "CLEARED", expected_status: "OPEN", note: "x" }).catch((e) => e);
    expect(err).toMatchObject({ status: 409, detail: "The case changed", errorId: "e9" });
  });

  it("unwraps the reason codes (PRO-53)", async () => {
    const statuses = { CLEARED: [{ code: "VERIFIED_IN_PERSON", label: "Verified in person" }] };
    backendFetch.mockResolvedValue(json({ statuses }));
    expect(await api.getReasonCodes()).toEqual(statuses);
    expect(backendFetch.mock.calls[0][0]).toBe("/api/review/reason-codes");
  });

  it("unwraps the review history", async () => {
    const entry = { from_status: "OPEN", to_status: "CLEARED", reason_code: "VERIFIED_IN_PERSON", note: "ok", reviewed_by: "u-1", reviewed_at: "2026-12-20T10:00:00Z" };
    backendFetch.mockResolvedValue(json({ items: [entry] }));
    expect(await api.listReviews("e1")).toEqual([entry]);
    expect(backendFetch.mock.calls[0][0]).toBe("/api/employees/e1/reviews");
  });
});

describe("network (FR-025, PRO-41)", () => {
  beforeEach(() => backendFetch.mockReset());

  it("asks for flagged groups by default and adds the toggle only when on", async () => {
    backendFetch.mockImplementation(async () => json({ components: [], nodes: [], edges: [] }));
    await api.getNetwork("u1", { limit: 50 });
    expect(backendFetch.mock.calls[0][0]).toBe("/api/uploads/u1/network?limit=50");
    await api.getNetwork("u1", { include_unflagged: true, limit: 50 });
    expect(backendFetch.mock.calls[1][0]).toBe("/api/uploads/u1/network?include_unflagged=true&limit=50");
  });
});
