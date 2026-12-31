"use client";

import "@xyflow/react/dist/style.css";

import { useMemo } from "react";
import { useRouter } from "next/navigation";
import { Background, Controls, Handle, type Node, type NodeProps, Position, ReactFlow } from "@xyflow/react";

import type { GraphEdge, GraphNode } from "@/lib/api-types";
import { CLASSIFICATIONS } from "@/lib/fraud";
import { type Placed, visibleEdges } from "@/lib/network";
import { cn } from "@/lib/utils";

type Data = { node: GraphNode };
type FlowNode = Node<Data>;

// Edges meet at the node's centre: one hidden handle each way.
const CENTRE = { top: "50%", left: "50%", transform: "translate(-50%, -50%)", opacity: 0, pointerEvents: "none" } as const;

function Handles() {
  return (
    <>
      <Handle type="target" position={Position.Top} style={CENTRE} isConnectable={false} />
      <Handle type="source" position={Position.Top} style={CENTRE} isConnectable={false} />
    </>
  );
}

// Opaque fills: the edges run to each node's centre and must not show through its text.
const TONE: Record<string, string> = {
  HIGH_RISK: "border-app-danger bg-[color-mix(in_srgb,var(--color-app-danger)_20%,var(--color-app-bg))]",
  REVIEW_REQUIRED: "border-amber-300 bg-[color-mix(in_srgb,var(--color-amber-400)_20%,var(--color-app-bg))]",
  VERIFIED: "border-app-success bg-[color-mix(in_srgb,var(--color-app-success)_15%,var(--color-app-bg))]",
};

function EmployeeNode({ data }: NodeProps<FlowNode>) {
  const n = data.node;
  const cls = n.classification ? CLASSIFICATIONS[n.classification].label : "Not scored";
  return (
    <div
      className={cn(
        "cursor-pointer rounded-lg border px-2 py-1 text-center text-xs text-white shadow",
        TONE[n.classification ?? ""] ?? "border-white/20 bg-app-sidebar",
      )}
      title={`${n.label}: ${cls}${n.fraud_score === null ? "" : `, score ${n.fraud_score}`}. Open the case.`}
    >
      <Handles />
      <div className="font-medium">{n.label}</div>
      <div className="text-[10px] text-app-muted">{n.fraud_score === null ? cls : `${cls} · ${n.fraud_score}`}</div>
    </div>
  );
}

function LinkNode({ data }: NodeProps<FlowNode>) {
  const n = data.node;
  const account = n.kind === "account";
  return (
    <div
      className={cn(
        "rounded-full border px-3 py-1.5 text-center text-xs text-white",
        account ? "border-app-accent bg-[color-mix(in_srgb,var(--color-app-accent)_15%,var(--color-app-bg))]" : "border-dashed border-fuchsia-300 bg-[color-mix(in_srgb,var(--color-fuchsia-400)_10%,var(--color-app-bg))]",
      )}
      title={account ? `Account ${n.label}${n.bank ? ` at ${n.bank}` : ""}, ${n.holders} records` : `${n.label}, ${n.holders} records`}
    >
      <Handles />
      <div className={cn("font-medium", account && "font-mono")}>{n.label}</div>
      <div className="text-[10px] text-app-muted">
        {account && n.bank ? `${n.bank} · ` : ""}
        {n.holders} records
      </div>
    </div>
  );
}

const NODE_TYPES = { employee: EmployeeNode, account: LinkNode, biometric: LinkNode };

/**
 * The network as a picture (FR-025). Read-only: nothing can be moved or connected.
 * Clicking an employee opens their case. The group list beside it carries the same
 * information for keyboard and screen-reader users.
 */
export function NetworkGraphCanvas({ placed, edges }: { placed: Placed[]; edges: GraphEdge[] }) {
  const router = useRouter();
  const nodes = useMemo<FlowNode[]>(
    () =>
      placed.map(({ node, x, y }) => ({
        id: node.id,
        type: node.kind,
        position: { x, y },
        origin: [0.5, 0.5],
        data: { node },
        draggable: false,
        connectable: false,
        selectable: node.kind === "employee",
      })),
    [placed],
  );
  const flowEdges = useMemo(
    () =>
      visibleEdges(edges, placed).map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        type: "straight",
        style: e.kind === "biometric" ? { strokeDasharray: "4 4", stroke: "#f0abfc" } : { stroke: "#60a5fa" },
      })),
    [edges, placed],
  );

  return (
    <div className="h-[380px] overflow-hidden md:h-[560px] rounded-xl border border-app-border bg-app-bg" role="group" aria-label="Network graph. The group list has the same records.">
      <ReactFlow
        nodes={nodes}
        edges={flowEdges}
        nodeTypes={NODE_TYPES}
        nodesDraggable={false}
        nodesConnectable={false}
        edgesFocusable={false}
        fitView
        style={{ background: "transparent" }}
        minZoom={0.1}
        onNodeClick={(_, n) => {
          const id = n.data.node.employee_id;
          if (n.data.node.kind === "employee" && id) router.push(`/case/${encodeURIComponent(id)}`);
        }}
      >
        <Background color="#ffffff14" bgColor="transparent" gap={24} />
        <Controls showInteractive={false} className="pointer-coarse:[&_button]:size-11!" />
      </ReactFlow>
    </div>
  );
}
