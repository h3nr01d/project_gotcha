// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { saveBlob } from "./download";

afterEach(() => vi.restoreAllMocks());

describe("saveBlob", () => {
  it("clicks a temporary download link and releases the object URL", async () => {
    vi.useFakeTimers();
    const create = vi.fn(() => "blob:fake");
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke });
    const clicked: HTMLAnchorElement[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push(this);
    });

    const blob = new Blob(["x"], { type: "text/csv" });
    saveBlob(blob, "payee-list.csv");

    expect(create).toHaveBeenCalledWith(blob);
    expect(clicked).toHaveLength(1);
    expect(clicked[0].download).toBe("payee-list.csv");
    expect(clicked[0].getAttribute("href")).toBe("blob:fake");
    expect(document.querySelector("a[download]")).toBeNull();
    vi.runAllTimers();
    expect(revoke).toHaveBeenCalledWith("blob:fake");
    vi.useRealTimers();
  });
});
