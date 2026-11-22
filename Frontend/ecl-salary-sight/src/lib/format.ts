const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

/** 6685068906.07 -> "₹668.51 Cr" */
export function formatCrore(value: number, digits = 2): string {
  return `₹${(value / 1e7).toLocaleString("en-IN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })} Cr`;
}

/** 78337.08 -> "₹78,337" (compact: "₹78K") */
export function formatRupees(value: number, compact = false): string {
  if (compact) return `₹${Math.round(value / 1000)}K`;
  return `₹${inr.format(value)}`;
}

/** ISO timestamp -> "22 Nov 2026" */
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
