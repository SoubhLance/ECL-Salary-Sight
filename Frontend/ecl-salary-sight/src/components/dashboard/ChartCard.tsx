import type { ReactNode } from "react";
import { motion } from "framer-motion";

import { Skeleton } from "@/components/ui/skeleton";
import { fadeUp } from "@/lib/motion";

// Same frame for both charts and their skeletons: identical height, padding, title row.
// Chart cards don't lift on hover (only the stat cards do).
const FRAME = "stat-card h-72 flex flex-col hover:translate-y-0 hover:shadow-card";

export const ChartCard = ({ title, children }: { title: string; children: ReactNode }) => (
  <motion.section variants={fadeUp} className={FRAME} aria-label={title}>
    <h3 className="h-6 text-base font-semibold tracking-tight">{title}</h3>
    <div className="mt-3 min-h-0 flex-1">{children}</div>
  </motion.section>
);

export const ChartCardSkeleton = () => (
  <div className={FRAME} aria-hidden="true">
    <Skeleton className="h-5 w-48" />
    <div className="mt-4 flex min-h-0 flex-1 items-end gap-2 pl-12">
      {[55, 70, 62, 80, 58, 66, 0, 50, 74, 60, 64, 72].map((h, i) => (
        <Skeleton key={i} className="flex-1 rounded-t-md rounded-b-none" style={{ height: `${h}%`, opacity: h ? 1 : 0 }} />
      ))}
    </div>
  </div>
);

interface TooltipPayload {
  value: number | null;
  payload: { full: string };
}

/** Tooltip styled like the cards: month name, then the full value (or "No data"). */
export const ChartTooltip = ({
  active,
  payload,
  label,
  valueLabel,
  format,
  color,
}: {
  active?: boolean;
  payload?: TooltipPayload[];
  label?: string;
  valueLabel: string;
  format: (n: number) => string;
  color: string;
}): ReactNode => {
  if (!active || !payload?.length) return null;
  const p = payload[0];
  const month = p.payload?.full ?? label;
  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2 text-sm shadow-card">
      <p className="font-semibold text-foreground">{month}</p>
      <div className="mt-1 flex items-center gap-2">
        <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
        <span className="text-muted-foreground">{valueLabel}</span>
      </div>
      <p className="mt-0.5 font-semibold tabular-nums text-foreground">
        {p.value == null ? "No data" : format(p.value)}
      </p>
    </div>
  );
};
