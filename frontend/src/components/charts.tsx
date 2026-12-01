import type { TooltipProps } from "recharts";

/** Chart palette: navy first, then supporting blues and a neutral. */
export const CHART = {
  navy: "#1b2d4d",
  blue: "#3f6097",
  sky: "#93a9cd",
  slate: "#94a3b8",
  grid: "#e5e9f0",
  axis: "#64748b",
  red: "#c0392b",
  amber: "#d4890f",
  green: "#1f8a5b",
  series: ["#1b2d4d", "#3f6097", "#7c9cc9", "#b8c7e0", "#64748b"],
};

export const axisProps = {
  tick: { fill: CHART.axis, fontSize: 11 },
  tickLine: false,
  axisLine: { stroke: CHART.grid },
};

/** Compact tooltip card used by every chart. */
export function ChartTooltip({
  active, payload, label, format = (v: number) => String(v), labelFormat,
}: TooltipProps<number, string> & { format?: (v: number) => string; labelFormat?: (l: string) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border bg-card px-3 py-2 text-xs shadow-md">
      {label !== undefined && <div className="mb-1 font-medium text-navy-900">{labelFormat ? labelFormat(String(label)) : label}</div>}
      {payload.map((p) => (
        <div key={String(p.dataKey)} className="flex items-center gap-2 text-muted-foreground">
          <span className="h-2 w-2 rounded-sm" style={{ background: p.color }} />
          <span>{p.name}</span>
          <span className="ml-auto pl-3 font-medium tabular text-foreground">{p.value === null || p.value === undefined ? "–" : format(Number(p.value))}</span>
        </div>
      ))}
    </div>
  );
}
