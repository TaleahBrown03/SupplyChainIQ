import { lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";

// Each screen loads on demand, so the first page doesn't download every chart.
const page = <K extends string>(load: () => Promise<Record<K, React.ComponentType>>, name: K) =>
  lazy(() => load().then((m) => ({ default: m[name] })));

const OverviewPage = page(() => import("@/pages/Overview"), "OverviewPage");
const BidComparisonPage = page(() => import("@/pages/BidComparison"), "BidComparisonPage");
const SchedulePage = page(() => import("@/pages/Schedule"), "SchedulePage");
const PurchaseOrdersPage = page(() => import("@/pages/PurchaseOrders"), "PurchaseOrdersPage");
const BudgetPage = page(() => import("@/pages/Budget"), "BudgetPage");
const SuppliersPage = page(() => import("@/pages/Suppliers"), "SuppliersPage");
const OdotBidsPage = page(() => import("@/pages/OdotBids"), "OdotBidsPage");
const PriceTrendsPage = page(() => import("@/pages/PriceTrends"), "PriceTrendsPage");
const ProjectDataPage = page(() => import("@/pages/ProjectData"), "ProjectDataPage");
const MethodologyPage = page(() => import("@/pages/Methodology"), "MethodologyPage");

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<OverviewPage />} />
        <Route path="bids" element={<BidComparisonPage />} />
        <Route path="schedule" element={<SchedulePage />} />
        <Route path="purchase-orders" element={<PurchaseOrdersPage />} />
        <Route path="budget" element={<BudgetPage />} />
        <Route path="suppliers" element={<SuppliersPage />} />
        <Route path="odot" element={<OdotBidsPage />} />
        <Route path="prices" element={<PriceTrendsPage />} />
        <Route path="data" element={<ProjectDataPage />} />
        <Route path="method" element={<MethodologyPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

