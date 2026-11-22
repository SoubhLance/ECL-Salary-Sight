import { motion } from "framer-motion";
import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  label: string;
  value: string;
  hint: string; // e.g. "FY 2024-25 total"
  icon: LucideIcon;
}

/** Displays one pre-computed value; no aggregation happens here. */
const StatCard = ({ label, value, hint, icon: Icon }: StatCardProps) => (
  <motion.div className="stat-card">
    <div className="flex items-center justify-between mb-2">
      <p className="text-sm font-medium text-muted-foreground">{label}</p>
      <Icon className="w-4 h-4 text-muted-foreground" />
    </div>
    <p className="text-2xl font-bold">{value}</p>
    <p className="text-xs text-muted-foreground mt-1">{hint}</p>
  </motion.div>
);

export default StatCard;
