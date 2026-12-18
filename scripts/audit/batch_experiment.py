"""Measure-only experiment: per-row vs executemany for the salary upsert, on the
real Mar-25 rows, inside a transaction that is ROLLED BACK. No app code changed.

Run from Backend/ with PYTHONPATH=. and the venv python.
"""

import time

import pandas as pd
import pymysql.connections as pcon
from sqlalchemy import text

import main
from db import SessionLocal
from db_utils import PRIMARY_KEY_COLUMNS, clean_record, get_table_column_types

trips = [0]
_orig = pcon.Connection._execute_command


def _w(self, c, s):
    trips[0] += 1
    return _orig(self, c, s)


pcon.Connection._execute_command = _w

# Same pipeline as the handler up to the records (Mar-25 has no rejected rows).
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
types = get_table_column_types("salaryregister2025")
records = [clean_record(r, types) for r in main.json_safe_records(df)]
keys = list(records[0])
assert all(list(r) == keys for r in records)
cols = ", ".join(f"`{k}`" for k in keys)
ph = ", ".join(f":{k}" for k in keys)
upd = ", ".join(f"`{k}` = new.`{k}`" for k in keys if k not in PRIMARY_KEY_COLUMNS)
sql = text(
    f"INSERT INTO `salaryregister2025` ({cols}) VALUES ({ph}) AS new ON DUPLICATE KEY UPDATE {upd}"
)

s = SessionLocal()
try:
    s.execute(text("SELECT 1"))
    # A: what the app does today - one execute per row
    trips[0] = 0
    t = time.perf_counter()
    for r in records:
        s.execute(sql, r)
    a_s, a_t = time.perf_counter() - t, trips[0]
    # B: same SQL, one executemany (SQLAlchemy -> cursor.executemany -> pymysql batching)
    trips[0] = 0
    t = time.perf_counter()
    s.execute(sql, records)
    b_s, b_t = time.perf_counter() - t, trips[0]
    # C: employee_master existence check, as the app does it (one SELECT COUNT per row)
    q = text(
        "SELECT COUNT(*) FROM employee_master WHERE person_no = :p AND personnel_area = :a"
    )
    trips[0] = 0
    t = time.perf_counter()
    for r in records:
        s.execute(q, {"p": r["person_no"], "a": r["personnel_area"]}).scalar()
    c_s, c_t = time.perf_counter() - t, trips[0]
    # D: the same existence information in one query
    trips[0] = 0
    t = time.perf_counter()
    existing = set(
        s.execute(text("SELECT person_no, personnel_area FROM employee_master")).all()
    )
    d_s, d_t = time.perf_counter() - t, trips[0]
finally:
    s.rollback()
    s.close()

print(
    f"rows={len(records)} columns={len(keys)} max_allowed_packet-sized batches decided by pymysql"
)
print(f"A per-row upsert (current):       {a_s:7.2f} s  {a_t:6,} round trips")
print(
    f"B executemany upsert (same SQL):  {b_s:7.2f} s  {b_t:6,} round trips   -> {a_s / b_s:.1f}x faster"
)
print(f"C per-row master existence check: {c_s:7.2f} s  {c_t:6,} round trips")
print(
    f"D one SELECT of all master keys:  {d_s:7.2f} s  {d_t:6,} round trips ({len(existing)} keys)"
)
print("transaction rolled back")
