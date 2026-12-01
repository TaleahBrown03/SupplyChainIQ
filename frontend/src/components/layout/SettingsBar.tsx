import { RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useMeta } from "@/lib/api";
import { DEFAULT_SETTINGS, useSettings } from "@/lib/settings";

/** The planning settings (formerly the Streamlit sidebar), shared by every project screen. */
export function SettingsBar() {
  const { settings, setSettings } = useSettings();
  const meta = useMeta();
  const changed = JSON.stringify(settings) !== JSON.stringify(DEFAULT_SETTINGS);
  return (
    <header className="sticky top-0 z-20 border-b bg-card/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1400px] flex-wrap items-end gap-4 px-4 py-3 sm:px-6 lg:px-8">
        <div className="mr-auto">
          <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Project</div>
          <div className="text-sm font-semibold text-navy-900">{meta.data?.project?.name ?? "Project"}</div>
        </div>
        <div className="space-y-1">
          <Label htmlFor="as-of">As-of date</Label>
          <Input
            id="as-of"
            type="date"
            className="h-8 w-[150px]"
            value={settings.as_of}
            onChange={(e) => e.target.value && setSettings({ ...settings, as_of: e.target.value })}
          />
        </div>
        <div className="space-y-1">
          <Label>Delivery buffer</Label>
          <Select value={String(settings.buffer_weeks)} onValueChange={(v) => setSettings({ ...settings, buffer_weeks: Number(v) })}>
            <SelectTrigger className="h-8 w-[120px]"><SelectValue /></SelectTrigger>
            <SelectContent>
              {[0, 1, 2, 3, 4, 5, 6].map((w) => (
                <SelectItem key={w} value={String(w)}>{w} week{w === 1 ? "" : "s"}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1">
          <Label>Warn within</Label>
          <Select value={String(settings.warning_days)} onValueChange={(v) => setSettings({ ...settings, warning_days: Number(v) })}>
            <SelectTrigger className="h-8 w-[110px]"><SelectValue /></SelectTrigger>
            <SelectContent>
              {[7, 14, 21, 30, 45].map((d) => (
                <SelectItem key={d} value={String(d)}>{d} days</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button variant="ghost" size="sm" disabled={!changed} onClick={() => setSettings(DEFAULT_SETTINGS)} title="Reset settings">
          <RotateCcw /> Reset
        </Button>
      </div>
    </header>
  );
}
