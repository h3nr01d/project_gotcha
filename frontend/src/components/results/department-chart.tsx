"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { DepartmentBar } from "@/lib/results";

const AXIS = { fill: "rgba(255,255,255,0.62)", fontSize: 12 };

export function DepartmentChart({ data }: { data: DepartmentBar[] }) {
  return (
    <figure className="relative min-w-0 overflow-hidden rounded-xl border border-app-border bg-white/[0.02] p-4">
      <figcaption className="mb-3 text-sm font-medium text-white">Flagged records by department</figcaption>
      <div aria-hidden className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }}>
            <CartesianGrid horizontal={false} stroke="rgba(255,255,255,0.08)" />
            <XAxis type="number" allowDecimals={false} tick={AXIS} stroke="rgba(255,255,255,0.2)" />
            <YAxis type="category" dataKey="department" width={140} tick={AXIS} stroke="rgba(255,255,255,0.2)" />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              contentStyle={{ background: "#0d1426", border: "1px solid rgba(255,255,255,0.12)", borderRadius: 8 }}
              itemStyle={{ color: "#fff" }}
            />
            <Legend
              wrapperStyle={{ fontSize: 12 }}
              formatter={(name) => <span className="text-app-muted">{name}</span>}
            />
            <Bar dataKey="flagged" name="Flagged" stackId="a" fill="#ff5c77" maxBarSize={22} />
            <Bar dataKey="clear" name="Not flagged" stackId="a" fill="rgba(255,255,255,0.18)" maxBarSize={22} radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Flagged records by department</caption>
        <thead>
          <tr>
            <th scope="col">Department</th>
            <th scope="col">Flagged</th>
            <th scope="col">Employees</th>
          </tr>
        </thead>
        <tbody>
          {data.map((d) => (
            <tr key={d.department}>
              <th scope="row">{d.department}</th>
              <td>{d.flagged}</td>
              <td>{d.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
