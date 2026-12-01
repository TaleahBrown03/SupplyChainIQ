import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

/** The planning settings every project screen shares (as-of date, buffer, warning window). */
export interface Settings {
  as_of: string;
  buffer_weeks: number;
  warning_days: number;
}

export const DEFAULT_SETTINGS: Settings = { as_of: "2026-12-01", buffer_weeks: 2, warning_days: 14 };

const Ctx = createContext<{ settings: Settings; setSettings: (s: Settings) => void } | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const value = useMemo(() => ({ settings, setSettings }), [settings]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSettings() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useSettings must be used inside SettingsProvider");
  return v;
}
