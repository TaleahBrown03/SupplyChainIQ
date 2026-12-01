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

/** Signed percent for differences: "+12%", "-3%", "0%". Rounds first, so it never prints "-0%". */
export function signedPct(v: N, digits = 0): string {
  if (missing(v)) return "\u2013";
  const r = Number((v * 100).toFixed(digits));
  const n = r === 0 ? 0 : r;                     // turns -0 into 0
  return `${n > 0 ? "+" : ""}${n.toFixed(digits)}%`;
}

/** Compact money for chart axes: $0, $500K, $2.5M, $10M. */
export function moneyTick(v: number): string {
  const a = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  const trim = (x: number) => String(Number(x.toFixed(2)));
  if (a >= 1_000_000) return `${sign}$${trim(a / 1_000_000)}M`;
  if (a >= 1_000) return `${sign}$${trim(a / 1_000)}K`;
  return `${sign}$${trim(a)}`;
}

/** Evenly spaced round ticks from 0 that cover `max` (steps of 1, 2, 2.5 or 5 \u00d7 10^n). */
export function niceTicks(max: number, target = 4): number[] {
  if (!(max > 0)) return [0];
  const raw = max / target;
  const pow = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? 10 * pow;
  const n = Math.ceil(max / step - 1e-9);
  return Array.from({ length: n + 1 }, (_, i) => i * step);
}

// Words that stay upper case in names and titles.
const UPPER = new Set([
  "LLC", "LLP", "LP", "PC", "PLLC", "DBA", "JV", "USA", "US", "NY", "NYS", "NYC", "NJ", "PA", "CT", "VT", "MA",
  "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII", "DOT", "NYSDOT", "ADA", "PIN", "BIN", "SFY", "CSX",
  "NHPP", "STBG", "SDF", "UHPC", "LED", "HMA", "CIP", "RT", "NB", "SB", "EB", "WB", "ITS", "MPT",
  "NE", "NW", "SE", "SW", "ODOT",
]);
// Business suffixes and street abbreviations in their usual mixed case.
const SUFFIX: Record<string, string> = {
  INC: "Inc", CORP: "Corp", CO: "Co", LTD: "Ltd", BROS: "Bros",
  ST: "St", RD: "Rd", BLVD: "Blvd", LN: "Ln", HWY: "Hwy", DR: "Dr", PKWY: "Pkwy",
};
const SMALL = new Set(["A", "AN", "AND", "AT", "BY", "FOR", "IN", "OF", "ON", "OR", "THE", "TO", "WITH", "OVER"]);

function caseWord(word: string, first: boolean): string {
  const bare = word.replace(/[^A-Z0-9.']/g, "").replace(/\.$/, "");
  if (!bare) return word;                                         // "&", "-"
  if (/^\d+(ST|ND|RD|TH)$/.test(bare)) return word.toLowerCase();  // 17TH -> 17th
  if (/\d/.test(bare)) return word;                               // I-684, 0050.30, 9.5
  if (/^([A-Z]\.)+[A-Z]?$/.test(bare)) return word;               // C.A.C.
  if (bare.length === 1) return word;                             // initials: "H & L", "J FLETCHER"
  if (UPPER.has(bare)) return word;
  if (SUFFIX[bare]) return word.replace(bare, SUFFIX[bare]);
  if (!/[AEIOUY]/.test(bare)) return word;                        // no vowels: an acronym
  if (!first && SMALL.has(bare)) return word.toLowerCase();
  return word.toLowerCase()
    .replace(/(^|[^a-z'])([a-z])/g, (_, p: string, c: string) => p + c.toUpperCase())
    .replace(/\bMc([a-z])/g, (_, c: string) => `Mc${c.toUpperCase()}`)    // McLaughlin
    .replace(/\bO'([a-z])/g, (_, c: string) => `O'${c.toUpperCase()}`);   // O'Rorke
}

/** Title case for ALL-CAPS text from NYSDOT. Text that already has lower case is left alone. */
export function titleCase(text: string | null | undefined): string {
  if (!text) return "";
  if (/[a-z]/.test(text)) return text;
  let first = true;
  return text.split(/(\s+|\/)/).map((part) => {
    if (/^\s*$/.test(part) || part === "/") return part;
    const out = caseWord(part, first);
    first = false;
    return out;
  }).join("");
}

/**
 * A contractor name for display: "H & L CONTRACTING LLC" -> "H & L Contracting LLC",
 * "C.A.C. INDUSTRIES INC" -> "C.A.C. Industries Inc". Oregon's "Rank 1" labels pass through.
 */
export const displayName = titleCase;
