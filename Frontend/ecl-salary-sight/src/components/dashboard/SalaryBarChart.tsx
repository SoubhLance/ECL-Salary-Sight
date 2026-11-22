import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceArea } from "recharts";

import { ChartCard, ChartTooltip } from "@/components/dashboard/ChartCard";
import { useIsMobile } from "@/hooks/use-mobile";
import { AXIS_TICK, GRID_STROKE, axisMonth, niceTicks } from "@/lib/chartScale";
import type { MonthPoint } from "@/lib/dashboardApi";
import { formatCompactINR, formatINR } from "@/lib/format";
import { MOTION_MS, usePrefersReducedMotion } from "@/lib/motion";

const COLOR = "hsl(var(--primary))";

/** Total gross per month, Apr -> Mar. A month without data (null) has no bar and a "No data" band. */
const SalaryBarChart = ({ months }: { months: MonthPoint[] }) => {
  const narrow = useIsMobile();
  const reduced = usePrefersReducedMotion();
  const data = months.map((m) => ({ x: m.month, label: axisMonth(m.label, narrow), full: m.label, gross: m.total_gross }));
  const values = data.map((d) => d.gross).filter((v): v is number => v != null);
  const ticks = niceTicks(0, Math.max(...values, 1));

  return (
    <ChartCard title="Total Gross by Month">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 0 }} barCategoryGap="28%">
          <CartesianGrid vertical={false} stroke={GRID_STROKE} />
          {data
            .filter((d) => d.gross == null)
            .map((d) => (
              <ReferenceArea
                key={d.x}
                x1={d.x}
                x2={d.x}
                fill="hsl(var(--muted))"
                fillOpacity={0.8}
                ifOverflow="extendDomain"
                label={narrow ? undefined : { value: "No data", position: "insideTop", fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
              />
            ))}
          <XAxis
            dataKey="x"
            tickFormatter={(x: string) => data.find((d) => d.x === x)?.label ?? ""}
            interval={0}
            tick={AXIS_TICK}
            axisLine={false}
            tickLine={false}
            tickMargin={8}
          />
          <YAxis
            ticks={ticks}
            domain={[ticks[0], ticks[ticks.length - 1]]}
            tickFormatter={formatCompactINR}
            tick={AXIS_TICK}
            axisLine={false}
            tickLine={false}
            width={narrow ? 52 : 60}
          />
          <Tooltip
            filterNull={false}
            cursor={{ fill: "hsl(var(--muted))", opacity: 0.6 }}
            content={<ChartTooltip valueLabel="Total gross" format={formatINR} color={COLOR} />}
          />
          <Bar
            dataKey="gross"
            fill={COLOR}
            radius={[6, 6, 0, 0]}
            maxBarSize={28}
            isAnimationActive={!reduced}
            animationDuration={MOTION_MS}
            animationEasing="ease-out"
          />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
};

export default SalaryBarChart;
