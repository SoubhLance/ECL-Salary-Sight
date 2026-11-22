import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, Banknote, Inbox, Info, RotateCw, TrendingDown, Users, Wallet } from "lucide-react";

import StatCard, { StatCardSkeleton } from "@/components/dashboard/StatCard";
import { ChartCardSkeleton } from "@/components/dashboard/ChartCard";
import SalaryBarChart from "@/components/dashboard/SalaryBarChart";
import SalaryTrendChart from "@/components/dashboard/SalaryTrendChart";
import { UPLOAD_DONE_EVENT } from "@/components/dashboard/UploadDataModal";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  fetchDashboardMonthly,
  fetchDashboardSummary,
  fetchFinancialYears,
  NoDataError,
  type DashboardMonthly,
  type DashboardSummary,
  type FinancialYear,
} from "@/lib/dashboardApi";
import { formatCrore, formatDate } from "@/lib/format";
import { fadeUp, stagger, usePrefersReducedMotion } from "@/lib/motion";

type FyState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; fys: FinancialYear[] };

type DataState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "empty"; message: string }
  | { kind: "ready"; summary: DashboardSummary; monthly: DashboardMonthly };

const DashboardOverview = () => {
  const [fyState, setFyState] = useState<FyState>({ kind: "loading" });
  const [selectedFy, setSelectedFy] = useState<string | null>(null);
  const [data, setData] = useState<DataState>({ kind: "loading" });
  const [fyReload, setFyReload] = useState(0);
  const [dataReload, setDataReload] = useState(0);

  // Financial years; default to the newest (the API returns newest first).
  useEffect(() => {
    const ctrl = new AbortController();
    setFyState({ kind: "loading" });
    fetchFinancialYears(ctrl.signal)
      .then((fys) => {
        setFyState({ kind: "ready", fys });
        setSelectedFy((cur) => (cur && fys.some((f) => f.fy === cur) ? cur : fys[0]?.fy ?? null));
      })
      .catch((e) => {
        if (ctrl.signal.aborted) return;
        setFyState({ kind: "error", message: e?.message || "Could not load financial years." });
      });
    return () => ctrl.abort();
  }, [fyReload]);

  // Summary + monthly for the selected FY.
  useEffect(() => {
    if (!selectedFy) return;
    const ctrl = new AbortController();
    setData({ kind: "loading" });
    Promise.all([fetchDashboardSummary(selectedFy, ctrl.signal), fetchDashboardMonthly(selectedFy, ctrl.signal)])
      .then(([summary, monthly]) => setData({ kind: "ready", summary, monthly }))
      .catch((e) => {
        if (ctrl.signal.aborted) return;
        if (e instanceof NoDataError) {
          const latest = fyState.kind === "ready" ? fyState.fys.find((f) => f.fy !== selectedFy)?.fy : undefined;
          setData({
            kind: "empty",
            message: `No data for FY ${selectedFy}${latest ? ` — latest available is FY ${latest}` : ""}.`,
          });
        } else {
          setData({ kind: "error", message: e?.message || "Could not load dashboard data." });
        }
      });
    return () => ctrl.abort();
    // fyState is read only to name the latest FY in the empty message
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedFy, dataReload]);

  // A finished upload (success or partial) changes the numbers: refetch everything.
  useEffect(() => {
    const onUpload = () => {
      setFyReload((n) => n + 1);
      setDataReload((n) => n + 1);
    };
    window.addEventListener(UPLOAD_DONE_EVENT, onUpload);
    return () => window.removeEventListener(UPLOAD_DONE_EVENT, onUpload);
  }, []);

  const retry = useCallback(() => {
    if (fyState.kind !== "ready") setFyReload((n) => n + 1);
    else setDataReload((n) => n + 1);
  }, [fyState.kind]);

  const fys = fyState.kind === "ready" ? fyState.fys : [];
  const current = fys.find((f) => f.fy === selectedFy);
  const lastUpload = data.kind === "ready" ? data.summary.last_upload : current?.last_upload ?? null;

  return (
    <>
      {/* min-h-10 = the FY select's height, so the row doesn't grow when the select appears */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6 sm:min-h-10">
        <div className="flex items-center gap-3 flex-wrap">
          <h1 className="text-2xl font-bold">Salary Dashboard</h1>
          {selectedFy && (
            <span className="px-2.5 py-1 text-xs font-medium rounded-full bg-primary/10 text-primary">
              FY {selectedFy}
              {lastUpload ? ` · last upload ${formatDate(lastUpload)}` : ""}
            </span>
          )}
        </div>
        {fys.length > 0 && selectedFy && (
          <Select value={selectedFy} onValueChange={setSelectedFy}>
            <SelectTrigger className="w-44" aria-label="Financial year">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {fys.map((f) => (
                <SelectItem key={f.fy} value={f.fy}>
                  FY {f.fy}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
      </div>

      {fyState.kind === "error" || data.kind === "error" ? (
        <StateBox
          icon={AlertTriangle}
          title="Could not load the dashboard"
          message={fyState.kind === "error" ? fyState.message : data.kind === "error" ? data.message : ""}
          action={
            <Button onClick={retry} variant="outline" className="gap-2">
              <RotateCw className="w-4 h-4" /> Retry
            </Button>
          }
        />
      ) : fyState.kind === "ready" && fys.length === 0 ? (
        <StateBox icon={Inbox} title="No salary data yet" message="Upload a salary register to see the dashboard." />
      ) : data.kind === "empty" ? (
        <StateBox icon={Inbox} title="No data" message={data.message} />
      ) : data.kind === "ready" ? (
        <Loaded summary={data.summary} monthly={data.monthly} />
      ) : (
        <LoadingSkeleton />
      )}
    </>
  );
};

const formatCount = (n: number) => Math.round(n).toLocaleString("en-IN");

const Loaded = ({ summary, monthly }: { summary: DashboardSummary; monthly: DashboardMonthly }) => {
  const reduced = usePrefersReducedMotion();
  const hint = `FY ${summary.fy} total`;
  return (
    <motion.div variants={stagger} initial={reduced ? false : "hidden"} animate="show">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <StatCard label="Gross Salary" value={summary.total_gross} format={formatCrore} hint={hint} icon={Wallet} />
        <StatCard label="Net Pay" value={summary.total_net} format={formatCrore} hint={hint} icon={Banknote} />
        <StatCard
          label="Total Deductions"
          value={summary.total_deductions}
          format={formatCrore}
          hint={hint}
          icon={TrendingDown}
        />
        <StatCard
          label="Employees paid"
          value={summary.headcount}
          format={formatCount}
          hint={`${summary.listed.toLocaleString("en-IN")} listed`}
          icon={Users}
        />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-2">
        <SalaryBarChart months={monthly.months} />
        <SalaryTrendChart months={monthly.months} />
      </div>
      <motion.p variants={fadeUp} className="flex h-5 items-center gap-1.5 text-xs text-muted-foreground mb-8">
        {monthly.missing_months.length > 0 && (
          <>
            <Info className="h-3.5 w-3.5" aria-hidden="true" />
            No data: {monthly.missing_months.join(", ")}
          </>
        )}
      </motion.p>
    </motion.div>
  );
};

/** Same frames and grid as the loaded view, so nothing shifts when data arrives. */
const LoadingSkeleton = () => (
  <div aria-busy="true" aria-label="Loading dashboard">
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
      {[0, 1, 2, 3].map((i) => (
        <StatCardSkeleton key={i} />
      ))}
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-2">
      <ChartCardSkeleton />
      <ChartCardSkeleton />
    </div>
    <div className="flex h-5 items-center mb-8">
      <Skeleton className="h-3 w-36" />
    </div>
  </div>
);

const StateBox = ({
  icon: Icon,
  title,
  message,
  action,
}: {
  icon: typeof Inbox;
  title: string;
  message: string;
  action?: React.ReactNode;
}) => (
  <div className="stat-card flex flex-col items-center text-center py-12 gap-3">
    <Icon className="w-8 h-8 text-muted-foreground" />
    <p className="font-semibold">{title}</p>
    <p className="text-sm text-muted-foreground max-w-md">{message}</p>
    {action}
  </div>
);

export default DashboardOverview;
