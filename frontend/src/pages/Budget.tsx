import { useMemo } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { axisProps, CHART, ChartTooltip } from "@/components/charts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useBudget, type BudgetRow } from "@/lib/api";
import { money, moneyDelta, moneyShort, pct } from "@/lib/format";

export function BudgetPage() {
  const { data, error, isLoading } = useBudget();

  const columns = useMemo<ColumnDef<BudgetRow>[]>(() => [
    { accessorKey: "package", header: "Package", cell: ({ getValue }) => <span className="font-medium text-navy-900">{getValue<string>()}</span> },
    { accessorKey: "budget", header: "Budget", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "committed", header: "Committed (POs)", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "forecast_open", header: "Forecast (open)", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "projected_cost", header: "Projected", meta: { align: "right" }, cell: ({ getValue }) => <span className="font-medium">{money(getValue<number>())}</span> },
    { accessorKey: "variance", header: "Variance", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number>(); return <span className={v > 0 ? "text-red-700" : v < 0 ? "text-emerald-700" : ""}>{moneyDelta(v)}</span>; } },
    { accessorKey: "variance_pct", header: "Variance %", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number>(); return <span className={v > 0 ? "text-red-700" : v < 0 ? "text-emerald-700" : ""}>{pct(v, { signed: true })}</span>; } },
  ], []);

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorCard error={error} />;
  const sum = (k: keyof BudgetRow) => data.reduce((s, r) => s + (r[k] as number), 0);
  const variance = sum("projected_cost") - sum("budget");
  const chart = [...data].sort((a, b) => b.budget - a.budget).map((r) => ({
    package: r.package, Committed: r.committed, "Forecast (open)": r.forecast_open, Budget: r.budget,
  }));

  return (
    <>
      <PageHeader title="Budget by package" description="Projected cost = committed POs + recommended bids for items not yet ordered. Items with no bids are carried at budget." />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Budget" value={moneyShort(sum("budget"))} />
        <KpiCard label="Committed on POs" value={moneyShort(sum("committed"))} sub={pct(sum("committed") / sum("budget")) + " of budget"} />
        <KpiCard label="Projected cost" value={moneyShort(sum("projected_cost"))} />
        <KpiCard label="Projected variance" value={moneyDelta(variance)} tone={variance > 0 ? "critical" : "ok"} sub={pct(variance / sum("budget"), { signed: true })} />
      </div>
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Budget vs projected cost</CardTitle>
          <CardDescription>Projected cost split into what is already committed and what is still forecast.</CardDescription>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={chart} margin={{ top: 8, right: 8 }} barGap={4}>
              <CartesianGrid vertical={false} stroke={CHART.grid} />
              <XAxis dataKey="package" {...axisProps} />
              <YAxis {...axisProps} tickFormatter={(v) => moneyShort(v)} width={64} />
              <Tooltip cursor={{ fill: "#f1f4f9" }} content={<ChartTooltip format={(v) => money(v)} />} />
              <Legend iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="Budget" fill={CHART.slate} barSize={22} radius={[3, 3, 0, 0]} />
              <Bar dataKey="Committed" stackId="p" fill={CHART.navy} barSize={22} />
              <Bar dataKey="Forecast (open)" stackId="p" fill={CHART.sky} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-5">
          <DataTable columns={columns} data={data} getRowId={(r) => r.package} initialSorting={[{ id: "variance", desc: true }]} />
        </CardContent>
      </Card>
    </>
  );
}
