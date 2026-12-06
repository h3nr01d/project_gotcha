import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const exchangeCodeForSession = vi.fn();
vi.mock("@supabase/ssr", () => ({
  createServerClient: vi.fn(() => ({ auth: { exchangeCodeForSession } })),
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({ getAll: () => [], set: vi.fn() }),
}));

import { GET } from "./route";

const call = async (qs: string) => {
  const res = await GET(new NextRequest(`http://app.test/auth/callback${qs}`));
  return new URL(res.headers.get("location")!);
};

describe("magic-link callback", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "http://supabase.test");
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "anon");
    exchangeCodeForSession.mockReset();
  });
  afterEach(() => vi.unstubAllEnvs());

  it("exchanges the code and continues to next", async () => {
    exchangeCodeForSession.mockResolvedValue({ error: null });
    const loc = await call("?code=abc&next=%2Fcases");
    expect(exchangeCodeForSession).toHaveBeenCalledWith("abc");
    expect(loc.origin + loc.pathname).toBe("http://app.test/cases");
  });

  it("never redirects off-site", async () => {
    exchangeCodeForSession.mockResolvedValue({ error: null });
    const loc = await call("?code=abc&next=%2F%2Fevil.example");
    expect(loc.origin + loc.pathname).toBe("http://app.test/upload");
  });

  it("sends a bad or used link back to /login", async () => {
    exchangeCodeForSession.mockResolvedValue({ error: new Error("invalid") });
    const loc = await call("?code=bad");
    expect(loc.pathname).toBe("/login");
    expect(loc.searchParams.get("reason")).toBe("link");
  });

  it("handles a missing code", async () => {
    const loc = await call("");
    expect(loc.pathname).toBe("/login");
    expect(exchangeCodeForSession).not.toHaveBeenCalled();
  });
});
