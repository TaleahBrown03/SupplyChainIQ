import { useMemo } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { ClipboardCheck, ClipboardList, ClipboardX, DollarSign } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { ErrorCard, Loading } from "@/components/QueryState";
import { StatusBadge } from "@/components/StatusBadge";
import { poLevel } from "@/lib/status";
import { Card, CardContent } from "@/components/ui/card";
import { usePurchaseOrders, type PurchaseOrder } from "@/lib/api";
import { date, money, moneyShort } from "@/lib/format";

export function PurchaseOrdersPage() {
  const { data, error, isLoading } = usePurchaseOrders();

  const columns = useMemo<ColumnDef<PurchaseOrder>[]>(() => [
    { accessorKey: "po_number", header: "PO", cell: ({ getValue }) => <span className="font-medium text-navy-900">{getValue<string>()}</span> },
    { accessorKey: "po_status", header: "Status", cell: ({ row }) => <StatusBadge level={poLevel(row.original)}>{row.original.po_status}</StatusBadge> },
    { accessorKey: "description", header: "Material", cell: ({ row }) => (
      <div className="min-w-[180px]"><div>{row.original.description}</div><div className="text-xs text-muted-foreground">{row.original.material_id}</div></div>) },
    { accessorKey: "supplier", header: "Supplier" },
    { accessorKey: "order_date", header: "Ordered", cell: ({ getValue }) => date(getValue<string>()) },
    { accessorKey: "promised_date", header: "Promised", cell: ({ getValue }) => date(getValue<string>()) },
    { accessorKey: "received_date", header: "Received", cell: ({ getValue }) => date(getValue<string>()) },
    { accessorKey: "need_by_date", header: "Need by", cell: ({ getValue }) => date(getValue<string>()) },
    { accessorKey: "po_amount", header: "Amount", meta: { align: "right" }, cell: ({ getValue }) => money(getValue<number>()) },
  ], []);

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorCard error={error} />;
  const open = data.filter((p) => p.state === "Open");
  const pastPromise = open.filter((p) => !p.on_time).length;
  const receivedLate = data.filter((p) => p.state === "Received" && !p.on_time).length;

  return (
    <>
      <PageHeader title="Purchase orders" description="Open and received POs, checked against the date each supplier promised." />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Committed on POs" value={moneyShort(data.reduce((s, p) => s + p.po_amount, 0))} icon={DollarSign} />
        <KpiCard label="Open POs" value={open.length} icon={ClipboardList} />
        <KpiCard label="Open and past promise" value={pastPromise} icon={ClipboardX} tone={pastPromise ? "critical" : "ok"} />
        <KpiCard label="Received late" value={receivedLate} icon={ClipboardCheck} tone={receivedLate ? "warning" : "ok"} />
      </div>
      <Card>
        <CardContent className="pt-5">
          <DataTable columns={columns} data={data} searchPlaceholder="Search POs, suppliers, materials…" getRowId={(r) => r.po_number}
            rowClassName={(r) => (r.state === "Open" && !r.on_time ? "bg-red-50/50" : undefined)} />
        </CardContent>
      </Card>
    </>
  );
}
