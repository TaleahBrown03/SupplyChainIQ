import { Badge } from "@/components/ui/badge";
import type { Level } from "@/lib/api";
import { cn } from "@/lib/utils";

const DOT: Record<Level, string> = {
  critical: "bg-red-600", warning: "bg-amber-500", ok: "bg-emerald-600", done: "bg-slate-400",
};

/** A colored pill with a status dot, e.g. "Past order-by date". */
export function StatusBadge({ level, children, className }: { level: Level; children: React.ReactNode; className?: string }) {
  return (
    <Badge variant={level} className={className}>
      <span className={cn("h-1.5 w-1.5 rounded-full", DOT[level])} />
      {children}
    </Badge>
  );
}

/** Map a PO status string to a level. */
export function poLevel(po: { state: string; on_time: boolean }): Level {
  if (po.state === "Received") return po.on_time ? "done" : "warning";
  return po.on_time ? "ok" : "critical";
}
