import { describe, expect, it } from "vitest";

import { networkGraph } from "@/test/fixtures";

import { clusterRadius, componentSummary, layoutGraph, parseIncludeUnflagged, visibleEdges } from "./network";

describe("layoutGraph", () => {
  it("places every node once", () => {
    const g = networkGraph();
    const placed = layoutGraph(g);
    expect(placed.map((p) => p.node.id).sort()).toEqual(g.nodes.map((n) => n.id).sort());
  });

  it("puts a group's single link node at the centre of its employees", () => {
    const placed = layoutGraph(networkGraph());
    const at = (id: string) => placed.find((p) => p.node.id === id)!;
    const emps = ["emp-e1", "emp-e2", "emp-e3"].map(at);
    const cx = emps.reduce((s, p) => s + p.x, 0) / 3;
    expect(Math.abs(at("acc-1").x - cx)).toBeLessThan(2);
    const r = clusterRadius(3);
    for (const p of emps) expect(Math.round(Math.hypot(p.x - at("acc-1").x, p.y - at("acc-1").y))).toBe(r);
  });

  it("keeps groups apart, left to right in rows of three", () => {
    const g = networkGraph();
    const placed = layoutGraph(g);
    const maxX1 = Math.max(...placed.filter((p) => p.node.component === 1).map((p) => p.x));
    const minX2 = Math.min(...placed.filter((p) => p.node.component === 2).map((p) => p.x));
    expect(minX2).toBeGreaterThan(maxX1);
    const four = {
      components: [1, 2, 3, 4].map((id) => ({ ...g.components[0], id })),
      nodes: [1, 2, 3, 4].map((c) => ({ ...g.nodes[0], id: `n${c}`, component: c })),
    };
    const p4 = layoutGraph(four);
    expect(p4[3].y).toBeGreaterThan(p4[0].y);
  });

  it("grows the ring with the group and is deterministic", () => {
    expect(clusterRadius(2)).toBe(110);
    expect(clusterRadius(40)).toBeGreaterThan(110);
    expect(layoutGraph(networkGraph())).toEqual(layoutGraph(networkGraph()));
  });

  it("handles an empty graph", () => expect(layoutGraph({ components: [], nodes: [] })).toEqual([]));
});

describe("visibleEdges", () => {
  it("drops edges to nodes that are not shown", () => {
    const g = networkGraph();
    const placed = layoutGraph({ ...g, components: [g.components[0]] });
    expect(visibleEdges(g.edges, placed).map((e) => e.component)).toEqual([1, 1, 1]);
  });
});

describe("componentSummary", () => {
  it("describes a group", () => {
    const [a, b] = networkGraph().components;
    expect(componentSummary(a)).toBe("3 records · 1 shared account · 3 flagged (2 high risk)");
    expect(componentSummary(b)).toBe("2 records · 1 shared biometric ID · 1 flagged");
  });
});

describe("parseIncludeUnflagged", () => {
  it.each([
    ["all=1", true],
    ["", false],
    ["all=true", false],
  ])("%s -> %s", (qs, want) => expect(parseIncludeUnflagged(new URLSearchParams(qs))).toBe(want));
});
