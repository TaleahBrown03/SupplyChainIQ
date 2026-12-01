import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { ColumnDef } from "@tanstack/react-table";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useSchedule, type Level, type ScheduleRow } from "@/lib/api";
import { date } from "@/lib/format";
import { useSettings } from "@/lib/settings";

const FILTERS: { key: Level | "all"; label: string }[] = [
  { key: "all", label: "All" }, { key: "critical", label: "Late" }, { key: "warning", label: "At risk" },
  { key: "ok", label: "On track" }, { key: "done", label: "Delivered" },
];
const LEVEL_ORDER: Record<Level, number> = { critical: 0, warning: 1, ok: 2, done: 3 };

export function SchedulePage() {
  const { data, error, isLoading } = useSchedule();
  const { settings } = useSettings();
  const [filter, setFilter] = useState<Level | "all">("all");
  const navigate = useNavigate();

  const columns = useMemo<ColumnDef<ScheduleRow>[]>(() => [
    { accessorKey: "risk", header: "Status", sortingFn: (a, b) => LEVEL_ORDER[a.original.level] - LEVEL_ORDER[b.original.level],
      cell: ({ row }) => <StatusBadge level={row.original.level}>{row.original.risk}</StatusBadge> },
    { accessorKey: "description", header: "Material", cell: ({ row }) => (
      <div className="min-w-[200px]"><div className="font-medium text-navy-900">{row.original.description}</div>
        <div className="text-xs text-muted-foreground">{row.original.material_id} · {row.original.package}</div></div>) },
    { accessorKey: "status", header: "Procurement status" },
    { accessorKey: "need_by_date", header: "Need by", cell: ({ getValue }) => date(getValue<string>()) },
    { accessorKey: "lead_time_weeks", header: "Lead time", meta: { align: "right" }, cell: ({ getValue }) => { const v = getValue<number | null>(); return v === null ? "–" : `${v} wk`; } },
    { accessorKey: "order_by_date", header: "Order by", cell: ({ row }) => (
      <span className={row.original.level === "critical" && row.original.order_by_date ? "font-medium text-red-700" : ""}>{date(row.original.order_by_date)}</span>) },
    { accessorKey: "days_to_order_by", header: "Days left", meta: { align: "right" }, cell: ({ getValue }) => {
      const v = getValue<number | null>();
      if (v === null) return "–";
      return <span className={v < 0 ? "font-medium text-red-700" : v <= settings.warning_days ? "text-amber-700" : ""}>{v}</span>;
    } },
    { accessorKey: "expected_delivery", header: "Expected delivery", cell: ({ getValue }) => date(getValue<string>()) },
  ], [settings.warning_days]);

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorCard error={error} />;
  const counts = data.reduce<Record<string, number>>((acc, r) => ({ ...acc, [r.level]: (acc[r.level] ?? 0) + 1 }), {});
  const rows = filter === "all" ? data : data.filter((r) => r.level === filter);

  return (
    <>
      <PageHeader
        title="Order-by schedule"
        description={`Order-by date = need-by date − supplier lead time − ${settings.buffer_weeks}-week buffer. Ordered materials are checked against the supplier's promised date.`}
      />
      <Card>
        <CardContent className="pt-5">
          <DataTable
            columns={columns}
            data={rows}
            searchPlaceholder="Search materials…"
            getRowId={(r) => r.material_id}
            onRowClick={(r) => navigate(r.status === "Ordered" || r.status === "Delivered" ? "/purchase-orders" : `/bids?material=${r.material_id}`)}
            toolbar={
              <div className="flex flex-wrap gap-1">
                {FILTERS.map((f) => (
                  <Button key={f.key} size="sm" variant={filter === f.key ? "default" : "outline"} onClick={() => setFilter(f.key)}>
                    {f.label}
                    <span className={filter === f.key ? "text-navy-200" : "text-muted-foreground"}>
                      {f.key === "all" ? data.length : counts[f.key] ?? 0}
                    </span>
                  </Button>
                ))}
              </div>
            }
          />
        </CardContent>
      </Card>
    </>
  );
}
