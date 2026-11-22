import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import type { MonthPoint } from "@/lib/dashboardApi";
import { formatRupees } from "@/lib/format";

/** Average net pay per employee paid (gross > 0) that month, Apr -> Mar. A null month breaks the line. */
const SalaryTrendChart = ({ months }: { months: MonthPoint[] }) => {
  const data = months.map((m) => ({ label: m.label.slice(0, 3), full: m.label, avgNet: m.avg_net_per_employee }));

  return (
    <div className="stat-card h-72 flex flex-col">
      <h3 className="font-semibold mb-2">Average Net Pay per Employee</h3>
      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ left: 8, right: 8 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="label" interval={0} tick={{ fontSize: 12 }} padding={{ left: 12, right: 12 }} />
            <YAxis tickFormatter={(v: number) => formatRupees(v, true)} width={70} tick={{ fontSize: 12 }} />
            <Tooltip
              labelFormatter={(_, p) => p?.[0]?.payload?.full ?? ""}
              formatter={(v: number | null) => [
                v == null ? "No data" : formatRupees(v),
                "Average net pay per employee paid that month",
              ]}
            />
            {/* connectNulls={false}: the missing month shows as a gap, not as 0 */}
            <Line dataKey="avgNet" stroke="#16a34a" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default SalaryTrendChart;
