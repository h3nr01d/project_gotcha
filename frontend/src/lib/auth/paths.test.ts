import { describe, expect, it } from "vitest";

import { DEFAULT_AFTER_LOGIN, hasAuthCookie, isPublicPath, loginPath, safeNextPath } from "./paths";

describe("isPublicPath", () => {
  it.each(["/login", "/auth/callback", "/auth/callback/x"])("%s is public", (p) => {
    expect(isPublicPath(p)).toBe(true);
  });
  it.each(["/", "/upload", "/uploads", "/cases", "/network", "/payouts", "/loginx", "/auth"])(
    "%s needs a session",
    (p) => expect(isPublicPath(p)).toBe(false),
  );
});

describe("safeNextPath", () => {
  it("keeps same-origin paths with query", () => {
    expect(safeNextPath("/cases?status=open")).toBe("/cases?status=open");
  });
  it.each([null, undefined, "", "cases", "//evil.example", "https://evil.example", "/\\evil.example", "/login", "/auth/callback?code=1"])(
    "rejects %s",
    (raw) => expect(safeNextPath(raw)).toBe(DEFAULT_AFTER_LOGIN),
  );
});

describe("loginPath", () => {
  it("omits defaults", () => expect(loginPath("/upload")).toBe("/login"));
  it("carries next and reason", () => {
    expect(loginPath("/cases?x=1", "expired")).toBe("/login?next=%2Fcases%3Fx%3D1&reason=expired");
  });
  it("drops unsafe next", () => expect(loginPath("//evil.example")).toBe("/login"));
});

describe("hasAuthCookie", () => {
  it("detects plain and chunked Supabase cookies", () => {
    expect(hasAuthCookie(["sb-abc-auth-token"])).toBe(true);
    expect(hasAuthCookie(["other", "sb-abc-auth-token.0"])).toBe(true);
  });
  it("ignores unrelated cookies", () => {
    expect(hasAuthCookie(["sb-abc-auth-token-code-verifier", "session"])).toBe(false);
  });
});
