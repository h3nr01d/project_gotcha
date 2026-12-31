// @vitest-environment jsdom
import { Suspense } from "react";
import type { ComponentType } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { networkGraph, upload } from "@/test/fixtures";

const replace = vi.fn();
const push = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push }),
  usePathname: () => "/network/up-1",
  useSearchParams: () => new URLSearchParams(search),
}));

// React Flow needs layout APIs jsdom lacks. This stand-in renders each node through the
// real node components and forwards clicks, so the page's own code is what is tested.
type FlowNode = { id: string; type: string; data: unknown };
vi.mock("@xyflow/react", () => ({
  ReactFlow: ({
    nodes,
    edges,
    nodeTypes,
    onNodeClick,
  }: {
    nodes: FlowNode[];
    edges: { id: string }[];
    nodeTypes: Record<string, ComponentType<{ data: unknown }>>;
    onNodeClick: (e: unknown, n: FlowNode) => void;
  }) => (
    <div data-testid="flow" data-edges={edges.length}>
      {nodes.map((n) => {
        const C = nodeTypes[n.type];
        return (
          <div key={n.id} data-testid={`node-${n.id}`} onClick={(e) => onNodeClick(e, n)}>
            <C data={n.data} />
          </div>
        );
      })}
    </div>
  ),
  Background: () => null,
  Controls: () => null,
  Handle: () => null,
  Position: { Top: "top" },
}));

const getNetwork = vi.fn();
const getUpload = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: { getNetwork: (...a: unknown[]) => getNetwork(...a), getUpload: (...a: unknown[]) => getUpload(...a) },
}));

import { ApiError } from "@/lib/api";

import { NETWORK_LIMIT, NetworkView } from "./network-view";

async function renderView() {
  await act(async () => {
    render(
      <Suspense fallback={<p>suspended</p>}>
        <NetworkView params={Promise.resolve({ uploadId: "up-1" })} />
      </Suspense>,
    );
  });
}

beforeEach(() => {
  search = "";
  getNetwork.mockResolvedValue(networkGraph());
  getUpload.mockResolvedValue(upload());
});

afterEach(() => {
  cleanup();
  for (const m of [getNetwork, replace, push]) m.mockReset();
});

describe("NetworkView", () => {
  it("asks for flagged groups by default", async () => {
    await renderView();
    expect(getNetwork).toHaveBeenCalledWith("up-1", { include_unflagged: false, limit: NETWORK_LIMIT });
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
  });

  it("includes unflagged groups from the URL and toggles it", async () => {
    search = "all=1";
    await renderView();
    expect(getNetwork).toHaveBeenCalledWith("up-1", { include_unflagged: true, limit: NETWORK_LIMIT });
    fireEvent.click(screen.getByRole("checkbox"));
    expect(replace).toHaveBeenCalledWith("/network/up-1", { scroll: false });
  });

  it("turning the toggle on writes ?all=1", async () => {
    await renderView();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(replace).toHaveBeenCalledWith("/network/up-1?all=1", { scroll: false });
  });

  it("draws one node per graph node and every edge", async () => {
    await renderView();
    const flow = screen.getByTestId("flow");
    expect(within(flow).getAllByTestId(/^node-/)).toHaveLength(7);
    expect(flow.getAttribute("data-edges")).toBe("5");
    expect(within(screen.getByTestId("node-acc-1")).getByText("******1234")).toBeTruthy();
    expect(within(screen.getByTestId("node-emp-e1")).getByText("High risk · 90")).toBeTruthy();
  });

  it("clicking an employee opens their case; clicking an account does nothing", async () => {
    await renderView();
    fireEvent.click(screen.getByTestId("node-emp-e2"));
    expect(push).toHaveBeenCalledWith("/case/e2");
    fireEvent.click(screen.getByTestId("node-acc-1"));
    expect(push).toHaveBeenCalledTimes(1);
  });

  it("lists each group with links to every case", async () => {
    await renderView();
    const groups = within(screen.getByRole("list", { name: "Linked groups" })).getAllByRole("heading");
    expect(groups.map((h) => h.textContent)).toEqual(["Group 1", "Group 2"]);
    expect(screen.getByText("3 records · 1 shared account · 3 flagged (2 high risk)")).toBeTruthy();
    expect(screen.getByRole("link", { name: "EMP-4" }).getAttribute("href")).toBe("/case/e4");
    expect(screen.getByText("Shared biometric ID: 2 records")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("2 linked groups, largest first.");
  });

  it("says when only the largest groups are shown", async () => {
    getNetwork.mockResolvedValue(networkGraph({ total_components: 120 }));
    await renderView();
    expect(screen.getByRole("status").textContent).toBe("Showing the 2 largest of 120 linked groups.");
  });

  it("never shows a full account number or a biometric value (NFR-003)", async () => {
    await renderView();
    expect(document.body.textContent).not.toMatch(/\d{7,}/);
  });

  it("explains an empty default view and how to see more", async () => {
    getNetwork.mockResolvedValue(networkGraph({ components: [], nodes: [], edges: [], total_components: 0 }));
    await renderView();
    expect(screen.getByText("No linked flagged records")).toBeTruthy();
    expect(screen.queryByTestId("flow")).toBeNull();
  });

  it("explains an empty full view", async () => {
    search = "all=1";
    getNetwork.mockResolvedValue(networkGraph({ include_unflagged: true, components: [], nodes: [], edges: [], total_components: 0 }));
    await renderView();
    expect(screen.getByText("No shared accounts or biometric IDs")).toBeTruthy();
  });

  it("shows the error reference with a retry", async () => {
    getNetwork.mockRejectedValueOnce(new ApiError(500, "Internal server error", "n-1")).mockResolvedValue(networkGraph());
    await renderView();
    expect(screen.getByRole("alert").textContent).toMatch(/reference n-1/);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Try again" })));
    expect(screen.getByTestId("flow")).toBeTruthy();
  });

  it("shows the server's message before the analysis is ready", async () => {
    getNetwork.mockRejectedValue(new ApiError(409, "Network is not available: upload is processing", "n-2"));
    await renderView();
    expect(screen.getByRole("alert").textContent).toMatch(/upload is processing/);
  });

  it("links to the other pages about the upload", async () => {
    await renderView();
    const tabs = within(screen.getByRole("navigation", { name: "This upload" }));
    expect(tabs.getByRole("link", { name: "Results" }).getAttribute("href")).toBe("/results/up-1");
    expect(tabs.getByRole("link", { name: "Cases" }).getAttribute("href")).toBe("/cases/up-1");
    expect(tabs.getByRole("link", { name: "Network" }).getAttribute("aria-current")).toBe("page");
  });
});
