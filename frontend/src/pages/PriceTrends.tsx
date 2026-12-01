import { useMemo, useState } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { TrendingDown, TrendingUp } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { axisProps, CHART, ChartTooltip } from "@/components/charts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Slider } from "@/components/ui/slider";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useEscalation, usePrices, type Escalation } from "@/lib/api";
import { date, money, moneyShort, pct } from "@/lib/format";

const RANGES = [2010, 2015, 2020, 2023];

export function PriceTrendsPage() {
  const [since, setSince] = useState(2020);
  const [delay, setDelay] = useState(3);
  const prices = usePrices(since);
  const esc = useEscalation(delay);

  const columns = useMemo<ColumnDef<Escalation["rows"][number]>[]>(() => [
    { accessorKey: "description", header: "Material", cell: ({ row }) => (
      <div><div className="font-medium text-navy-900">{row.original.description}</div><div className="text-xs text-muted-foreground">{row.original.material_id} · {row.original.package}</div></div>) },
    { accessorKey: "supplier", header: "Recommended supplier" },
    { accessorKey: "leveled_total", header: "Evaluated total", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "ppi_series", header: "Index used", cell: ({ getValue }) => <span className="text-xs">{prices.data?.names[getValue<string>()] ?? getValue<string>()}</span> },
    { accessorKey: "annual_rate", header: "12-mo change", meta: { align: "right" }, cell: ({ getValue }) => pct(getValue<number>(), { signed: true }) },
    { accessorKey: "cost_of_waiting", header: "Cost of waiting", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number | null>(); return <span className={v && v > 0 ? "font-medium text-red-700" : ""}>{money(v)}</span>; } },
  ], [prices.data]);

  if (prices.isLoading) return <Loading />;
  if (prices.error || !prices.data) return <ErrorCard error={prices.error} />;
  const p = prices.data;
  const keys = p.summary.map((s) => s.series);
  const januaries = p.series.map((r) => r.date).filter((d) => d.slice(5, 7) === "01");
  const step = Math.ceil(januaries.length / 12);
  const yearTicks = januaries.filter((_, i) => i % step === 0);

  return (
    <>
      <PageHeader
        title="Material price trends"
        description="U.S. Bureau of Labor Statistics Producer Price Index, via FRED. Index values (1982 = 100) show how fast prices are rising, not dollar prices."
      />
      <div className="mb-6 grid gap-4 md:grid-cols-3">
        {p.summary.map((s, i) => {
          const up = (s.change_12m ?? 0) > 0;
          const Icon = up ? TrendingUp : TrendingDown;
          return (
            <Card key={s.series} className="p-4">
              <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                <span className="h-2 w-2 rounded-sm" style={{ background: CHART.series[i] }} />{s.name}
              </div>
              <div className="mt-2 flex items-baseline gap-2">
                <span className={`text-2xl font-semibold tabular ${up ? "text-red-700" : "text-emerald-700"}`}>{pct(s.change_12m, { signed: true })}</span>
                <span className="text-xs text-muted-foreground">last 12 months</span>
                <Icon className={`ml-auto h-4 w-4 ${up ? "text-red-600" : "text-emerald-600"}`} />
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                3 mo {pct(s.change_3m, { signed: true })} · 3 yr {pct(s.change_36m, { signed: true })} · index {s.latest_index.toFixed(1)} ({date(s.latest_month)})
              </div>
            </Card>
          );
        })}
      </div>

      <Card className="mb-6">
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 space-y-0">
          <div className="space-y-1">
            <CardTitle>Monthly index</CardTitle>
            <CardDescription>Steel is the most volatile; concrete moves slowly.</CardDescription>
          </div>
          <Tabs value={String(since)} onValueChange={(v) => setSince(Number(v))}>
            <TabsList>{RANGES.map((y) => <TabsTrigger key={y} value={String(y)}>Since {y}</TabsTrigger>)}</TabsList>
          </Tabs>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={p.series} margin={{ top: 8, right: 16 }}>
              <CartesianGrid vertical={false} stroke={CHART.grid} />
              <XAxis dataKey="date" {...axisProps} ticks={yearTicks} interval={0} tickFormatter={(d: string) => d.slice(0, 4)} />
              <YAxis {...axisProps} width={44} domain={["auto", "auto"]} />
              <Tooltip content={<ChartTooltip format={(v) => v.toFixed(1)} labelFormat={(l) => date(l)} />} />
              <Legend iconType="plainline" wrapperStyle={{ fontSize: 12 }} />
              {keys.map((k, i) => (
                <Line key={k} type="monotone" dataKey={k} name={p.names[k] ?? k} stroke={CHART.series[i]} strokeWidth={2} dot={false} connectNulls />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Cost of waiting to buy</CardTitle>
          <CardDescription>Each package's last-12-month price change, applied pro rata to its recommended bid. A rough planning estimate, not a forecast.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="flex flex-wrap items-center gap-6">
            <div className="w-full max-w-sm space-y-2">
              <div className="flex justify-between text-sm"><span className="text-muted-foreground">If we wait</span><span className="font-medium">{delay} month{delay > 1 ? "s" : ""}</span></div>
              <Slider min={1} max={12} step={1} value={[delay]} onValueChange={([v]) => setDelay(v)} />
            </div>
            <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3">
              <div className="text-xs text-red-800">Estimated added cost</div>
              <div className="text-2xl font-semibold tabular text-red-800">{esc.data ? moneyShort(esc.data.total) : "–"}</div>
            </div>
          </div>
          {esc.error && <ErrorCard error={esc.error} />}
          {esc.data && <DataTable columns={columns} data={esc.data.rows} initialSorting={[{ id: "cost_of_waiting", desc: true }]} getRowId={(r) => r.material_id} />}
        </CardContent>
      </Card>
    </>
  );
}
