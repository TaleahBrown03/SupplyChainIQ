import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { ColumnDef } from "@tanstack/react-table";
import { CartesianGrid, Label as AxisLabel, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { StatusBadge } from "@/components/StatusBadge";
import { axisProps, CHART } from "@/components/charts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useSupplier, useSuppliers, type SupplierCard } from "@/lib/api";
import { date, money, moneyDelta, moneyShort, pct } from "@/lib/format";

function resultLevel(result: string) {
  if (result === "Recommended") return "ok" as const;
  if (result === "Qualified" || result === "Already ordered") return "done" as const;
  return "warning" as const;
}

export function SuppliersPage() {
  const { data, error, isLoading } = useSuppliers();
  const [selected, setSelected] = useState<string>();

  const columns = useMemo<ColumnDef<SupplierCard>[]>(() => [
    { accessorKey: "supplier", header: "Supplier", cell: ({ getValue }) => <span className="font-medium text-navy-900">{getValue<string>()}</span> },
    { accessorKey: "bids", header: "Bids", meta: { align: "right" } },
    { accessorKey: "recommended", header: "Recommended", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number>(); return v ? <Badge variant="ok">{v}</Badge> : <span className="text-muted-foreground">0</span>; } },
    { accessorKey: "avg_pct_vs_budget", header: "Avg price vs budget", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number | null>(); return <span className={v && v > 0 ? "text-red-700" : "text-emerald-700"}>{pct(v, { signed: true })}</span>; } },
    { accessorKey: "avg_lead_weeks", header: "Avg lead time", meta: { align: "right" }, cell: ({ getValue }) => `${getValue<number>().toFixed(1)} wk` },
    { accessorKey: "pos", header: "POs", meta: { align: "right" } },
    { accessorKey: "on_time_rate", header: "On-time delivery", cell: ({ row }) => <OnTime card={row.original} /> },
    { accessorKey: "committed", header: "Committed", meta: { align: "right" }, cell: ({ getValue }) => (getValue<number>() ? money(getValue<number>()) : "–") },
  ], []);

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorCard error={error} />;
  const active = selected ?? data[0]?.supplier;
  const points = data.map((s) => ({ ...s, pctx: (s.avg_pct_vs_budget ?? 0) * 100 }));

  return (
    <>
      <PageHeader title="Supplier scorecard" description="Every supplier that bid on the project: how their prices compare with budget, how fast they deliver, and their record on POs. Select a supplier for details." />

      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Price vs speed</CardTitle>
            <CardDescription>Lower-left is cheaper and faster. Bubble size is the number of bids.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <ScatterChart margin={{ top: 8, right: 16, bottom: 16, left: 0 }}>
                <CartesianGrid stroke={CHART.grid} />
                <XAxis type="number" dataKey="pctx" {...axisProps} tickFormatter={(v) => `${v > 0 ? "+" : ""}${v}%`}>
                  <AxisLabel value="Avg price vs budget" position="insideBottom" offset={-10} fontSize={11} fill={CHART.axis} />
                </XAxis>
                <YAxis type="number" dataKey="avg_lead_weeks" {...axisProps} width={44}>
                  <AxisLabel value="Lead (wk)" angle={-90} position="insideLeft" fontSize={11} fill={CHART.axis} />
                </YAxis>
                <ZAxis type="number" dataKey="bids" range={[60, 260]} />
                <ReferenceLine x={0} stroke={CHART.axis} strokeDasharray="3 3" />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} content={({ active: a, payload }) => {
                  if (!a || !payload?.length) return null;
                  const s = payload[0].payload as SupplierCard;
                  return (
                    <div className="rounded-md border bg-card px-3 py-2 text-xs shadow-md">
                      <div className="font-medium text-navy-900">{s.supplier}</div>
                      <div className="text-muted-foreground">{pct(s.avg_pct_vs_budget, { signed: true })} vs budget · {s.avg_lead_weeks.toFixed(1)} wk · {s.bids} bid(s)</div>
                    </div>
                  );
                }} />
                <Scatter data={points} fill={CHART.blue} fillOpacity={0.75} stroke={CHART.navy}
                  onClick={(p: { supplier: string }) => setSelected(p.supplier)} className="cursor-pointer" />
              </ScatterChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <div className="xl:col-span-3">
          {active && <SupplierPanel name={active} />}
        </div>
      </div>

      <Card className="mt-6">
        <CardContent className="pt-5">
          <DataTable columns={columns} data={data} searchPlaceholder="Search suppliers…" getRowId={(r) => r.supplier}
            selectedId={active} onRowClick={(r) => setSelected(r.supplier)} />
        </CardContent>
      </Card>
    </>
  );
}

function OnTime({ card }: { card: SupplierCard }) {
  if (card.on_time_rate === null) return <span className="text-muted-foreground">No POs</span>;
  const v = card.on_time_rate;
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-muted">
        <div className={v >= 0.999 ? "h-full bg-emerald-600" : v >= 0.5 ? "h-full bg-amber-500" : "h-full bg-red-600"} style={{ width: `${v * 100}%` }} />
      </div>
      <span className="text-xs tabular">{pct(v, { digits: 0 })}</span>
    </div>
  );
}

function SupplierPanel({ name }: { name: string }) {
  const { data, isLoading, error } = useSupplier(name);
  if (isLoading) return <Skeleton className="h-full min-h-[300px]" />;
  if (error || !data) return <ErrorCard error={error} />;
  const s = data.scorecard;
  return (
    <Card className="h-full">
      <CardHeader className="flex-row items-start justify-between space-y-0">
        <div>
          <CardTitle className="text-base">{s.supplier}</CardTitle>
          <CardDescription>{s.bids} bid{s.bids === 1 ? "" : "s"} · {s.recommended} recommended · {s.pos} PO{s.pos === 1 ? "" : "s"}</CardDescription>
        </div>
        {s.committed > 0 && <div className="text-right"><div className="text-xs text-muted-foreground">Committed</div><div className="font-semibold tabular">{moneyShort(s.committed)}</div></div>}
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Bids</div>
          <div className="divide-y rounded-md border">
            {data.bids.map((b) => (
              <Link key={b.bid_id} to={`/bids?material=${b.material_id}`} className="flex flex-wrap items-center gap-3 px-3 py-2 text-sm hover:bg-muted/40">
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium text-navy-900">{b.description}</div>
                  <div className="text-xs text-muted-foreground">{b.package} · {b.lead_time_weeks} wk lead · valid to {date(b.valid_until)}</div>
                </div>
                <div className="text-right tabular">
                  <div>{money(b.leveled_total)}</div>
                  <div className={b.vs_budget > 0 ? "text-xs text-red-700" : "text-xs text-emerald-700"}>{moneyDelta(b.vs_budget)}</div>
                </div>
                <StatusBadge level={resultLevel(b.result)} className="max-w-[220px] whitespace-normal">{b.result}</StatusBadge>
              </Link>
            ))}
          </div>
        </div>
        {data.purchase_orders.length > 0 && (
          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Purchase orders</div>
            <div className="divide-y rounded-md border">
              {data.purchase_orders.map((p) => (
                <div key={p.po_number} className="flex flex-wrap items-center gap-3 px-3 py-2 text-sm">
                  <div className="min-w-0 flex-1">
                    <div className="font-medium text-navy-900">{p.po_number} · {p.description}</div>
                    <div className="text-xs text-muted-foreground">Promised {date(p.promised_date)}{p.received_date && ` · received ${date(p.received_date)}`}</div>
                  </div>
                  <div className="tabular">{money(p.po_amount)}</div>
                  <StatusBadge level={p.on_time ? (p.received_date ? "done" : "ok") : p.received_date ? "warning" : "critical"}>{p.po_status}</StatusBadge>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
