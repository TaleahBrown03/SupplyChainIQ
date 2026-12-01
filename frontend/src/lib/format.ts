const usd0 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const usd2 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const num0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const num2 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });

type N = number | null | undefined;
const missing = (v: N): v is null | undefined => v === null || v === undefined || Number.isNaN(v);

/** $1,234 (or $12.34 for small unit prices). */
export function money(v: N, opts: { cents?: boolean } = {}): string {
  if (missing(v)) return "–";
  const cents = opts.cents ?? (Math.abs(v) < 100 && !Number.isInteger(v));
  return (cents ? usd2 : usd0).format(v);
}

/** $1.23M / $456K / $789 for headline numbers. */
export function moneyShort(v: N): string {
  if (missing(v)) return "–";
  const a = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (a >= 1_000_000) return `${sign}$${(a / 1_000_000).toFixed(2)}M`;
  if (a >= 10_000) return `${sign}$${(a / 1_000).toFixed(0)}K`;
  return usd0.format(v);
}

/** +$1,234 / -$1,234 for differences. */
export function moneyDelta(v: N): string {
  if (missing(v)) return "–";
  return `${v > 0 ? "+" : v < 0 ? "-" : ""}${usd0.format(Math.abs(v))}`;
}

export function pct(v: N, opts: { signed?: boolean; digits?: number } = {}): string {
  if (missing(v)) return "–";
  const digits = opts.digits ?? 1;
  // Values that round to zero print as 0.0%, never -0.0%.
  if (Math.abs(v * 100) < 0.5 * 10 ** -digits) v = 0;
  const s = `${(v * 100).toFixed(digits)}%`;
  return opts.signed && v > 0 ? `+${s}` : s;
}

export function qty(v: N): string {
  if (missing(v)) return "–";
  return Number.isInteger(v) ? num0.format(v) : num2.format(v);
}

/** "2027-06-01" -> "Jun 1, 2027". Dates from the API are plain ISO dates. */
export function date(v: string | null | undefined, opts: { year?: boolean } = {}): string {
  if (!v) return "–";
  const [y, m, d] = v.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", {
    month: "short", day: "numeric", ...(opts.year === false ? {} : { year: "numeric" }),
  }).replace(/ /g, "\u00a0");
}
