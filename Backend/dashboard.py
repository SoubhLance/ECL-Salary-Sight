"""Dashboard endpoints: financial-year aggregates, computed in SQL.

Rows for one financial year are spread over two calendar-year tables
(salaryregister2024 holds Apr-Dec 2024, salaryregister2025 holds Jan-Mar 2025),
so every query combines the year tables with UNION ALL, filtered by the
financial_year column.
"""

import logging
import re

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from db import engine
from db_utils import safe_column, safe_table

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
log = logging.getLogger("ecl.dashboard")

YEAR_TABLE = re.compile(r"^salaryregister\d{4}$")
FY_FORMAT = re.compile(r"^\d{4}-\d{2}$")
# Columns every dashboard query needs; a year table without them is skipped.
NEEDED = (
    "person_no",
    "month_year",
    "financial_year",
    "gross_salary",
    "net_pay",
    "total_deduction",
    "updated_at",
)
# A person counts as paid in a row when gross_salary > 0.
PAID_PERSON = "CASE WHEN gross_salary > 0 THEN person_no END"
FY_MONTHS = [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]
MONTH_ABBR = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def _year_tables(conn):
    """Year tables that have every column the dashboard needs."""
    params = {f"c{i}": c for i, c in enumerate(NEEDED)}
    placeholders = ", ".join(f":{k}" for k in params)
    rows = conn.execute(
        text(
            "SELECT TABLE_NAME, COUNT(*) FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME LIKE 'salaryregister%' "
            f"AND COLUMN_NAME IN ({placeholders}) GROUP BY TABLE_NAME"
        ),
        params,
    ).all()
    return sorted(t for t, n in rows if YEAR_TABLE.match(t) and n == len(NEEDED))


def _union(tables, columns, where=""):
    """UNION ALL over the year tables; table names come from _year_tables only."""
    cols = ", ".join(f"`{safe_column(c)}`" for c in columns)
    return " UNION ALL ".join(
        f"SELECT {cols} FROM `{safe_table(t)}` {where}" for t in tables
    )


def _run(fn):
    """Run a query function; DB errors become a generic 500, logged server-side."""
    try:
        with engine.connect() as conn:
            return fn(conn)
    except HTTPException:
        raise
    except OperationalError:
        raise
    except Exception:
        log.exception("dashboard query failed")
        raise HTTPException(
            500, "Could not load dashboard data. Please try again later."
        )


def _fy_or_404(conn, tables, fy: str):
    if not FY_FORMAT.match(fy or ""):
        raise HTTPException(
            404, f"Unknown financial year {fy!r}: expected the form 2024-25."
        )
    n = 0
    if tables:
        n = conn.execute(
            text(
                f"SELECT COUNT(*) FROM ({_union(tables, ['person_no'], 'WHERE financial_year = :fy')}) u"
            ),
            {"fy": fy},
        ).scalar()
    if not n:
        raise HTTPException(404, f"No data for financial year {fy}.")


def _money(v):
    return None if v is None else float(v)


@router.get("/fys")
def financial_years():
    """Financial years with data, newest first, with the months present in each."""

    def q(conn):
        tables = _year_tables(conn)
        if not tables:
            return {"financial_years": []}
        rows = conn.execute(
            text(
                "SELECT financial_year, DATE_FORMAT(month_year, '%Y-%m') AS month, MAX(updated_at) AS last_upload "
                f"FROM ({_union(tables, ['financial_year', 'month_year', 'updated_at'])}) u "
                "GROUP BY financial_year, month ORDER BY financial_year DESC, month"
            )
        ).all()
        out = {}
        for fy, month, last in rows:
            e = out.setdefault(fy, {"fy": fy, "months": [], "last_upload": None})
            e["months"].append(month)
            if last and (e["last_upload"] is None or last > e["last_upload"]):
                e["last_upload"] = last
        for e in out.values():
            e["last_upload"] = (
                e["last_upload"].isoformat() if e["last_upload"] else None
            )
        return {"financial_years": list(out.values())}

    return _run(q)


@router.get("/summary")
def summary(fy: str):
    """FY totals: gross, net, total deductions (all rows); headcount = people paid.

    headcount counts people with gross_salary > 0 in at least one month; `listed`
    counts everyone on any register in the FY (some files list people who were
    paid nothing that month, e.g. Feb-25 has 880 rows with gross 0).
    """

    def q(conn):
        tables = _year_tables(conn)
        _fy_or_404(conn, tables, fy)
        r = (
            conn.execute(
                text(
                    "SELECT SUM(gross_salary) AS total_gross, SUM(net_pay) AS total_net, "
                    "SUM(total_deduction) AS total_deductions, "
                    f"COUNT(DISTINCT {PAID_PERSON}) AS headcount, COUNT(DISTINCT person_no) AS listed, "
                    "COUNT(*) AS rows_, COUNT(DISTINCT month_year) AS months, MAX(updated_at) AS last_upload "
                    f"FROM ({_union(tables, NEEDED, 'WHERE financial_year = :fy')}) u"
                ),
                {"fy": fy},
            )
            .mappings()
            .one()
        )
        return {
            "fy": fy,
            "total_gross": _money(r["total_gross"]),
            "total_net": _money(r["total_net"]),
            "total_deductions": _money(r["total_deductions"]),
            "headcount": int(r["headcount"]),
            "listed": int(r["listed"]),
            "rows": int(r["rows_"]),
            "months_with_data": int(r["months"]),
            "last_upload": r["last_upload"].isoformat() if r["last_upload"] else None,
        }

    return _run(q)


@router.get("/monthly")
def monthly(fy: str):
    """12 entries Apr->Mar. A month with no data has nulls, never 0.

    total_gross is over all rows. headcount and avg_net_per_employee only use rows
    with gross_salary > 0: avg = SUM(net_pay of those rows) / COUNT(DISTINCT
    person_no paid), so a person paid in two areas in one month counts once.
    `listed` = everyone on that month's register.
    """

    def q(conn):
        tables = _year_tables(conn)
        _fy_or_404(conn, tables, fy)
        rows = (
            conn.execute(
                text(
                    "SELECT DATE_FORMAT(month_year, '%Y-%m') AS month, SUM(gross_salary) AS total_gross, "
                    "ROUND(SUM(CASE WHEN gross_salary > 0 THEN net_pay END) "
                    f"/ NULLIF(COUNT(DISTINCT {PAID_PERSON}), 0), 2) AS avg_net, "
                    f"COUNT(DISTINCT {PAID_PERSON}) AS headcount, COUNT(DISTINCT person_no) AS listed "
                    f"FROM ({_union(tables, NEEDED, 'WHERE financial_year = :fy')}) u GROUP BY month"
                ),
                {"fy": fy},
            )
            .mappings()
            .all()
        )
        by_month = {r["month"]: r for r in rows}
        start = int(fy[:4])
        out = []
        for m in FY_MONTHS:
            year = start if m >= 4 else start + 1
            key = f"{year}-{m:02d}"
            r = by_month.get(key)
            out.append(
                {
                    "month": key,
                    "label": f"{MONTH_ABBR[m - 1]} {year}",
                    "total_gross": _money(r["total_gross"]) if r else None,
                    "avg_net_per_employee": _money(r["avg_net"]) if r else None,
                    "headcount": int(r["headcount"]) if r else None,
                    "listed": int(r["listed"]) if r else None,
                }
            )
        return {
            "fy": fy,
            "months": out,
            "missing_months": [e["label"] for e in out if e["total_gross"] is None],
        }

    return _run(q)
