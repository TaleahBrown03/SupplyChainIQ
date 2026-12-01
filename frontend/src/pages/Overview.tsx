import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { ColumnDef } from "@tanstack/react-table";
import { AlertOctagon, ArrowRight, Boxes, CalendarClock, ClipboardX, Info, Wallet } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { StatusBadge } from "@/components/StatusBadge";
import { axisProps, CHART, ChartTooltip } from "@/components/charts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDashboard, useMeta, type Recommendation } from "@/lib/api";
import { date, money, moneyDelta, moneyShort } from "@/lib/format";
import { useSettings } from "@/lib/settings";
import { actionVariant } from "@/lib/status";

export function OverviewPage() {
  const { data, error, isLoading } = useDashboard();
  const project = useMeta().data?.project;
  const { settings } = useSettings();
  const navigate = useNavigate();

  const columns = useMemo<ColumnDef<Recommendation>[]>(() => [
    { accessorKey: "material_id", header: "ID", meta: { className: "w-16 text-muted-foreground" } },
    { accessorKey: "description", header: "Material", cell: ({ row }) => (
      <div><div className="font-medium text-navy-900">{row.original.description}</div>
        <div className="text-xs text-muted-foreground">{row.original.package}</div></div>) },
    { accessorKey: "action", header: "Action", cell: ({ getValue }) => (
      <Badge variant={actionVariant(getValue<string>())} className="whitespace-normal">{getValue<string>()}</Badge>) },
    { accessorKey: "supplier", header: "Supplier", cell: ({ getValue }) => getValue<string>() ?? "–" },
    { accessorKey: "leveled_total", header: "Evaluated total", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "vs_budget", header: "vs budget", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number | null>();
      return <span className={v && v > 0 ? "text-red-700" : "text-emerald-700"}>{moneyDelta(v)}</span>;
    } },
    { accessorKey: "premium_over_lowest", header: "Premium over lowest", meta: { align: "right" },
      cell: ({ getValue }) => { const v = getValue<number | null>(); return v ? moneyDelta(v) : "–"; } },
  ], []);

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorCard error={error} />;
  const k = data.kpis;
  const over = k.projected - k.budget;
  const budgetChart = [...data.budget].sort((a, b) => b.variance - a.variance);

  return (
    <>
      <PageHeader
        title="Procurement overview"
        description={`Where the project stands on ${date(settings.as_of)}: what has to be bought, what is late, and how cost compares with budget.`}
      />

      {project?.note && (
        <div role="note" className="mb-6 flex gap-2 rounded-md border border-sky-200 bg-sky-50 p-3 text-sm text-sky-950">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <div><span className="font-medium">{project.note}</span>{project.source && <span className="text-sky-800"> Source: {project.source}.</span>}</div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        <KpiCard label="Materials tracked" value={k.materials} icon={Boxes} sub={`${k.needs_bids} still need bids`} />
        <KpiCard label="Past order-by date" value={k.past_order_by} icon={AlertOctagon} tone={k.past_order_by ? "critical" : "ok"} sub="Order now or resequence" />
        <KpiCard label="Order within warning window" value={k.order_soon} icon={CalendarClock} tone={k.order_soon ? "warning" : "ok"} sub={`Next ${settings.warning_days} days`} />
        <KpiCard label="POs past promised date" value={k.po_past_promise} icon={ClipboardX} tone={k.po_past_promise ? "critical" : "ok"} sub="Open and not received" />
        <KpiCard label="Projected cost" value={moneyShort(k.projected)} icon={Wallet} tone={over > 0 ? "critical" : "ok"} className="sm:col-span-2 lg:col-span-2 xl:col-span-1"
          sub={<span><span className={over > 0 ? "text-red-700" : "text-emerald-700"}>{moneyDelta(over)}</span> vs {moneyShort(k.budget)} budget</span>} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader>
            <CardTitle>Needs attention</CardTitle>
            <CardDescription>Late or at-risk materials, most urgent first.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.attention.length === 0 && <div className="rounded-md bg-emerald-50 p-4 text-sm text-emerald-800">Nothing urgent with these settings.</div>}
            {data.attention.map((r) => (
              <div key={r.material_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border p-3">
                <StatusBadge level={r.level}>{r.risk}</StatusBadge>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-navy-900">{r.material_id} · {r.description}</div>
                  <div className="text-xs text-muted-foreground">
                    {r.package} · needed on site {date(r.need_by_date)}
                    {r.order_by_date && <> · order by <span className={r.level === "critical" ? "font-medium text-red-700" : ""}>{date(r.order_by_date)}</span></>}
                    {r.days_to_order_by !== null && r.days_to_order_by < 0 && <> ({-r.days_to_order_by} days ago)</>}
                  </div>
                </div>
                {r.status !== "Ordered" && r.status !== "Delivered" ? (
                  <Link to={`/bids?material=${r.material_id}`} className="inline-flex items-center gap-1 text-xs font-medium text-navy-600 hover:text-navy-900">
                    Compare bids <ArrowRight className="h-3 w-3" />
                  </Link>
                ) : (
                  <Link to="/purchase-orders" className="inline-flex items-center gap-1 text-xs font-medium text-navy-600 hover:text-navy-900">
                    View PO <ArrowRight className="h-3 w-3" />
                  </Link>
                )}
              </div>
            ))}
          </CardContent>
        </Card>

        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Projected variance by package</CardTitle>
            <CardDescription>Committed POs + recommended bids, minus budget.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={Math.max(220, budgetChart.length * 34)}>
              <BarChart data={budgetChart} layout="vertical" margin={{ left: 8, right: 16 }}>
                <CartesianGrid horizontal={false} stroke={CHART.grid} />
                <XAxis type="number" {...axisProps} tickFormatter={(v) => moneyShort(v)} />
                <YAxis type="category" dataKey="package" width={86} {...axisProps} />
                <ReferenceLine x={0} stroke={CHART.axis} />
                <Tooltip cursor={{ fill: "#f1f4f9" }} content={<ChartTooltip format={(v) => moneyDelta(v)} />} />
                <Bar dataKey="variance" name="Variance" radius={[0, 3, 3, 0]} barSize={18}>
                  {budgetChart.map((b) => <Cell key={b.package} fill={b.variance > 0 ? CHART.red : CHART.blue} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Purchase recommendations</CardTitle>
          <CardDescription>One action per material that still needs a purchase decision. Click a row to compare its bids.</CardDescription>
        </CardHeader>
        <CardContent>
          <DataTable columns={columns} data={data.recommendations} getRowId={(r) => r.material_id}
            onRowClick={(r) => navigate(`/bids?material=${r.material_id}`)} />
        </CardContent>
      </Card>
    </>
  );
}
