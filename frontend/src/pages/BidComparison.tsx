import { useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { Award, CheckCircle2, CircleAlert, Clock, Info, Landmark, PackageSearch, XCircle } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { axisProps, CHART, ChartTooltip } from "@/components/charts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip as HoverTip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useComparison, usePackages, type Comparison, type ComparisonBid, type PriceCheck } from "@/lib/api";
import { date, money, moneyDelta, moneyShort, qty, signedPct } from "@/lib/format";
import { cn } from "@/lib/utils";
import { actionVariant } from "@/lib/status";

const ORDERED = new Set(["Ordered", "Delivered"]);

export function BidComparisonPage() {
  const packages = usePackages();
  const [params, setParams] = useSearchParams();
  const materialId = params.get("material") ?? undefined;

  // Default to the first open material that has bids.
  const allMaterials = useMemo(
    () => (packages.data ?? []).flatMap((p) => p.materials.map((m) => ({ ...m, package: p.package }))),
    [packages.data],
  );
  useEffect(() => {
    if (!materialId && allMaterials.length) {
      const first = allMaterials.find((m) => !ORDERED.has(m.status) && m.bids > 0) ?? allMaterials[0];
      setParams({ material: first.material_id }, { replace: true });
    }
  }, [materialId, allMaterials, setParams]);

  const current = allMaterials.find((m) => m.material_id === materialId);
  const pkg = packages.data?.find((p) => p.package === current?.package);
  const comparison = useComparison(materialId);

  if (packages.isLoading) return <Loading />;
  if (packages.error) return <ErrorCard error={packages.error} />;

  return (
    <>
      <PageHeader
        title="Bid comparison"
        description="Compare supplier bids on the same basis: unit price × quantity, plus freight, plus an allowance for any scope the supplier left out."
      />

      {/* Trade package picker */}
      <div className="mb-4 flex flex-wrap gap-2">
        {packages.data!.map((p) => {
          const open = p.materials.filter((m) => !ORDERED.has(m.status));
          const active = p.package === current?.package;
          return (
            <button
              key={p.package}
              type="button"
              onClick={() => {
                const target = open.find((m) => m.bids > 0) ?? open[0] ?? p.materials[0];
                setParams({ material: target.material_id });
              }}
              className={cn(
                "rounded-md border px-3 py-2 text-left text-sm transition-colors",
                active ? "border-navy-800 bg-navy-900 text-white shadow-sm" : "bg-card hover:border-navy-300 hover:bg-navy-50",
              )}
            >
              <div className="font-medium">{p.package}</div>
              <div className={cn("text-[11px]", active ? "text-navy-200" : "text-muted-foreground")}>
                {open.length ? `${open.length} open` : "All ordered"} · {p.materials.length} item{p.materials.length > 1 ? "s" : ""}
              </div>
            </button>
          );
        })}
      </div>

      {/* Materials in the chosen package */}
      {pkg && pkg.materials.length > 1 && (
        <div className="mb-6 flex flex-wrap gap-2 border-b pb-4">
          {pkg.materials.map((m) => (
            <button
              key={m.material_id}
              type="button"
              onClick={() => setParams({ material: m.material_id })}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                m.material_id === materialId ? "border-navy-700 bg-navy-50 text-navy-900" : "bg-card text-muted-foreground hover:text-foreground",
              )}
            >
              {m.material_id} · {m.description}
              {ORDERED.has(m.status) && <span className="ml-1 text-muted-foreground">(ordered)</span>}
            </button>
          ))}
        </div>
      )}

      {comparison.error && <ErrorCard error={comparison.error} />}
      {comparison.isLoading && <Skeleton className="h-96" />}
      {comparison.data && <ComparisonView c={comparison.data} />}
    </>
  );
}

function ComparisonView({ c }: { c: Comparison }) {
  const m = c.material;
  const rec = c.bids.find((b) => b.bid_id === c.recommended_bid_id);
  const ordered = ORDERED.has(m.status);
  const noQualified = !ordered && c.bids.length > 0 && !c.bids.some((b) => b.qualified);

  return (
    <div className="space-y-6">
      {/* Material header */}
      <Card>
        <div className="grid gap-4 p-5 md:grid-cols-[1fr_auto]">
          <div>
            <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.package} · {m.material_id}</div>
            <div className="mt-1 text-lg font-semibold text-navy-950">{m.description}</div>
            <div className="mt-2"><Badge variant={actionVariant(c.action)}>{c.action}</Badge></div>
          </div>
          <dl className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm sm:grid-cols-4">
            <Fact label="Quantity" value={`${qty(m.quantity)} ${m.unit}`} />
            <Fact label="Budget" value={money(m.budget)} />
            <Fact label="Needed on site" value={date(m.need_by_date)} />
            <Fact label="Latest safe delivery" value={date(m.latest_safe_delivery)} hint="Need-by date minus the delivery buffer" />
          </dl>
        </div>
      </Card>

      {c.price_check && <PriceCheckPanel pc={c.price_check} c={c} />}

      {c.bids.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 p-10 text-center">
          <PackageSearch className="h-8 w-8 text-navy-300" />
          <div className="font-medium text-navy-900">No bids yet</div>
          <div className="max-w-md text-sm text-muted-foreground">{c.reasons[0]}</div>
        </Card>
      ) : (
        <>
          {/* Recommendation and reasons */}
          {rec && !ordered && (
            <Card className={cn("overflow-hidden", noQualified ? "border-red-200" : "border-navy-200")}>
              <div className={cn("flex flex-wrap items-center gap-4 px-5 py-4", noQualified ? "bg-red-50" : "bg-navy-900 text-white")}>
                {noQualified ? <CircleAlert className="h-6 w-6 text-red-700" /> : <Award className="h-6 w-6 text-navy-200" />}
                <div className="flex-1">
                  <div className={cn("text-xs font-medium uppercase tracking-wider", noQualified ? "text-red-700" : "text-navy-300")}>
                    {noQualified ? "No bid meets the schedule. Fastest option" : "Recommended supplier"}
                  </div>
                  <div className={cn("text-lg font-semibold", noQualified && "text-red-900")}>{rec.supplier}</div>
                </div>
                <div className="text-right">
                  <div className={cn("text-xs", noQualified ? "text-red-700" : "text-navy-300")}>Evaluated total</div>
                  <div className={cn("text-2xl font-semibold tabular", noQualified && "text-red-900")}>{money(rec.leveled_total)}</div>
                </div>
              </div>
              <CardContent className="pt-4">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Why</div>
                <ul className="space-y-1.5 text-sm">
                  {c.reasons.map((r) => (
                    <li key={r} className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-navy-400" />{r}</li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
          {ordered && (
            <Card className="flex items-center gap-3 border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
              <Info className="h-4 w-4" /> {c.reasons[0]}
            </Card>
          )}

          <BidMatrix c={c} />
          <CostBreakdownChart c={c} />
        </>
      )}
    </div>
  );
}

/**
 * Put quotes that would overlap on separate rows: within ~2% of each other in price, or
 * closer than `minGap` (percent of the bar's width) once placed on the scale.
 */
function stackRows(quotes: { id: string; price: number; at: number }[], tolerance = 0.02, minGap = 2.5): Map<string, number> {
  const rows: { price: number; at: number }[][] = [];
  const out = new Map<string, number>();
  for (const q of [...quotes].sort((a, b) => a.price - b.price)) {
    const clear = (row: { price: number; at: number }[]) =>
      row.every((p) => Math.abs(q.price / p.price - 1) > tolerance && Math.abs(q.at - p.at) >= minGap);
    let r = rows.findIndex(clear);
    if (r === -1) { rows.push([]); r = rows.length - 1; }
    rows[r].push(q);
    out.set(q.id, r);
  }
  return out;
}

/** NYSDOT bid prices for the same pay item, with each supplier quote placed on that range. */
function PriceCheckPanel({ pc, c }: { pc: PriceCheck; c: Comparison }) {
  const unit = c.material.unit;
  const ordered = ORDERED.has(c.material.status);
  const bids = c.bids;
  const lo = Math.min(pc.low, ...bids.map((b) => b.unit_price));
  const hi = Math.max(pc.high, ...bids.map((b) => b.unit_price));
  // Log scale: NY prices for one item can span 10x or more.
  const pos = (v: number) => (hi > lo && v > 0 ? ((Math.log(v) - Math.log(lo)) / (Math.log(hi) - Math.log(lo))) * 100 : 50);
  const rowOf = stackRows(bids.map((b) => ({ id: b.bid_id, price: b.unit_price, at: pos(b.unit_price) })));
  // Cents for small unit prices, so $3.79 and $4.00 read alike.
  const price = (v: number | null) => (v === null ? "–" : `${money(v, { cents: v < 100 })}/${unit}`);
  const nRows = Math.max(1, ...[...rowOf.values()].map((r) => r + 1));
  const ROW = 18, TOP = 26;                              // px: row height, space for the median label
  const kind = (b: ComparisonBid) =>
    b.bid_id === c.recommended_bid_id && !ordered ? "recommended" : ordered || b.qualified ? "quote" : "unqualified";
  const DOT = {
    recommended: "bg-navy-900 ring-2 ring-sky-400 ring-offset-2",
    quote: "bg-sky-500 border-2 border-white shadow",
    unqualified: "border-2 border-slate-400 bg-white",
  } as const;
  const why = (b: ComparisonBid) =>
    kind(b) === "recommended" ? "Recommended" : kind(b) === "unqualified" ? (b.bid_valid ? "Misses schedule" : "Expired") : "Quote";

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Landmark className="h-4 w-4 text-navy-400" /> NYSDOT price check</CardTitle>
        <CardDescription>
          NY highway bid prices, July–Oct 2026: every bid on pay item {pc.item_no} across {pc.contracts} contract{pc.contracts === 1 ? "" : "s"} ({pc.bids} bids).
          Bid prices include installation, so treat this as a sense check, not a quote.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <Fact label="NY low" value={price(pc.low)} />
          <Fact label="NY median" value={price(pc.median)} />
          <Fact label="NY high" value={price(pc.high)} />
          <Fact label="Median winning bid" value={price(pc.median_winning)} hint="Median unit price of the low bidder on each contract" />
        </dl>

        <div className="relative mx-3" style={{ height: TOP + nRows * ROW + 8 }}>
          {/* NY range */}
          <div className="absolute h-1.5 rounded-full bg-slate-200" style={{ top: TOP + ROW / 2 - 3, left: `${pos(pc.low)}%`, width: `${pos(pc.high) - pos(pc.low)}%` }} />
          {/* Quotes, stacked when close */}
          {bids.map((b) => (
            <HoverTip key={b.bid_id}>
              <TooltipTrigger asChild>
                <button type="button" aria-label={`${b.supplier}: ${price(b.unit_price)}`}
                  className={cn("absolute z-10 h-3.5 w-3.5 -translate-x-1/2 rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring", DOT[kind(b)])}
                  style={{ left: `${pos(b.unit_price)}%`, top: TOP + (rowOf.get(b.bid_id) ?? 0) * ROW + ROW / 2 - 7 }} />
              </TooltipTrigger>
              <TooltipContent>
                <div className="font-medium">{b.supplier}</div>
                <div>{price(b.unit_price)} · {signedPct(b.unit_price / pc.median - 1)} vs NY median · {why(b)}</div>
              </TooltipContent>
            </HoverTip>
          ))}
          {/* Median: drawn last so it sits above the dots */}
          <div className="pointer-events-none absolute z-20 -translate-x-1/2" style={{ left: `${pos(pc.median)}%`, top: 0 }}>
            <div className="whitespace-nowrap text-center text-[10px] font-semibold uppercase tracking-wide text-navy-900">NY median</div>
            <div className="mx-auto w-[3px] rounded-full bg-navy-950" style={{ height: nRows * ROW + 12 }} />
          </div>
        </div>

        <ul className="space-y-1 text-sm">
          {bids.map((b) => {
            const d = b.unit_price / pc.median - 1;
            return (
              <li key={b.bid_id} className="flex flex-wrap justify-between gap-2">
                <span className="flex items-center gap-2"><span className={cn("h-2.5 w-2.5 rounded-full", DOT[kind(b)], "ring-offset-1")} />{b.supplier}
                  {kind(b) !== "quote" && <span className="text-xs text-muted-foreground">({why(b).toLowerCase()})</span>}</span>
                <span className="tabular">{price(b.unit_price)} <span className={cn("ml-2 text-xs", Math.abs(d) < 0.1 ? "text-muted-foreground" : d > 0 ? "text-red-700" : "text-emerald-700")}>
                  {signedPct(d)} vs NY median</span></span>
              </li>
            );
          })}
        </ul>
        {pc.contracts < 3 && (
          <p className="text-xs text-amber-800">Only {pc.contracts} NY contract{pc.contracts === 1 ? "" : "s"} used this item, so the range is thin.</p>
        )}
        <p className="text-xs text-muted-foreground">
          Grey bar: NY low to high (log scale). Dark line: NY median. Dots: supplier quotes; ringed is recommended, hollow grey is expired or too slow. Hover a dot for details.
        </p>
      </CardContent>
    </Card>
  );
}

function Fact({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div title={hint}>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-medium tabular text-navy-900">{value}</dd>
    </div>
  );
}

function bidStatus(b: ComparisonBid, ordered: boolean) {
  if (ordered) return { label: "Already ordered", icon: Info, cls: "text-slate-500" };
  if (b.qualified) return { label: "Qualified", icon: CheckCircle2, cls: "text-emerald-700" };
  if (!b.bid_valid) return { label: "Bid expired", icon: XCircle, cls: "text-red-700" };
  return { label: "Misses schedule", icon: Clock, cls: "text-red-700" };
}

/** One column per supplier, one row per cost line: the leveling sheet. */
function BidMatrix({ c }: { c: Comparison }) {
  const ordered = ORDERED.has(c.material.status);
  const unit = c.material.unit;
  const minUnit = Math.min(...c.bids.map((b) => b.unit_price));
  const rows: { label: string; hint?: string; render: (b: ComparisonBid) => React.ReactNode; strong?: boolean; section?: boolean }[] = [
    { label: "Unit price", render: (b) => <>{money(b.unit_price, { cents: b.unit_price < 100 })}<span className="text-muted-foreground">/{unit}</span>{b.unit_price === minUnit && c.bids.length > 1 && <Badge variant="info" className="ml-2">Lowest unit price</Badge>}</> },
    { label: "Material cost", hint: `Unit price × ${qty(c.material.quantity)} ${unit}`, render: (b) => money(b.material_cost) },
    { label: "Freight", render: (b) => (b.freight ? money(b.freight) : <span className="text-muted-foreground">Included</span>) },
    { label: "Excluded scope", hint: "What the supplier left out of the bid", render: (b) => (b.exclusions ? <span className="text-amber-800">{b.exclusions}</span> : <span className="text-muted-foreground">None</span>) },
    { label: "Allowance for exclusions", hint: "Estimated cost to cover the excluded scope (the missing cost)", render: (b) => (b.exclusion_allowance ? <span className="text-amber-800">{money(b.exclusion_allowance)}</span> : "–") },
    { label: "Evaluated total", strong: true, render: (b) => money(b.leveled_total) },
    { label: "vs budget", render: (b) => <span className={b.vs_budget > 0 ? "text-red-700" : "text-emerald-700"}>{moneyDelta(b.vs_budget)}</span> },
    { label: "Schedule", section: true, render: () => null },
    { label: "Lead time", render: (b) => `${b.lead_time_weeks} weeks` },
    { label: "Arrives if ordered today", render: (b) => <span className={!b.meets_schedule && !ordered ? "text-red-700" : ""}>{date(b.arrives_if_ordered_today)}</span> },
    { label: "Bid valid until", render: (b) => <span className={!b.bid_valid && !ordered ? "text-red-700" : ""}>{date(b.valid_until)}</span> },
    { label: "Status", render: (b) => { const s = bidStatus(b, ordered); return <span className={cn("inline-flex items-center gap-1 font-medium", s.cls)}><s.icon className="h-3.5 w-3.5" />{s.label}</span>; } },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Supplier bids side by side</CardTitle>
        <CardDescription>Sorted by evaluated total. Amber lines are costs the supplier didn't include.</CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full min-w-[640px] border-separate border-spacing-0 text-sm">
          <thead>
            <tr>
              <th className="w-48" />
              {c.bids.map((b) => {
                const isRec = b.bid_id === c.recommended_bid_id && !ordered;
                return (
                  <th key={b.bid_id} className={cn("rounded-t-md border-x border-t px-4 pb-3 pt-3 text-left align-bottom", isRec ? "border-navy-700 bg-navy-50" : "border-transparent")}>
                    {isRec && <Badge className="mb-1.5">{b.qualified ? "Recommended" : "Fastest"}</Badge>}
                    <div className="font-semibold text-navy-900">{b.supplier}</div>
                    <div className="text-xs font-normal text-muted-foreground">{b.bid_id}</div>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={row.label}>
                <td className={cn("py-2.5 pr-4 text-muted-foreground", row.section ? "pt-5 text-xs font-semibold uppercase tracking-wider" : "border-t", row.strong && "font-semibold text-navy-900")} title={row.hint}>
                  {row.label}
                  {row.hint && <Info className="ml-1 inline h-3 w-3 opacity-50" />}
                </td>
                {c.bids.map((b) => {
                  const isRec = b.bid_id === c.recommended_bid_id && !ordered;
                  const last = i === rows.length - 1;
                  return (
                    <td
                      key={b.bid_id}
                      className={cn(
                        "px-4 py-2.5 tabular",
                        !row.section && "border-t",
                        isRec ? "border-x border-navy-700 border-t-border bg-navy-50/60" : "border-x border-x-transparent",
                        isRec && last && "rounded-b-md border-b",
                        row.strong && "text-base font-semibold text-navy-950",
                      )}
                    >
                      {row.render(b)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

function CostBreakdownChart({ c }: { c: Comparison }) {
  const data = c.bids.map((b) => ({
    supplier: b.supplier, "Material": b.material_cost, "Freight": b.freight, "Exclusion allowance": b.exclusion_allowance,
  }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>What makes up each evaluated total</CardTitle>
        <CardDescription>The dashed line is the budget ({money(c.material.budget)}).</CardDescription>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={Math.max(180, data.length * 56 + 60)}>
          <BarChart data={data} layout="vertical" margin={{ top: 20, left: 8, right: 24 }}>
            <CartesianGrid horizontal={false} stroke={CHART.grid} />
            <XAxis type="number" {...axisProps} tickFormatter={(v) => moneyShort(v)} />
            <YAxis type="category" dataKey="supplier" width={170} {...axisProps} />
            <Tooltip cursor={{ fill: "#f1f4f9" }} content={<ChartTooltip format={(v) => money(v)} />} />
            <Legend iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="Material" stackId="a" fill={CHART.navy} barSize={22} />
            <Bar dataKey="Freight" stackId="a" fill={CHART.sky} />
            <Bar dataKey="Exclusion allowance" stackId="a" fill={CHART.amber} radius={[0, 3, 3, 0]} />
            <ReferenceLine x={c.material.budget} stroke={CHART.axis} strokeDasharray="4 4" label={{ value: "Budget", position: "top", fontSize: 11, fill: CHART.axis }} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
