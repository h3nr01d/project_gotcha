import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const auth = { getSession: vi.fn(), signOut: vi.fn() };
let configured = true;
vi.mock("@/lib/supabase/browser", () => ({ getBrowserSupabase: () => (configured ? { auth } : null) }));

import { SessionExpiredError, backendFetch } from "./backend";

const assign = vi.fn();
const fetchMock = vi.fn();

describe("backendFetch", () => {
  beforeEach(() => {
    configured = true;
    vi.stubEnv("NEXT_PUBLIC_API_URL", "http://api.test/");
    vi.stubGlobal("window", { location: { pathname: "/cases", search: "?p=2", assign } });
    vi.stubGlobal("fetch", fetchMock);
    auth.getSession.mockResolvedValue({ data: { session: { access_token: "tok123" } } });
    auth.signOut.mockResolvedValue({ error: null });
    assign.mockReset();
    fetchMock.mockReset();
  });
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("sends the access token as a Bearer header", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 200 }));
    await backendFetch("/api/uploads", { headers: { "Content-Type": "application/json" } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://api.test/api/uploads");
    const headers = init.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer tok123");
    expect(headers.get("Content-Type")).toBe("application/json");
  });

  it("signs out and goes to /login on 401", async () => {
    fetchMock.mockResolvedValue(new Response("", { status: 401 }));
    await expect(backendFetch("/api/uploads")).rejects.toBeInstanceOf(SessionExpiredError);
    expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
    expect(assign).toHaveBeenCalledWith("/login?next=%2Fcases%3Fp%3D2&reason=expired");
  });

  it("does not call the backend without a session", async () => {
    auth.getSession.mockResolvedValue({ data: { session: null } });
    await expect(backendFetch("/api/uploads")).rejects.toBeInstanceOf(SessionExpiredError);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(assign).toHaveBeenCalledWith("/login?next=%2Fcases%3Fp%3D2&reason=expired");
  });

  it("passes other errors through for the caller", async () => {
    fetchMock.mockResolvedValue(new Response("", { status: 403 }));
    expect((await backendFetch("api/payouts")).status).toBe(403);
    expect(fetchMock.mock.calls[0][0]).toBe("http://api.test/api/payouts");
    expect(auth.signOut).not.toHaveBeenCalled();
  });

  it("refuses when Supabase is not configured", async () => {
    configured = false;
    await expect(backendFetch("/api/uploads")).rejects.toBeInstanceOf(SessionExpiredError);
    expect(assign).toHaveBeenCalledWith("/login?next=%2Fcases%3Fp%3D2&reason=unconfigured");
  });
});
