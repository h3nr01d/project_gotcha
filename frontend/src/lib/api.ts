"use client";

import type {
  AnalysisSummary,
  Bank,
  Employee,
  EmployeeFilters,
  FieldError,
  Me,
  NetworkFilters,
  NetworkGraph,
  Page,
  PageParams,
  PayeeFilters,
  PayeeListSummary,
  ReasonCodes,
  ReviewEntry,
  ReviewHistory,
  ReviewInput,
  Upload,
  UploadCreated,
} from "@/lib/api-types";
import { backendFetch } from "@/lib/backend";

/** Employee page size cap from the contract (NFR-008). */
export const MAX_EMPLOYEE_PAGE = 500;
export const DEFAULT_UPLOAD_PAGE = 20;
export const DEFAULT_EMPLOYEE_PAGE = 50;

const RETRY_STATUSES = new Set([502, 503, 504]);
const RETRY_DELAYS_MS = [300, 1000];

/** A backend error with its `error_id`, so support can match it to the server log. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly errorId: string | null = null,
    readonly fieldErrors: FieldError[] = [],
  ) {
    super(detail);
    this.name = "ApiError";
  }
}

/** One line for the UI: the backend's safe message plus the reference to quote. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    return err.errorId ? `${err.detail} (reference ${err.errorId})` : err.detail;
  }
  return "Could not reach the server. Check your connection and try again.";
}

type Query = Record<string, string | number | boolean | undefined>;

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

const FALLBACK_DETAIL: Record<number, string> = {
  400: "The request was not accepted.",
  403: "You do not have permission to do that.",
  404: "Not found.",
  409: "That is not available yet.",
  413: "The file is too large.",
  422: "Some fields are invalid.",
  429: "Too many requests, try again shortly.",
};

async function toApiError(res: Response): Promise<ApiError> {
  let body: Record<string, unknown> = {};
  try {
    body = (await res.json()) as Record<string, unknown>;
  } catch {
    // Non-JSON error page (proxy, gateway): fall back to a generic message.
  }
  const raw = body.detail;
  const fieldErrors = (Array.isArray(raw) ? raw : Array.isArray(body.errors) ? body.errors : []) as FieldError[];
  const detail =
    typeof raw === "string" && raw ? raw : (FALLBACK_DETAIL[res.status] ?? "Something went wrong on the server.");
  const errorId = typeof body.error_id === "string" ? body.error_id : null;
  return new ApiError(res.status, detail, errorId, fieldErrors);
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * GETs retry on network errors and 502/503/504. Anything that writes is sent exactly once:
 * a retried upload could create a second job (PRO-35: "retries nothing that writes").
 */
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const retries = method === "GET" ? RETRY_DELAYS_MS : [];

  for (let attempt = 0; ; attempt++) {
    let res: Response;
    try {
      res = await backendFetch(path, init);
    } catch (err) {
      if (err instanceof TypeError && attempt < retries.length) {
        await sleep(retries[attempt]);
        continue;
      }
      throw err;
    }
    if (res.ok) return (await res.json()) as T;
    if (RETRY_STATUSES.has(res.status) && attempt < retries.length) {
      await sleep(retries[attempt]);
      continue;
    }
    throw await toApiError(res);
  }
}

const enc = encodeURIComponent;

/** The server's attachment filename, reduced to safe characters; a fallback if absent. */
export function attachmentName(disposition: string | null, uploadId: string): string {
  const raw = /filename="?([^";]+)"?/i.exec(disposition ?? "")?.[1] ?? "";
  const safe = raw.replace(/[^\w.-]/g, "_").replace(/^\.+/, "");
  return safe.toLowerCase().endsWith(".csv") ? safe : `payee-list-${uploadId.slice(0, 8).replace(/[^\w-]/g, "")}.csv`;
}

export const api = {
  /** POST /api/uploads (auditor). `payPeriod` is `YYYY-MM-01` (DEC-026). Never retried. */
  createUpload(file: File, payPeriod: string): Promise<UploadCreated> {
    const form = new FormData();
    form.append("file", file);
    form.append("pay_period", payPeriod);
    return request<UploadCreated>("/api/uploads", { method: "POST", body: form });
  },

  listUploads({ limit = DEFAULT_UPLOAD_PAGE, offset = 0 }: PageParams = {}): Promise<Page<Upload>> {
    return request(withQuery("/api/uploads", { limit, offset }));
  },

  getUpload(uploadId: string): Promise<Upload> {
    return request(`/api/uploads/${enc(uploadId)}`);
  },

  getAnalysis(uploadId: string): Promise<AnalysisSummary> {
    return request(`/api/uploads/${enc(uploadId)}/analysis`);
  },

  listEmployees(uploadId: string, filters: EmployeeFilters = {}): Promise<Page<Employee>> {
    const { limit = DEFAULT_EMPLOYEE_PAGE, offset = 0, ...rest } = filters;
    const query = { ...rest, limit: Math.min(Math.max(1, limit), MAX_EMPLOYEE_PAGE), offset: Math.max(0, offset) };
    return request(withQuery(`/api/uploads/${enc(uploadId)}/employees`, query));
  },

  getEmployee(employeeId: string): Promise<Employee> {
    return request(`/api/employees/${enc(employeeId)}`);
  },

  /** Records linked by a shared account or biometric ID, largest groups first (FR-025). */
  getNetwork(uploadId: string, { include_unflagged, limit }: NetworkFilters = {}): Promise<NetworkGraph> {
    const query = { include_unflagged: include_unflagged || undefined, limit };
    return request(withQuery(`/api/uploads/${enc(uploadId)}/network`, query));
  },

  /** The signed-in user's roles and allowed review changes (PRO-40). */
  getMe(): Promise<Me> {
    return request("/api/me");
  },

  /**
   * Record a review decision (FR-024). Sent once, never retried: a retry after a lost
   * response would be refused as stale (409) or could repeat the decision.
   */
  reviewEmployee(employeeId: string, body: ReviewInput): Promise<Employee> {
    return request(`/api/employees/${enc(employeeId)}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  /** The fixed reason codes for each decision (PRO-53), for the review form. */
  async getReasonCodes(): Promise<ReasonCodes["statuses"]> {
    return (await request<ReasonCodes>("/api/review/reason-codes")).statuses;
  },

  /** Every review decision on a case, oldest first, from the audit log (FR-044). */
  async listReviews(employeeId: string): Promise<ReviewEntry[]> {
    return (await request<ReviewHistory>(`/api/employees/${enc(employeeId)}/reviews`)).items;
  },

  /** Approved/blocked counts for the payee list with these filters (FR-026, PRO-54). */
  getPayeeSummary(uploadId: string, filters: PayeeFilters = {}): Promise<PayeeListSummary> {
    return request(withQuery(`/api/uploads/${enc(uploadId)}/payee-list`, filters));
  },

  /**
   * The payee-list CSV as a file. Sent once, never retried: each download writes an
   * audit row (FR-044). Accounts in it are masked by the backend (DEC-030).
   */
  async downloadPayeeList(uploadId: string, filters: PayeeFilters = {}): Promise<{ blob: Blob; filename: string }> {
    const res = await backendFetch(withQuery(`/api/uploads/${enc(uploadId)}/payee-list.csv`, filters), {});
    if (!res.ok) throw await toApiError(res);
    return { blob: await res.blob(), filename: attachmentName(res.headers.get("Content-Disposition"), uploadId) };
  },

  async listBanks(): Promise<Bank[]> {
    return (await request<{ items: Bank[] }>("/api/banks")).items;
  },
};
