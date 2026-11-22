import { API_BASE } from "./api";

/* All aggregation happens in the backend (SQL); these only fetch results. */

export interface FinancialYear {
  fy: string; // "2024-25"
  months: string[]; // "YYYY-MM" months that have data
  last_upload: string | null; // ISO timestamp of the newest row update
}

export interface DashboardSummary {
  fy: string;
  total_gross: number;
  total_net: number;
  total_deductions: number;
  headcount: number; // people with gross_salary > 0 in at least one month
  listed: number; // everyone on any register in the FY, paid or not
  rows: number;
  months_with_data: number;
  last_upload: string | null;
}

export interface MonthPoint {
  month: string; // "YYYY-MM"
  label: string; // "Apr 2024"
  total_gross: number | null; // null = no data for that month (never 0)
  avg_net_per_employee: number | null; // net / people paid (gross > 0) that month
  headcount: number | null; // people paid that month
  listed: number | null; // everyone on that month's register
}

export interface DashboardMonthly {
  fy: string;
  months: MonthPoint[]; // 12 entries, Apr -> Mar
  missing_months: string[];
}

/** Thrown for a 404: the requested FY has no data. */
export class NoDataError extends Error {}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: "application/json" },
      signal,
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new Error("Can't reach the server. Check that the backend is running, then retry.");
  }
  if (response.status === 404) {
    const body = await response.json().catch(() => ({}));
    throw new NoDataError(body?.detail || "No data");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body?.detail || `Request failed (HTTP ${response.status})`);
  }
  return response.json() as Promise<T>;
}

export async function fetchFinancialYears(signal?: AbortSignal): Promise<FinancialYear[]> {
  const res = await getJson<{ financial_years: FinancialYear[] }>("/dashboard/fys", signal);
  return res.financial_years;
}

export function fetchDashboardSummary(fy: string, signal?: AbortSignal) {
  return getJson<DashboardSummary>(`/dashboard/summary?fy=${encodeURIComponent(fy)}`, signal);
}

export function fetchDashboardMonthly(fy: string, signal?: AbortSignal) {
  return getJson<DashboardMonthly>(`/dashboard/monthly?fy=${encodeURIComponent(fy)}`, signal);
}
