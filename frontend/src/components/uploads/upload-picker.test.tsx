// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { page, upload } from "@/test/fixtures";

const listUploads = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: { listUploads: () => listUploads() },
}));

import { ApiError } from "@/lib/api";

import { UploadPicker } from "./upload-picker";

const renderPicker = () => act(async () => void render(<UploadPicker base="/cases" />));

afterEach(() => {
  cleanup();
  listUploads.mockReset();
});

describe("UploadPicker", () => {
  it("links only to completed uploads", async () => {
    listUploads.mockResolvedValue(page([upload(), upload({ id: "up-2", filename: "running.csv", status: "processing" })]));
    await renderPicker();
    expect(screen.getAllByRole("link").map((l) => l.getAttribute("href"))).toEqual(["/cases/up-1"]);
    expect(screen.queryByText("running.csv")).toBeNull();
  });

  it("says where to start when nothing is analysed yet", async () => {
    listUploads.mockResolvedValue(page([]));
    await renderPicker();
    expect(screen.getByRole("link", { name: "Upload a payroll CSV" }).getAttribute("href")).toBe("/upload");
  });

  it("points to Uploads when there are more than it shows", async () => {
    listUploads.mockResolvedValue(page([upload()], 30));
    await renderPicker();
    expect(screen.getByRole("link", { name: "Uploads" }).getAttribute("href")).toBe("/uploads");
  });

  it("shows the error reference with a retry", async () => {
    listUploads.mockRejectedValue(new ApiError(500, "Internal server error", "p-1"));
    await renderPicker();
    expect(screen.getByRole("alert").textContent).toMatch(/reference p-1/);
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });
});
