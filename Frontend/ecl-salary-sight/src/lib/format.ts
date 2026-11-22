const inr0 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** 6685068906.07 -> "₹668.51 Cr" */
export function formatCrore(value: number, digits = 2): string {
  return `₹${(value / 1e7).toLocaleString("en-IN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })} Cr`;
}

/** Full value with Indian digit grouping: 610049512.7 -> "₹61,00,49,512.70" */
export function formatINR(value: number): string {
  return `₹${inr2.format(value)}`;
}

/** 78337.08 -> "₹78,337" (compact: "₹78K") */
export function formatRupees(value: number, compact = false): string {
  if (compact) return formatCompactINR(value);
  return `₹${inr0.format(value)}`;
}

/** Axis ticks in Indian units: 1.2e9 -> "₹120 Cr", 150000 -> "₹1.5 L", 60000 -> "₹60K", 0 -> "₹0" */
export function formatCompactINR(value: number): string {
  const abs = Math.abs(value);
  const trim = (n: number) => n.toFixed(1).replace(/\.0$/, "");
  if (abs >= 1e7) return `₹${trim(value / 1e7)} Cr`;
  if (abs >= 1e5) return `₹${trim(value / 1e5)} L`;
  if (abs >= 1e3) return `₹${trim(value / 1e3)}K`;
  return `₹${inr0.format(value)}`;
}

/** ISO timestamp -> "22 Nov 2026" */
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
