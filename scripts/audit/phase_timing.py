"""In-process phase timing of one upload's pipeline, real functions wrapped with
timers (no app code changed), DB writes in a ROLLED-BACK transaction.

Usage (from Backend/, PYTHONPATH=.):  phase_timing.py <stem>
"""

import sys
import time

import pandas as pd
from sqlalchemy import text

import db_utils
import main
from db import SessionLocal

stem = sys.argv[1]
T = {}


def timed(name, fn):
    def w(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            T[name] = T.get(name, 0) + time.perf_counter() - t

    return w


db_utils.batch_upsert_employee_master = timed(
    "employee_master sync", db_utils.batch_upsert_employee_master
)
db_utils.clean_record = timed("validation/conversion", db_utils.clean_record)
db_utils.get_table_column_types = timed(
    "read column types", db_utils.get_table_column_types
)

t = time.perf_counter()
df = main.read_salary_excel(
    open(rf"D:\ECL-Salary-Sight\Dataset\{stem}.XLSX", "rb").read()
)
T["read_excel + headers"] = time.perf_counter() - t
t = time.perf_counter()
df["month_year"] = pd.to_datetime(df["month_year"], format="%B %Y", errors="coerce")
df = df[df["month_year"].notna()].copy()
df["year"] = df["month_year"].dt.year
fy = df["month_year"].dt.year.where(
    df["month_year"].dt.month >= 4, df["month_year"].dt.year - 1
)
df["financial_year"] = fy.astype(str) + "-" + ((fy + 1) % 100).astype(str).str.zfill(2)
df["month_year"] = df["month_year"].dt.strftime("%Y-%m-%d")
T["month parse/derive"] = time.perf_counter() - t
t = time.perf_counter()
records = main.json_safe_records(df)
T["json_safe_records"] = time.perf_counter() - t
table = f"salaryregister{int(df['year'].iloc[0])}"

s = SessionLocal()
try:
    s.execute(text("SELECT 1"))
    t = time.perf_counter()
    db_utils.insert_salary_register(table, records, session=s)
    total_insert = time.perf_counter() - t
    T["salary upsert (executemany)"] = (
        total_insert
        - T["employee_master sync"]
        - T["validation/conversion"]
        - T["read column types"]
    )
    t = time.perf_counter()
finally:
    s.rollback()
    T["rollback (test only)"] = time.perf_counter() - t
    s.close()

tot = sum(v for k, v in T.items() if "rollback" not in k)
print(f"{stem}: {len(records)} rows, pipeline total {tot:.2f} s (excl. rollback)")
for k, v in sorted(T.items(), key=lambda kv: -kv[1]):
    print(f"  {k:<32}{v:>7.2f} s  {100 * v / tot:>5.1f}%")
