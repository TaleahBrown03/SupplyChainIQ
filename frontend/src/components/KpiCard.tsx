import type { LucideIcon } from "lucide-react";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

const TONE = {
  neutral: "text-navy-900",
  critical: "text-red-700",
  warning: "text-amber-700",
  ok: "text-emerald-700",
};

export function KpiCard({
  label, value, sub, icon: Icon, tone = "neutral", className,
}: {
  label: string; value: string | number; sub?: React.ReactNode; icon?: LucideIcon;
  tone?: keyof typeof TONE; className?: string;
}) {
  return (
    <Card className={cn("p-4", className)}>
      <div className="flex items-start justify-between gap-2">
        <div className="text-xs font-medium text-muted-foreground">{label}</div>
        {Icon && <Icon className="h-4 w-4 text-navy-300" />}
      </div>
      <div className={cn("mt-2 text-2xl font-semibold tracking-tight tabular", TONE[tone])}>{value}</div>
      {sub && <div className="mt-1 text-xs text-muted-foreground">{sub}</div>}
    </Card>
  );
}
