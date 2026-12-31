"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { RuleBar } from "@/lib/results";

const AXIS = { fill: "rgba(255,255,255,0.62)", fontSize: 12 };

/** Flags per rule. The visible chart is hidden from screen readers; the table below carries the data. */
export function RuleChart({ data }: { data: RuleBar[] }) {
  return (
    <figure className="relative min-w-0 overflow-hidden rounded-xl border border-app-border bg-white/[0.02] p-4">
      <figcaption className="mb-3 text-sm font-medium text-white">Flags by rule</figcaption>
      <div aria-hidden className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }}>
            <CartesianGrid horizontal={false} stroke="rgba(255,255,255,0.08)" />
            <XAxis type="number" allowDecimals={false} tick={AXIS} stroke="rgba(255,255,255,0.2)" />
            <YAxis type="category" dataKey="label" width={150} tick={AXIS} stroke="rgba(255,255,255,0.2)" />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              contentStyle={{ background: "#0d1426", border: "1px solid rgba(255,255,255,0.12)", borderRadius: 8 }}
              itemStyle={{ color: "#fff" }}
              labelFormatter={(label) => {
                const rule = data.find((d) => d.label === label);
                return rule ? `${rule.id} ${rule.label}` : String(label);
              }}
              formatter={(v) => [Number(v).toLocaleString("en-NG"), "Records"]}
            />
            <Bar dataKey="count" fill="#00d4ff" maxBarSize={22} radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Flags by rule</caption>
        <thead>
          <tr>
            <th scope="col">Rule</th>
            <th scope="col">Records</th>
          </tr>
        </thead>
        <tbody>
          {data.map((d) => (
            <tr key={d.code}>
              <th scope="row">
                {d.id} {d.label}
              </th>
              <td>{d.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
