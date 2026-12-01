import { Suspense } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  BarChart3, Building2, CalendarClock, ClipboardList, Database, FileText, Gauge, Landmark,
  LineChart, Scale, Wallet,
} from "lucide-react";
import { Loading } from "@/components/QueryState";
import { cn } from "@/lib/utils";
import { SettingsBar } from "./SettingsBar";

const NAV = [
  { section: "Project", items: [
    { to: "/", label: "Overview", icon: Gauge, end: true },
    { to: "/bids", label: "Bid comparison", icon: Scale },
    { to: "/schedule", label: "Order-by schedule", icon: CalendarClock },
    { to: "/purchase-orders", label: "Purchase orders", icon: ClipboardList },
    { to: "/budget", label: "Budget", icon: Wallet },
    { to: "/suppliers", label: "Suppliers", icon: Building2 },
  ] },
  { section: "Market data", items: [
    { to: "/odot", label: "DOT bids", icon: Landmark },
    { to: "/prices", label: "Price trends", icon: LineChart },
  ] },
  { section: "Admin", items: [
    { to: "/data", label: "Project data", icon: Database },
    { to: "/method", label: "How it works", icon: FileText },
  ] },
];

export function AppLayout() {
  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col bg-navy-950 text-navy-100 lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-white/10 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-navy-700">
            <BarChart3 className="h-4 w-4 text-white" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">SupplyChainIQ</div>
            <div className="text-[11px] text-navy-300">Procurement intelligence</div>
          </div>
        </div>
        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {NAV.map((group) => (
            <div key={group.section}>
              <div className="px-2 pb-2 text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                {group.section}
              </div>
              <ul className="space-y-0.5">
                {group.items.map(({ to, label, icon: Icon, end }) => (
                  <li key={to}>
                    <NavLink
                      to={to}
                      end={end}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors",
                          isActive ? "bg-white/10 font-medium text-white" : "text-navy-200 hover:bg-white/5 hover:text-white",
                        )
                      }
                    >
                      <Icon className="h-4 w-4 opacity-80" />
                      {label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="border-t border-white/10 px-5 py-4 text-[11px] leading-relaxed text-navy-400">
          Sample quantities come from a real NYSDOT contract; quotes, dates and POs are illustrative. DOT and BLS data are public.
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col lg:pl-60">
        <MobileNav />
        <SettingsBar />
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}

function MobileNav() {
  return (
    <div className="flex gap-1 overflow-x-auto bg-navy-950 px-3 py-2 lg:hidden">
      {NAV.flatMap((g) => g.items).map(({ to, label, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            cn("whitespace-nowrap rounded px-2.5 py-1.5 text-xs", isActive ? "bg-white/15 text-white" : "text-navy-200")
          }
        >
          {label}
        </NavLink>
      ))}
    </div>
  );
}
