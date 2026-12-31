import type { GraphComponent, GraphEdge, GraphNode, NetworkGraph } from "@/lib/api-types";

/** Positions for one node; the page passes these to React Flow. */
export interface Placed {
  node: GraphNode;
  x: number;
  y: number;
}

const COLUMNS = 3;
const GAP = 160; // clears half a node on each side of neighbouring rings
const MIN_RADIUS = 110;
const SPACING = 128; // arc length per employee on the outer ring
const INNER = 0.35; // link nodes sit on a ring this fraction of the outer radius

function ring(count: number, radius: number, cx: number, cy: number): { x: number; y: number }[] {
  if (count === 1) return [{ x: cx, y: cy }];
  return Array.from({ length: count }, (_, i) => {
    const angle = (2 * Math.PI * i) / count - Math.PI / 2;
    return { x: Math.round(cx + radius * Math.cos(angle)), y: Math.round(cy + radius * Math.sin(angle)) };
  });
}

/** Outer ring radius for a group: grows with its size so employee nodes do not overlap. */
export function clusterRadius(employees: number): number {
  return Math.max(MIN_RADIUS, Math.round((employees * SPACING) / (2 * Math.PI)));
}

/**
 * One cluster per component, laid out in rows of three, largest first (the API's order).
 * Inside a cluster, shared accounts and biometric IDs sit in the middle and the employees
 * who share them sit on a ring around them. Deterministic: same graph, same positions.
 */
export function layoutGraph(graph: Pick<NetworkGraph, "components" | "nodes">): Placed[] {
  const placed: Placed[] = [];
  let y = 0;
  for (let start = 0; start < graph.components.length; start += COLUMNS) {
    const row = graph.components.slice(start, start + COLUMNS);
    const radii = row.map((c) => clusterRadius(c.employees));
    const rowHeight = 2 * Math.max(...radii);
    let x = 0;
    row.forEach((c, i) => {
      const r = radii[i];
      const cx = x + r;
      const cy = y + rowHeight / 2;
      const members = graph.nodes.filter((n) => n.component === c.id);
      const employees = members.filter((n) => n.kind === "employee");
      const links = members.filter((n) => n.kind !== "employee");
      ring(employees.length, r, cx, cy).forEach((p, k) => placed.push({ node: employees[k], ...p }));
      ring(links.length, r * INNER, cx, cy).forEach((p, k) => placed.push({ node: links[k], ...p }));
      x += 2 * r + GAP;
    });
    y += rowHeight + GAP;
  }
  return placed;
}

/** Edges whose both ends are in the placed nodes (defensive: never draw a dangling edge). */
export function visibleEdges(edges: GraphEdge[], placed: Placed[]): GraphEdge[] {
  const ids = new Set(placed.map((p) => p.node.id));
  return edges.filter((e) => ids.has(e.source) && ids.has(e.target));
}

/** "7 records · 1 shared account · 7 flagged (7 high risk)". */
export function componentSummary(c: GraphComponent): string {
  const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
  const links = [
    c.accounts ? plural(c.accounts, "shared account") : "",
    c.biometrics ? plural(c.biometrics, "shared biometric ID") : "",
  ].filter(Boolean);
  const flagged = c.high_risk ? `${c.flagged} flagged (${c.high_risk} high risk)` : `${c.flagged} flagged`;
  return [plural(c.employees, "record"), ...links, flagged].join(" · ");
}

/** `?all=1` shows groups with no flagged record too (Q-027). */
export function parseIncludeUnflagged(search: URLSearchParams): boolean {
  return search.get("all") === "1";
}
