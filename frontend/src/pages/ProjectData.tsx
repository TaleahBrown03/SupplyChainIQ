import { useState } from "react";
import { CheckCircle2, Database, RotateCcw, Upload } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard } from "@/components/QueryState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useMeta, useProjectMutation } from "@/lib/api";

const FILES = [
  { key: "materials", label: "materials.csv", cols: "material_id, package, csi_division, description, unit, quantity, budget_unit_cost, need_by_date, status" },
  { key: "bids", label: "bids.csv", cols: "bid_id, material_id, supplier, unit_price, freight, lead_time_weeks, exclusions, exclusion_allowance, valid_until" },
  { key: "purchase_orders", label: "purchase_orders.csv", cols: "po_number, material_id, supplier, order_date, promised_date, received_date, po_amount" },
] as const;

const TABLE_LABELS: Record<string, string> = {
  materials: "Materials", bids: "Bids", purchase_orders: "Purchase orders",
  odot_bid_items: "DOT bid lines", ppi_observations: "PPI observations",
};

export function ProjectDataPage() {
  const meta = useMeta();
  const mutation = useProjectMutation();
  const [files, setFiles] = useState<Partial<Record<string, File>>>({});
  const ready = FILES.every((f) => files[f.key]);

  const submit = () => {
    const form = new FormData();
    FILES.forEach((f) => form.append(f.key, files[f.key]!));
    mutation.mutate(form);
  };

  return (
    <>
      <PageHeader title="Project data" description="The project lives in PostgreSQL. Load your own project from three CSV files, or restore one of the sample projects." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Import your project</CardTitle>
            <CardDescription>All three files are checked before anything is saved. If any check fails, the current data is kept.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {FILES.map((f) => (
              <div key={f.key} className="space-y-1.5">
                <Label htmlFor={f.key} className="text-sm text-foreground">{f.label}</Label>
                <Input id={f.key} type="file" accept=".csv,text/csv" onChange={(e) => setFiles({ ...files, [f.key]: e.target.files?.[0] })} />
                <p className="text-xs text-muted-foreground">Columns: {f.cols}</p>
              </div>
            ))}
            <div className="flex flex-wrap gap-2 pt-2">
              <Button disabled={!ready || mutation.isPending} onClick={submit}><Upload /> Import and replace</Button>
            </div>
            <div className="space-y-2 rounded-md border p-3">
              <div className="text-sm font-medium text-foreground">Restore a sample project</div>
              <div className="flex flex-wrap gap-2">
                {(["ny", "building"] as const).map((s) => (
                  <Button key={s} variant="outline" size="sm" disabled={mutation.isPending} onClick={() => mutation.mutate(s)}>
                    <RotateCcw /> {meta.data?.samples[s] ?? s}
                  </Button>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">
                The New York sample uses the pay items and quantities of NYSDOT contract D265689 with illustrative quotes, dates and POs.
                The building sample is entirely fictional. Currently loaded: <strong className="text-foreground">{meta.data?.project?.name ?? "–"}</strong>.
              </p>
            </div>
            {mutation.isError && <ErrorCard error={mutation.error} />}
            {mutation.isSuccess && (
              <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
                <CheckCircle2 className="h-4 w-4" /> Saved. Every screen now uses the new data.
              </div>
            )}
            <div className="rounded-md bg-muted/60 p-3 text-xs leading-relaxed text-muted-foreground">
              <strong className="text-foreground">Checks:</strong> required columns, readable dates, numbers of zero or more, unique IDs,
              whole-week lead times, bids and POs that point to real materials, every PO has an order and promised date, and
              each Ordered or Delivered material has exactly one PO. Status values: Not bid, Bidding, Awarded, Ordered, Delivered.
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Database className="h-4 w-4 text-navy-400" /> Database</CardTitle>
            <CardDescription>Rows stored in each table.</CardDescription>
          </CardHeader>
          <CardContent>
            {meta.error && <ErrorCard error={meta.error} />}
            <dl className="divide-y text-sm">
              {Object.entries(meta.data?.tables ?? {}).map(([t, n]) => (
                <div key={t} className="flex justify-between py-2">
                  <dt className="text-muted-foreground">{TABLE_LABELS[t] ?? t}</dt>
                  <dd className="font-medium tabular">{n.toLocaleString()}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-3 text-xs text-muted-foreground">DOT bid and PPI data are loaded with <code>python -m sciq.seed</code>.</p>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
