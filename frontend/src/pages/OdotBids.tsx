import { useMemo, useState } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, FileSpreadsheet, Gavel, Landmark, Percent, Users } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { axisProps, CHART, ChartTooltip } from "@/components/charts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  useBenchmark, useContractors, useOdotContract, useOdotItems, useOdotSummary,
  type Benchmark, type Contractor, type DotState, type OdotContract, type OdotLine,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { date, displayName, money, moneyDelta, moneyShort, moneyTick, niceTicks, pct, qty, titleCase } from "@/lib/format";

const STATES: Record<DotState, { label: string; agency: string; describe: (first: string, last: string) => string }> = {
  NY: {
    label: "New York", agency: "NYSDOT",
    describe: (first, last) => `Every bid item from every bidder on New York State DOT highway and bridge lettings (${first} to ${last}), from NYSDOT's published bid tabulations. NYSDOT names its bidders. Item descriptions and units come from NYSDOT's Pay Item Catalog.`,
  },
  OR: {
    label: "Oregon", agency: "ODOT",
    describe: (first, last) => `Every bid item from every ranked bidder on Oregon DOT's 2025 highway and bridge lettings (${first} to ${last}). Bidder names aren't published, so bidders are shown by ODOT's ranking.`,
  },
};

function StateToggle({ value, onChange }: { value: DotState; onChange: (s: DotState) => void }) {
  return (
    <div role="radiogroup" aria-label="State" className="inline-flex rounded-md border bg-card p-0.5 shadow-sm">
      {(Object.keys(STATES) as DotState[]).map((s) => (
        <button key={s} type="button" role="radio" aria-checked={value === s} title={STATES[s].label}
          onClick={() => onChange(s)}
          className={cn("h-8 rounded px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            value === s ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent hover:text-accent-foreground")}>
          {s}
        </button>
      ))}
    </div>
  );
}

/** Five KPI cards: the last one spans the rest of its row at 2 and 3 columns. */
const LAST_KPI = "sm:col-span-2 lg:col-span-2 xl:col-span-1";

export function OdotBidsPage() {
  const [state, setState] = useState<DotState>("NY");
  const { data, error, isLoading } = useOdotSummary(state);
  const toggle = <StateToggle value={state} onChange={setState} />;
  if (isLoading) return <Loading />;
  if (error || !data) return <><PageHeader title="DOT bid results" actions={toggle} /><ErrorCard error={error} /></>;
  const h = data.headline;
  // While the other state loads, the previous state's data stays on screen.
  const shown = data.state;

  return (
    <>
      <PageHeader
        title={`DOT bid results: ${STATES[shown].label}`}
        description={STATES[shown].describe(date(h.first_bid, { year: false }), date(h.last_bid))}
        actions={toggle}
      />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        <KpiCard label="Contracts" value={h.contracts} icon={Landmark} />
        <KpiCard label="Bid lines" value={h.bid_lines.toLocaleString()} icon={FileSpreadsheet} />
        <KpiCard label="Total of low bids" value={moneyShort(h.low_bid_value)} icon={Gavel} />
        <KpiCard label="Median gap, low to 2nd bid" value={pct(h.median_gap_to_second)} icon={Percent} sub={`Median ${h.median_bidders} bidders per contract`} />
        {shown === "OR"
          ? <KpiCard label="Rank 1 isn't lowest total" value={`${h.rank1_mismatch} of ${h.contracts}`} icon={AlertTriangle} tone="warning" sub="ODOT's rank vs listed item totals" className={LAST_KPI} />
          : <KpiCard label="Contractors" value={h.contractors ?? "–"} icon={Users} sub="Named bidders across all contracts" className={LAST_KPI} />}
      </div>
      <Tabs key={shown} defaultValue="contracts">
        <TabsList>
          <TabsTrigger value="contracts">Contract leveling</TabsTrigger>
          <TabsTrigger value="benchmark">Unit price benchmark</TabsTrigger>
          {shown === "NY" && <TabsTrigger value="contractors">Contractors</TabsTrigger>}
        </TabsList>
        <TabsContent value="contracts"><Contracts key={shown} state={shown} contracts={data.contracts} /></TabsContent>
        <TabsContent value="benchmark"><BenchmarkView key={shown} state={shown} /></TabsContent>
        {shown === "NY" && <TabsContent value="contractors"><Contractors state={shown} /></TabsContent>}
      </Tabs>
    </>
  );
}

// ---------------------------------------------------------------- contracts

function Contracts({ state, contracts }: { state: DotState; contracts: OdotContract[] }) {
  const busiest = useMemo(() => [...contracts].sort((a, b) => b.bidders - a.bidders)[0]?.contract_no, [contracts]);
  const [selected, setSelected] = useState<string | undefined>(busiest);

  const columns = useMemo<ColumnDef<OdotContract>[]>(() => [
    { accessorKey: "contract_no", header: "Contract", meta: { className: "whitespace-nowrap px-2" }, cell: ({ row }) => (
      <div><div className="font-medium text-navy-900">{row.original.contract_no}</div>
        <div className="text-xs text-muted-foreground">Region {row.original.region}</div></div>) },
    { accessorKey: "bid_date", header: () => <TwoLine a="Bid" b="date" />, meta: { className: "whitespace-nowrap px-2" }, cell: ({ getValue }) => {
      const v = getValue<string>();
      return <div><div>{date(v, { year: false })}</div><div className="text-xs text-muted-foreground">{v.slice(0, 4)}</div></div>; } },
    { accessorKey: "project_name", header: "Project", meta: { className: "w-full min-w-[240px] px-2" }, cell: ({ getValue }) => {
      const name = titleCase(getValue<string>());
      return <span className="line-clamp-2" title={name}>{name}</span>; } },
    { accessorKey: "bidders", header: "Bidders", meta: { align: "right", className: "whitespace-nowrap px-2" } },
    { accessorKey: "low_total", header: "Low bid", meta: { align: "right", className: "whitespace-nowrap px-2" }, cell: ({ getValue }) =>
      <span title={money(getValue<number>())}>{moneyShort(getValue<number>())}</span> },
    { accessorKey: "gap_to_second_pct", header: () => <TwoLine a="Gap" b="to 2nd" />, meta: { align: "right", className: "whitespace-nowrap px-2" }, cell: ({ getValue }) => {
      const v = getValue<number | null>(); return <span className={v !== null && v < 0.02 ? "font-medium text-amber-700" : ""}>{pct(v)}</span>; } },
    { accessorKey: "high_over_low_pct", header: () => <TwoLine a="High" b="vs low" />, meta: { align: "right", className: "whitespace-nowrap px-2" }, cell: ({ getValue }) => pct(getValue<number>()) },
    // NYSDOT ranks by total, so the rank check only means something for Oregon.
    ...(state === "OR" ? [{ accessorKey: "rank1_is_lowest_listed", header: "Rank 1", meta: { className: "whitespace-nowrap px-2" }, cell: ({ getValue }) =>
      getValue<boolean>() ? <span className="text-xs text-muted-foreground">Lowest</span>
        : <Badge variant="warning" title="ODOT's Rank 1 bidder isn't the lowest total of the listed items">Not lowest</Badge> } as ColumnDef<OdotContract>] : []),
  ], [state]);

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>All contracts</CardTitle>
          <CardDescription>Select a contract to level its bids. Amber gaps are under 2%, close enough that one item could flip the award.</CardDescription>
        </CardHeader>
        <CardContent>
          <DataTable columns={columns} data={contracts} searchPlaceholder="Search contract or project…" pageSize={10}
            getRowId={(r) => r.contract_no} selectedId={selected} onRowClick={(r) => setSelected(r.contract_no)}
            initialSorting={[{ id: "bid_date", desc: false }]} />
        </CardContent>
      </Card>
      {selected && <ContractDetail state={state} contractNo={selected} />}
    </div>
  );
}

function ContractDetail({ state, contractNo }: { state: DotState; contractNo: string }) {
  const { data, error, isLoading } = useOdotContract(state, contractNo);
  if (isLoading || !data) return error ? <ErrorCard error={error} /> : <Skeleton className="h-96" />;
  const c = data.contract;
  const low = data.totals[0];
  const second = data.totals[1];
  const named = state === "NY";
  const lowName = displayName(low.bidder);
  const secondName = second ? displayName(second.bidder) : undefined;
  const chart = data.totals.map((t) => ({ label: `${String(t.position).padStart(2, "0")} · ${displayName(t.bidder)}`, total: t.total, position: t.position }));
  // One-line labels: size the axis to the longest name (about 6.3px a character at 11px), up to a cap.
  const AXIS_MAX = 300, CHAR_PX = 6.3;
  const axisWidth = Math.min(AXIS_MAX, Math.max(...chart.map((d) => d.label.length)) * CHAR_PX + 12);
  const maxChars = Math.floor((axisWidth - 12) / CHAR_PX);
  const ticks = niceTicks(Math.max(...chart.map((d) => d.total)));

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardDescription>Contract {c.contract_no} · bid {date(c.bid_date)} · region {c.region} · {c.bid_items} bid items</CardDescription>
          <CardTitle className="text-base">{titleCase(c.project_name)}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Bidder totals, lowest first</div>
            <ResponsiveContainer width="100%" height={Math.max(160, chart.length * 38 + 30)}>
              <BarChart data={chart} layout="vertical" margin={{ left: 8, right: 24 }}>
                <CartesianGrid horizontal={false} stroke={CHART.grid} />
                <XAxis type="number" {...axisProps} domain={[0, ticks[ticks.length - 1]]} ticks={ticks} tickFormatter={moneyTick} />
                <YAxis type="category" dataKey="label" width={axisWidth} {...axisProps} interval={0}
                  tick={(p: { x: number; y: number; payload: { value: string } }) => <NameTick {...p} maxChars={maxChars} />} />
                <Tooltip cursor={{ fill: "#f1f4f9" }} content={<ChartTooltip format={(v) => money(v)} />} />
                <Bar dataKey="total" name="Total" barSize={20} radius={[0, 3, 3, 0]}>
                  {chart.map((d) => <Cell key={d.label} fill={d.position === 1 ? CHART.navy : CHART.sky} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
            <p className="mt-1 text-xs text-muted-foreground">{named ? "Position by total, then the contractor's name (from NYSDOT's tabulation)." : "Position by total comes first; ODOT's own rank follows the dot."}</p>
          </div>
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Mini label="Low total" value={money(low.total)} sub={lowName} />
              <Mini label="Gap to 2nd" value={pct(c.gap_to_second_pct)} sub={second ? `${moneyDelta(second.total - low.total)} vs ${secondName}` : "Only one bidder"} />
              <Mini label="High vs low" value={pct(c.high_over_low_pct)} />
              <Mini label="Outlier items" value={String(data.flagged)} sub="Bid ≥3× or ≤⅓ of median" tone={data.flagged ? "warning" : undefined} />
            </div>
            {!named && !c.rank1_is_lowest_listed && (
              <div className="flex gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                ODOT's Rank 1 bidder isn't the lowest total of the items in this file. Possible reasons: a rejected or corrected bid, or items not included.
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {data.drivers.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Why {lowName} came in lowest</CardTitle>
            <CardDescription>The five items with the biggest dollar difference against {secondName}. Negative means {lowName} was cheaper.</CardDescription>
          </CardHeader>
          <CardContent>
            <DriversTable lines={data.drivers} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Full leveling sheet</CardTitle>
          <CardDescription>Unit prices by bidder for every item. Highlighted rows have a bid at least 3× above or below the median price; check scope and quantities before award.</CardDescription>
        </CardHeader>
        <CardContent>
          <LevelingSheet lines={data.lines} bidders={data.bidders} />
        </CardContent>
      </Card>
    </div>
  );
}

/** A column header on two short lines, so narrow number columns stay narrow. */
function TwoLine({ a, b }: { a: string; b: string }) {
  return <span className="text-left leading-tight">{a}<br />{b}</span>;
}

/** Y-axis label kept to one line: cut with an ellipsis, full text on hover. */
function NameTick({ x, y, payload, maxChars }: { x: number; y: number; payload: { value: string }; maxChars: number }) {
  const full = payload.value;
  const text = full.length > maxChars ? `${full.slice(0, maxChars - 1).trimEnd()}…` : full;
  return (
    <text x={x} y={y} dy={4} textAnchor="end" fontSize={11} fill={CHART.axis}>
      <title>{full}</title>{text}
    </text>
  );
}

function Mini({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "warning" }) {
  return (
    <div className="rounded-md border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={tone === "warning" ? "text-lg font-semibold tabular text-amber-700" : "text-lg font-semibold tabular text-navy-900"}>{value}</div>
      {sub && <div className="truncate text-xs text-muted-foreground" title={sub}>{sub}</div>}
    </div>
  );
}

function DriversTable({ lines }: { lines: OdotLine[] }) {
  const columns = useMemo<ColumnDef<OdotLine>[]>(() => [
    { accessorKey: "item", header: "Item", cell: ({ row }) => <div><div className="font-medium text-navy-900">{row.original.item}</div>{!row.original.item.startsWith("Item ") && <div className="text-xs text-muted-foreground">{row.original.item_no}</div>}</div> },
    { accessorKey: "quantity", header: "Quantity", meta: { align: "right" }, cell: ({ getValue }) => qty(getValue<number>()) },
    { accessorKey: "low_vs_second", header: "Low vs 2nd", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number>(); return <span className={v < 0 ? "font-medium text-emerald-700" : "font-medium text-red-700"}>{moneyDelta(v)}</span>; } },
    { accessorKey: "low_bidder_amount", header: "Low bidder amount", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
  ], []);
  return <DataTable columns={columns} data={lines} />;
}

function LevelingSheet({ lines, bidders }: { lines: OdotLine[]; bidders: string[] }) {
  const columns = useMemo<ColumnDef<OdotLine>[]>(() => [
    { accessorKey: "item", header: "Item", cell: ({ row }) => (
      <div className="min-w-[220px]"><div className="text-navy-900">{row.original.item}</div>{!row.original.item.startsWith("Item ") && <div className="text-xs text-muted-foreground">{row.original.item_no}</div>}</div>) },
    { accessorKey: "quantity", header: "Qty", meta: { align: "right" }, cell: ({ getValue }) => qty(getValue<number>()) },
    ...bidders.map<ColumnDef<OdotLine>>((b, i) => ({
      // normal-case: table headers are styled upper case, which would undo displayName.
      id: b, header: i === 0 ? `${displayName(b)} (low)` : displayName(b), meta: { align: "right", className: "normal-case tracking-normal" },
      accessorFn: (r) => r.prices[b],
      cell: ({ row }) => {
        const v = row.original.prices[b];
        const m = row.original.median_unit_price;
        const out = v !== null && m ? v / m >= 3 || v / m <= 1 / 3 : false;
        return <span className={out && row.original.outlier_bid ? "rounded bg-amber-100 px-1 font-medium text-amber-900" : ""}>{money(v)}</span>;
      },
    })),
    { accessorKey: "median_unit_price", header: "Median", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "spread_pct", header: "Spread", meta: { align: "right" }, cell: ({ getValue }) => pct(getValue<number>(), { digits: 0 }) },
  ], [bidders]);
  return (
    <DataTable columns={columns} data={lines} searchPlaceholder="Search items…" pageSize={15}
      getRowId={(r) => `${r.item_no}|${r.item}|${r.quantity}|${r.low_bidder_amount}`}
      rowClassName={(r) => (r.outlier_bid ? "bg-amber-50/60" : undefined)}
      toolbar={<span className="text-xs text-muted-foreground">Sorted by the low bidder's amount, largest first.</span>} />
  );
}

// ---------------------------------------------------------------- contractors

function Contractors({ state }: { state: DotState }) {
  const { data, error, isLoading } = useContractors(state);
  const columns = useMemo<ColumnDef<Contractor>[]>(() => [
    { accessorKey: "contractor", header: "Contractor", meta: { className: "w-full min-w-[260px] max-w-0 px-2" }, cell: ({ getValue }) => {
      const name = displayName(getValue<string>());
      return <div className="truncate font-medium text-navy-900" title={name}>{name}</div>; } },
    { accessorKey: "contracts_bid", header: () => <TwoLine a="Contracts" b="bid" />, meta: { align: "right", className: "whitespace-nowrap px-2" } },
    { accessorKey: "contracts_won", header: "Won", meta: { align: "right", className: "whitespace-nowrap px-2" } },
    { accessorKey: "win_rate", header: () => <TwoLine a="Win" b="rate" />, meta: { align: "right", className: "whitespace-nowrap px-2" }, cell: ({ getValue }) => pct(getValue<number>(), { digits: 0 }) },
    { accessorKey: "won_value", header: () => <TwoLine a="Low bids" b="won" />, meta: { align: "right", className: "whitespace-nowrap px-2" }, cell: ({ getValue }) =>
      <span title={money(getValue<number>())}>{moneyShort(getValue<number>())}</span> },
    { accessorKey: "median_over_low_when_lost", header: () => <TwoLine a="Above low" b="when lost" />, meta: { align: "right", className: "whitespace-nowrap px-2" },
      cell: ({ getValue }) => <span title="Median percent above the low bid on contracts they lost">{pct(getValue<number | null>())}</span> },
  ], []);
  if (isLoading) return <Skeleton className="h-96" />;
  if (error || !data) return <ErrorCard error={error} />;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Contractors</CardTitle>
        <CardDescription>
          Every named bidder: how many contracts they bid and won, the total of the low bids they won, and how far above the low bid they usually were when they lost. A dash means they never lost. Small counts: one letting season.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <DataTable columns={columns} data={data} searchPlaceholder="Search contractors…" pageSize={15}
          getRowId={(r) => r.contractor} />
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------- benchmark

function BenchmarkView({ state }: { state: DotState }) {
  const items = useOdotItems(state);
  const [chosen, setKey] = useState<string>();
  const list = useMemo(() => items.data ?? [], [items.data]);
  // Until the user picks one, show a common item (asphalt for Oregon, else the first).
  const key = useMemo(() => {
    if (chosen || !list.length) return chosen;
    const preferred = list.find((i) => i.item_no === "0640-0100000M") ?? list[0];
    return `${preferred.item_no}|${preferred.item}`;
  }, [chosen, list]);
  const item = list.find((i) => `${i.item_no}|${i.item}` === key);
  const bench = useBenchmark(state, item);

  if (items.isLoading) return <Skeleton className="h-96" />;
  if (items.error) return <ErrorCard error={items.error} />;

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="flex flex-wrap items-end gap-4 pt-5">
          <div className="min-w-[280px] flex-1 space-y-1">
            <div className="text-xs font-medium text-muted-foreground">Bid item (used on 8+ contracts)</div>
            <Select value={key} onValueChange={setKey}>
              <SelectTrigger><SelectValue placeholder="Choose an item" /></SelectTrigger>
              <SelectContent className="max-h-80">
                {list.map((i) => (
                  <SelectItem key={`${i.item_no}|${i.item}`} value={`${i.item_no}|${i.item}`}>
                    {i.item.startsWith(`Item ${i.item_no}`) ? i.item : `${i.item_no} · ${i.item}`} <span className="text-muted-foreground">({i.contracts} contracts)</span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {bench.data && (
            <div className="grid flex-[2] grid-cols-3 gap-3">
              <Mini label="Contracts using it" value={String(bench.data.contracts)} />
              <Mini label="Median winning price" value={money(bench.data.median_winning_price)} />
              <Mini label="Range of all bids" value={`${money(bench.data.lowest)} – ${money(bench.data.highest)}`} />
            </div>
          )}
        </CardContent>
      </Card>
      {bench.error && <ErrorCard error={bench.error} />}
      {bench.data && <BenchmarkCharts b={bench.data} />}
    </div>
  );
}

function BenchmarkCharts({ b }: { b: Benchmark }) {
  const toPoint = (r: Benchmark["rows"][number], key: "low_bidder_price" | "median") =>
    ({ t: new Date(r.bid_date).getTime(), price: r[key], project: r.project_name, quantity: r.quantity });
  const winning = b.rows.filter((r) => r.low_bidder_price !== null).map((r) => toPoint(r, "low_bidder_price"));
  const median = b.rows.map((r) => toPoint(r, "median"));
  const columns: ColumnDef<Benchmark["rows"][number]>[] = [
    { accessorKey: "bid_date", header: "Bid date", cell: ({ getValue }) => date(getValue<string>()) },
    { accessorKey: "project_name", header: "Project", cell: ({ getValue }) => {
      const name = titleCase(getValue<string>()); return <span className="line-clamp-1 max-w-[320px]" title={name}>{name}</span>; } },
    { accessorKey: "quantity", header: "Quantity", meta: { align: "right" }, cell: ({ getValue }) => qty(getValue<number>()) },
    { accessorKey: "low_bidder_price", header: "Winning bid", meta: { align: "right" }, cell: ({ getValue }) => <span className="font-medium">{money(getValue<number>())}</span> },
    { accessorKey: "lowest", header: "Lowest", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "median", header: "Median", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "highest", header: "Highest", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
    { accessorKey: "bidders", header: "Bidders", meta: { align: "right" } },
  ];
  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Unit price by bid date</CardTitle>
          <CardDescription>A $0 unit price is a real bid: contractors sometimes move an item's cost into other items, which is worth checking before award.</CardDescription>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={300}>
            <ScatterChart margin={{ top: 8, right: 16, left: 8 }}>
              <CartesianGrid stroke={CHART.grid} />
              <XAxis type="number" dataKey="t" domain={["dataMin", "dataMax"]} scale="time" {...axisProps}
                tickFormatter={(t) => new Date(t).toLocaleDateString("en-US", { month: "short" })} />
              <YAxis type="number" dataKey="price" {...axisProps} tickFormatter={(v) => money(v)} width={72} />
              <Tooltip cursor={{ strokeDasharray: "3 3" }} content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload as ReturnType<typeof toPoint>;
                return (
                  <div className="max-w-xs rounded-md border bg-card px-3 py-2 text-xs shadow-md">
                    <div className="font-medium text-navy-900">{payload[0].name}: {money(p.price)}</div>
                    <div className="text-muted-foreground">{new Date(p.t).toLocaleDateString("en-US", { dateStyle: "medium" })} · qty {qty(p.quantity)}</div>
                    <div className="text-muted-foreground">{titleCase(p.project)}</div>
                  </div>
                );
              }} />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
              <Scatter name="Winning bid" data={winning} fill={CHART.navy} />
              <Scatter name="Median bid" data={median} fill={CHART.sky} />
            </ScatterChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-5">
          <DataTable columns={columns} data={b.rows} pageSize={10} initialSorting={[{ id: "bid_date", desc: false }]} />
        </CardContent>
      </Card>
    </>
  );
}

