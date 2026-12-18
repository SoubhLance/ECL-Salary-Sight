"""Count pymysql round trips per executemany chunk of the salary upsert.

Calls the real insert_salary_register on Mar-25 inside a transaction that is
ROLLED BACK. Run from Backend/ with PYTHONPATH=. and the venv python.
"""

import collections

import pandas as pd
import pymysql.connections as pcon
from sqlalchemy import event, text

import main
from db import SessionLocal, engine
from db_utils import insert_salary_register

trips = [0]
_orig = pcon.Connection._execute_command


def _w(self, c, s):
    trips[0] += 1
    return _orig(self, c, s)


pcon.Connection._execute_command = _w
per_stmt = []
_before = {}


@event.listens_for(engine, "before_cursor_execute")
def _b(conn, cursor, statement, params, context, executemany):
    _before["t"] = trips[0]


@event.listens_for(engine, "after_cursor_execute")
def _a(conn, cursor, statement, params, context, executemany):
    kind = statement.strip().split(None, 3)[:3]
    per_stmt.append(
        (
            " ".join(kind)[:40],
            executemany,
            len(params) if executemany else 1,
            trips[0] - _before["t"],
        )
    )


df = main.read_salary_excel(
    open(r"D:\ECL-Salary-Sight\Dataset\SalReg0325Final.XLSX", "rb").read()
)
df["month_year"] = pd.to_datetime(df["month_year"], format="%B %Y")
df["year"] = df["month_year"].dt.year
fy = df["month_year"].dt.year.where(
    df["month_year"].dt.month >= 4, df["month_year"].dt.year - 1
)
df["financial_year"] = fy.astype(str) + "-" + ((fy + 1) % 100).astype(str).str.zfill(2)
df["month_year"] = df["month_year"].dt.strftime("%Y-%m-%d")
records = main.json_safe_records(df.copy())

s = SessionLocal()
try:
    s.execute(text("SELECT 1"))
    per_stmt.clear()
    out = insert_salary_register("salaryregister2025", records, session=s)
finally:
    s.rollback()
    s.close()

ups = [p for p in per_stmt if p[0].startswith("INSERT INTO `salaryregister")]
print(
    f"rows={len(records)} inserted={out['rows_inserted']} rejected={len(out['rejected_rows'])}"
)
print("salary upsert executions (stmt, executemany, rows, round trips):")
for p in ups:
    print("  ", p)
other = collections.Counter((p[0], p[1]) for p in per_stmt if p not in ups)
print(
    "other statements during the call:",
    {f"{k[0]} (executemany={k[1]})": v for k, v in other.items()},
)
print("transaction rolled back")
