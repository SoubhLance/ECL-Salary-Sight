import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import type { MonthPoint } from "@/lib/dashboardApi";
import { formatCrore } from "@/lib/format";

/** Total gross per month, Apr -> Mar. A month without data (null) has no bar. */
const SalaryBarChart = ({ months }: { months: MonthPoint[] }) => {
  const data = months.map((m) => ({ label: m.label.slice(0, 3), full: m.label, gross: m.total_gross }));

  return (
    <div className="stat-card h-72 flex flex-col">
      <h3 className="font-semibold mb-2">Total Gross by Month</h3>
      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ left: 8, right: 8 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="label" interval={0} tick={{ fontSize: 12 }} />
            <YAxis tickFormatter={(v: number) => formatCrore(v, 0)} width={70} tick={{ fontSize: 12 }} />
            <Tooltip
              labelFormatter={(_, p) => p?.[0]?.payload?.full ?? ""}
              formatter={(v: number | null) => [v == null ? "No data" : formatCrore(v), "Total gross"]}
            />
            <Bar dataKey="gross" fill="#2563eb" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default SalaryBarChart;
