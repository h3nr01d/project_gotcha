import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const getClaims = vi.fn();
vi.mock("@supabase/ssr", () => ({
  createServerClient: vi.fn(() => ({ auth: { getClaims } })),
}));

import { config, proxy } from "./proxy";

const req = (path: string, cookie?: string) =>
  new NextRequest(new URL(path, "http://app.test"), cookie ? { headers: { cookie } } : undefined);

describe("proxy route guard (FR-040)", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "http://supabase.test");
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "anon");
    getClaims.mockReset();
  });
  afterEach(() => vi.unstubAllEnvs());

  it.each(["/", "/upload", "/uploads", "/cases", "/network", "/payouts"])(
    "redirects %s to /login without a session",
    async (path) => {
      getClaims.mockResolvedValue({ data: null, error: null });
      const res = await proxy(req(path));
      expect(res.status).toBe(307);
      const loc = new URL(res.headers.get("location")!);
      expect(loc.pathname).toBe("/login");
      expect(loc.searchParams.get("reason")).toBeNull();
    },
  );

  it("keeps the requested page as next", async () => {
    getClaims.mockResolvedValue({ data: null, error: null });
    const loc = new URL((await proxy(req("/cases?page=2"))).headers.get("location")!);
    expect(loc.searchParams.get("next")).toBe("/cases?page=2");
  });

  it("marks an expired session when an auth cookie was present", async () => {
    getClaims.mockResolvedValue({ data: null, error: new Error("JWT expired") });
    const res = await proxy(req("/cases", "sb-abc-auth-token=stale"));
    expect(new URL(res.headers.get("location")!).searchParams.get("reason")).toBe("expired");
  });

  it("lets a valid session through", async () => {
    getClaims.mockResolvedValue({ data: { claims: { sub: "u1", exp: 9e9 } }, error: null });
    const res = await proxy(req("/payouts"));
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });

  it.each(["/login", "/auth/callback?code=abc"])("does not guard %s", async (path) => {
    const res = await proxy(req(path));
    expect(res.headers.get("location")).toBeNull();
    expect(getClaims).not.toHaveBeenCalled();
  });

  it("fails closed when Supabase is not configured", async () => {
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "");
    const loc = new URL((await proxy(req("/upload"))).headers.get("location")!);
    expect(loc.pathname).toBe("/login");
    expect(loc.searchParams.get("reason")).toBe("unconfigured");
  });

  it("excludes static assets from the matcher", () => {
    const re = new RegExp(`^${config.matcher[0]}$`);
    expect(re.test("/_next/static/chunk.js")).toBe(false);
    expect(re.test("/favicon.ico")).toBe(false);
    expect(re.test("/cases")).toBe(true);
  });
});
