import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceArea } from "recharts";

import { ChartCard, ChartTooltip } from "@/components/dashboard/ChartCard";
import { useIsMobile } from "@/hooks/use-mobile";
import { AXIS_TICK, GRID_STROKE, axisMonth, niceTicks } from "@/lib/chartScale";
import type { MonthPoint } from "@/lib/dashboardApi";
import { formatCompactINR, formatINR } from "@/lib/format";
import { MOTION_MS, usePrefersReducedMotion } from "@/lib/motion";

const COLOR = "hsl(var(--accent))";

/** Average net pay per employee paid (gross > 0) that month, Apr -> Mar. A null month breaks the line. */
const SalaryTrendChart = ({ months }: { months: MonthPoint[] }) => {
  const narrow = useIsMobile();
  const reduced = usePrefersReducedMotion();
  const data = months.map((m) => ({ x: m.month, label: axisMonth(m.label, narrow), full: m.label, avgNet: m.avg_net_per_employee }));
  const values = data.map((d) => d.avgNet).filter((v): v is number => v != null);
  // Not anchored at 0: the month-to-month change is what matters here.
  const ticks = values.length ? niceTicks(Math.min(...values), Math.max(...values), 3) : [0, 1];

  return (
    <ChartCard title="Average Net Pay per Employee">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID_STROKE} />
          {/* A line chart's x-axis is a point scale, so a one-month band would have no
              width: shade from the previous to the next month around the missing one. */}
          {data
            .map((d, i) => ({ d, prev: data[i - 1], next: data[i + 1] }))
            .filter(({ d }) => d.avgNet == null)
            .map(({ d, prev, next }) => (
              <ReferenceArea
                key={d.x}
                x1={(prev ?? d).x}
                x2={(next ?? d).x}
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
            padding={{ left: 12, right: 12 }}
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
            cursor={{ stroke: "hsl(var(--border))", strokeWidth: 1 }}
            content={
              <ChartTooltip valueLabel="Average net pay per employee paid that month" format={formatINR} color={COLOR} />
            }
          />
          {/* connectNulls={false}: the missing month is a gap in the line, never a 0 */}
          <Line
            type="monotone"
            dataKey="avgNet"
            stroke={COLOR}
            strokeWidth={2.5}
            dot={{ r: 3.5, fill: "hsl(var(--card))", stroke: COLOR, strokeWidth: 2 }}
            activeDot={{ r: 5, fill: COLOR, stroke: "hsl(var(--card))", strokeWidth: 2 }}
            connectNulls={false}
            isAnimationActive={!reduced}
            animationDuration={MOTION_MS}
            animationEasing="ease-out"
          />
        </LineChart>
      </ResponsiveContainer>
    </ChartCard>
  );
};

export default SalaryTrendChart;
