import { PageHeader } from "@/components/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const RULES = [
  { title: "Evaluated (leveled) total", body: <>Bids rarely include the same things. A low unit price can hide high freight or excluded scope. Each bid's evaluated total is <code>unit price × quantity + freight + exclusion allowance</code>, where the allowance is the estimated cost to cover anything the supplier left out.</> },
  { title: "Qualified bid", body: <>A bid qualifies when it is still valid on the as-of date and, if ordered that day, would arrive at least the buffer (default 2 weeks) before the need-by date. The recommendation is the lowest evaluated total among qualified bids. If no bid qualifies, the app points to the fastest bid and says the item needs to be expedited or the work resequenced.</> },
  { title: "Why a supplier was recommended", body: <>For each material the backend explains the choice: the margin over the next qualified bid, why any cheaper-looking bid lost (expired, too slow, or freight and exclusions), how much float the delivery leaves, and the position against budget.</> },
  { title: "Order-by date", body: <><code>need-by date − lead time − buffer</code>. Materials past that date are flagged first, then anything due within the warning window (default 14 days).</> },
  { title: "Ordered materials", body: <>Checked against the supplier's promised date: late if the promise has passed and nothing was received, at risk if the promise falls after or inside the buffer before the need-by date.</> },
  { title: "Projected cost", body: <>Per package: committed PO amounts + recommended bid totals for items not yet ordered. Items with no bids yet are carried at budget.</> },
  { title: "DOT bid analysis", body: <>Bidders are sorted by the total of the items listed in each state's file. New York names its bidders and ranks them by total. Oregon doesn't publish names, and its own rank can differ from position by total, so both are shown. An item is flagged when one bid is at least 3× or at most ⅓ of the item's median price and the item is worth at least 0.5% of the low bid.</> },
  { title: "Cost of waiting", body: <>Each package's trailing 12-month PPI change (steel for Metals, ready-mix for Concrete, all construction materials otherwise), applied pro rata to the recommended bid. A planning estimate, not a forecast.</> },
];

export function MethodologyPage() {
  return (
    <>
      <PageHeader title="How it works" description="The rules behind every number. They live in the Python backend (backend/sciq/engine.py), and the tests check each one." />
      <div className="grid gap-4 md:grid-cols-2">
        {RULES.map((r) => (
          <Card key={r.title}>
            <CardHeader><CardTitle>{r.title}</CardTitle></CardHeader>
            <CardContent className="text-sm leading-relaxed text-muted-foreground [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_code]:text-foreground">{r.body}</CardContent>
          </Card>
        ))}
      </div>
    </>
  );
}
