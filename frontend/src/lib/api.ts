import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSettings, type Settings } from "./settings";

// ---------------------------------------------------------------- types

export type Level = "critical" | "warning" | "ok" | "done";

export interface Kpis {
  materials: number; past_order_by: number; po_past_promise: number; order_soon: number;
  needs_bids: number; late_pos: number; budget: number; projected: number;
}

export interface ScheduleRow {
  material_id: string; package: string; description: string; status: string;
  need_by_date: string; lead_time_weeks: number | null; order_by_date: string | null;
  expected_delivery: string | null; risk: string; days_to_order_by: number | null; level: Level;
}

export interface BudgetRow {
  package: string; budget: number; committed: number; forecast_open: number;
  projected_cost: number; variance: number; variance_pct: number;
}

export interface Recommendation {
  material_id: string; package: string; description: string; need_by_date: string;
  bids: number; qualified_bids: number; supplier: string | null; leveled_total: number | null;
  lead_time_weeks: number | null; vs_budget: number | null; lowest_supplier: string | null;
  lowest_total: number | null; premium_over_lowest: number | null; action: string;
}

export interface Dashboard {
  kpis: Kpis; attention: ScheduleRow[]; budget: BudgetRow[];
  recommendations: Recommendation[]; risk_counts: Partial<Record<Level, number>>;
}

export interface PackageMaterial {
  material_id: string; description: string; status: string; bids: number; action: string;
}
export interface Package { package: string; materials: PackageMaterial[] }

export interface ComparisonBid {
  bid_id: string; supplier: string; unit_price: number; material_cost: number; freight: number;
  exclusions: string; exclusion_allowance: number; leveled_total: number; vs_budget: number;
  lead_time_weeks: number; arrives_if_ordered_today: string; valid_until: string | null;
  bid_valid: boolean; meets_schedule: boolean; qualified: boolean; note: string;
}

export interface Comparison {
  material: {
    material_id: string; package: string; description: string; unit: string; quantity: number;
    status: string; budget: number; need_by_date: string; latest_safe_delivery: string;
    pay_item: string | null;
  };
  bids: ComparisonBid[]; recommended_bid_id: string | null; action: string; reasons: string[];
  price_check: PriceCheck | null;
}

/** NYSDOT bid unit prices for the material's pay item, across all parsed NY contracts. */
export interface PriceCheck {
  item_no: string; item: string; contracts: number; bids: number;
  low: number; median: number; high: number; median_winning: number | null;
  first_bid: string; last_bid: string;
}

export interface PurchaseOrder {
  po_number: string; material_id: string; description: string; supplier: string;
  order_date: string; promised_date: string; received_date: string | null; need_by_date: string;
  po_amount: number; state: "Open" | "Received"; days_late: number; on_time: boolean; po_status: string;
}

export interface SupplierCard {
  supplier: string; bids: number; avg_pct_vs_budget: number | null; avg_lead_weeks: number;
  recommended: number; pos: number; late_pos: number; committed: number; on_time_rate: number | null;
}

export interface SupplierDetail {
  scorecard: SupplierCard;
  bids: {
    bid_id: string; material_id: string; package: string; description: string; unit_price: number;
    leveled_total: number; vs_budget: number; lead_time_weeks: number; valid_until: string | null;
    result: string;
  }[];
  purchase_orders: {
    po_number: string; material_id: string; description: string; promised_date: string;
    received_date: string | null; po_amount: number; po_status: string; on_time: boolean;
  }[];
}

export interface Meta {
  default_as_of: string; default_buffer_weeks: number; default_warning_days: number;
  tables: Record<string, number>; has_odot: boolean; has_ppi: boolean;
  project: ProjectInfo | null; samples: Record<Sample, string>;
}

export interface ProjectInfo { name: string; note: string | null; source: string | null }
export type Sample = "ny" | "building";

export interface OdotContract {
  contract_no: string; bid_date: string; region: number; project_name: string; bid_items: number;
  bidders: number; low_total: number; second_total: number | null; high_total: number;
  rank1_is_lowest_listed: boolean; gap_to_second_pct: number | null; high_over_low_pct: number;
}

export interface OdotHeadline {
  contracts: number; bid_lines: number; first_bid: string; last_bid: string; low_bid_value: number;
  median_bidders: number; median_gap_to_second: number; rank1_mismatch: number;
  contractors: number | null;
}

export interface OdotLine {
  item_no: string; item: string; quantity: number; prices: Record<string, number | null>;
  median_unit_price: number | null; spread_pct: number | null; outlier_bid: boolean;
  low_vs_second: number; low_bidder_amount: number;
}

export interface OdotContractDetail {
  contract: OdotContract; bidders: string[];
  totals: { contract_no: string; bidder: string; vendor_ranking: number; total: number; items: number; position: number; over_low_pct: number }[];
  lines: OdotLine[]; drivers: OdotLine[]; flagged: number;
}

export interface Contractor {
  contractor: string; contracts_bid: number; contracts_won: number; win_rate: number;
  won_value: number; median_over_low_when_lost: number | null;
}

export interface OdotItem { item_no: string; item: string; contracts: number; bids: number; median_unit_price: number }

export interface Benchmark {
  rows: { contract_no: string; bid_date: string; quarter: string; project_name: string; quantity: number;
    lowest: number; median: number; highest: number; bidders: number; low_bidder_price: number | null }[];
  contracts: number; median_winning_price: number | null; lowest: number; highest: number;
}

export interface Prices {
  summary: { series: string; name: string; latest_month: string; latest_index: number;
    change_3m: number | null; change_12m: number | null; change_36m: number | null }[];
  names: Record<string, string>; package_series: Record<string, string>; default_series: string;
  series: ({ date: string } & Record<string, number | null>)[]; first_year: number;
}

export interface Escalation {
  rows: { material_id: string; package: string; description: string; supplier: string;
    leveled_total: number; ppi_series: string; annual_rate: number | null; cost_of_waiting: number | null }[];
  total: number; delay_months: number;
}

// ---------------------------------------------------------------- fetching

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not JSON */ }
    throw new ApiError(detail);
  }
  return res.json() as Promise<T>;
}

function withSettings(path: string, s: Settings, extra: Record<string, string | number | undefined> = {}) {
  const q = new URLSearchParams();
  Object.entries({ ...s, ...extra }).forEach(([k, v]) => v !== undefined && q.set(k, String(v)));
  return `${path}?${q}`;
}

/** Project data depends on the planning settings, so they are part of every query key. */
function useProject<T>(key: string, path: string, extra: Record<string, string | number | undefined> = {}, enabled = true) {
  const { settings } = useSettings();
  return useQuery({
    queryKey: ["project", key, settings, extra],
    queryFn: () => request<T>(withSettings(path, settings, extra)),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export const useMeta = () => useQuery({ queryKey: ["meta"], queryFn: () => request<Meta>("/api/meta") });
export const useDashboard = () => useProject<Dashboard>("dashboard", "/api/dashboard");
export const usePackages = () => useProject<Package[]>("packages", "/api/packages");
export const useComparison = (id: string | undefined) =>
  useProject<Comparison>("comparison", `/api/materials/${encodeURIComponent(id ?? "")}/comparison`, { id }, !!id);
export const useSchedule = () => useProject<ScheduleRow[]>("schedule", "/api/schedule");
export const usePurchaseOrders = () => useProject<PurchaseOrder[]>("pos", "/api/purchase-orders");
export const useBudget = () => useProject<BudgetRow[]>("budget", "/api/budget");
export const useRecommendations = () => useProject<Recommendation[]>("recs", "/api/recommendations");
export const useSuppliers = () => useProject<SupplierCard[]>("suppliers", "/api/suppliers");
export const useSupplier = (name: string | undefined) =>
  useProject<SupplierDetail>("supplier", `/api/suppliers/${encodeURIComponent(name ?? "")}`, { name }, !!name);
export const useEscalation = (delay: number) =>
  useProject<Escalation>("escalation", "/api/prices/escalation", { delay_months: delay });

/** Which state's DOT bids to show. New York names its bidders; Oregon doesn't. */
export type DotState = "NY" | "OR";
const dotPath = (path: string, state: DotState, extra: Record<string, string> = {}) =>
  `${path}?${new URLSearchParams({ ...extra, state })}`;

export const useOdotSummary = (state: DotState) =>
  useQuery({ queryKey: ["odot", state, "summary"], placeholderData: keepPreviousData,
    queryFn: () => request<{ state: DotState; headline: OdotHeadline; contracts: OdotContract[] }>(dotPath("/api/odot/summary", state)) });
export const useOdotContract = (state: DotState, cno: string | undefined) =>
  useQuery({ queryKey: ["odot", state, "contract", cno], enabled: !!cno, placeholderData: keepPreviousData,
    queryFn: () => request<OdotContractDetail>(dotPath(`/api/odot/contracts/${encodeURIComponent(cno!)}`, state)) });
export const useContractors = (state: DotState, enabled = true) =>
  useQuery({ queryKey: ["odot", state, "contractors"], enabled,
    queryFn: () => request<Contractor[]>(dotPath("/api/odot/contractors", state)) });
export const useOdotItems = (state: DotState) =>
  useQuery({ queryKey: ["odot", state, "items"], queryFn: () => request<OdotItem[]>(dotPath("/api/odot/items", state)) });
export const useBenchmark = (state: DotState, item: OdotItem | undefined) =>
  useQuery({ queryKey: ["odot", state, "bench", item?.item_no, item?.item], enabled: !!item, placeholderData: keepPreviousData,
    queryFn: () => request<Benchmark>(dotPath("/api/odot/benchmark", state, { item_no: item!.item_no, item: item!.item })) });
export const usePrices = (sinceYear: number) =>
  useQuery({ queryKey: ["prices", sinceYear], placeholderData: keepPreviousData,
    queryFn: () => request<Prices>(`/api/prices?since_year=${sinceYear}`) });

/** Import or reset project data, then refetch everything that depends on it. */
export function useProjectMutation() {
  const qc = useQueryClient();
  return useMutation({
    /** Files to import, or which sample project to restore. */
    mutationFn: (input: FormData | Sample) =>
      input instanceof FormData
        ? request<{ ok: true; tables: Record<string, number> }>("/api/project/import", { method: "POST", body: input })
        : request<{ ok: true; tables: Record<string, number> }>(`/api/project/reset?sample=${input}`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project"] });
      qc.invalidateQueries({ queryKey: ["meta"] });
    },
  });
}
