import { motion } from "framer-motion";
import type { LucideIcon } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { fadeUp, useCountUp } from "@/lib/motion";

interface StatCardProps {
  label: string;
  value: number;
  format: (n: number) => string; // the final value is shown exactly as format(value)
  hint: string; // e.g. "FY 2024-25 total"
  icon: LucideIcon;
}

// Fixed-height rows so the skeleton and the loaded card have the same size.
const CARD = "stat-card motion-reduce:transition-none motion-reduce:hover:translate-y-0";

/** Displays one pre-computed value with a short count-up; no aggregation happens here. */
const StatCard = ({ label, value, format, hint, icon: Icon }: StatCardProps) => {
  const shown = useCountUp(value);
  return (
    <motion.div variants={fadeUp} className={CARD}>
      <div className="flex h-5 items-center justify-between gap-2">
        <p className="truncate text-sm font-medium text-muted-foreground">{label}</p>
        <Icon className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      </div>
      <p className="mt-2 h-8 text-2xl font-bold tracking-tight tabular-nums" aria-label={format(value)}>
        {format(shown)}
      </p>
      <p className="mt-1 h-4 truncate text-xs text-muted-foreground">{hint}</p>
    </motion.div>
  );
};

export const StatCardSkeleton = () => (
  <div className="stat-card" aria-hidden="true">
    <div className="flex h-5 items-center justify-between">
      <Skeleton className="h-3.5 w-24" />
      <Skeleton className="h-4 w-4 rounded" />
    </div>
    <Skeleton className="mt-2 h-8 w-32" />
    <Skeleton className="mt-1 h-4 w-20" />
  </div>
);

export default StatCard;
