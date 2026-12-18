"""Rejection-path tests for the batched upsert.

A) Direct, in a ROLLED-BACK transaction: 20 real Mar-25 rows, 3 with a blank
   Basic Pay -> 17 written, 3 rejected; the rejected rows' stored values are
   untouched. Plus SHOW WARNINGS after a full batched Mar-25 upsert.
B) HTTP, synthetic file for October 2030 / TESTAREA (a year with no real data):
   1 blank of 40 (2.5%) -> 207 partial with the reason; 3 blanks of 40 (7.5%) ->
   422, nothing written, salaryregister2030 removed by the schema undo.
   Test data is deleted afterwards (DROP salaryregister2030, DELETE TESTAREA rows).

Run from Backend/ with PYTHONPATH=. and the venv python; the API must be running.
"""

import io
import json
import subprocess
import tempfile

import openpyxl
import pandas as pd
from sqlalchemy import text

import main
from db import SessionLocal, engine
from db_utils import insert_salary_register

# ---------- A ----------
df = main.read_salary_excel(
    open(r"D:\ECL-Salary-Sight\Dataset\SalReg0325Final.XLSX", "rb").read()
)
df["month_year"] = pd.to_datetime(df["month_year"], format="%B %Y")
df = df.copy()
df["year"] = df["month_year"].dt.year
df["financial_year"] = "2024-25"
df["month_year"] = df["month_year"].dt.strftime("%Y-%m-%d")
records = main.json_safe_records(df.copy())

sample = [dict(r) for r in records[:20]]
for i in (3, 9, 15):
    sample[i]["basic_pay"] = ""
s = SessionLocal()
try:
    before = {
        (r["person_no"], r["personnel_area"]): s.execute(
            text(
                "SELECT basic_pay FROM salaryregister2025 WHERE person_no=:p AND personnel_area=:a AND month_year='2025-03-01'"
            ),
            {"p": str(r["person_no"]), "a": r["personnel_area"]},
        ).scalar()
        for r in (sample[3], sample[9], sample[15])
    }
    out = insert_salary_register(
        "salaryregister2025", sample, session=s, row_indexes=list(range(100, 120))
    )
    after = {
        k: s.execute(
            text(
                "SELECT basic_pay FROM salaryregister2025 WHERE person_no=:p AND personnel_area=:a AND month_year='2025-03-01'"
            ),
            {"p": str(k[0]), "a": k[1]},
        ).scalar()
        for k in before
    }
    print(
        "A) rows_inserted:",
        out["rows_inserted"],
        "| rejected:",
        [(r["row_index"], r["column"], r["reason"]) for r in out["rejected_rows"]],
    )
    print("   rejected rows' stored basic_pay unchanged:", before == after, before)
    full = insert_salary_register("salaryregister2025", records, session=s)
    print(
        "   full Mar-25 batched upsert:",
        full["rows_inserted"],
        "rows, SHOW WARNINGS ->",
        s.execute(text("SHOW WARNINGS")).all() or "none",
    )
finally:
    s.rollback()
    s.close()
assert out["rows_inserted"] == 17 and len(out["rejected_rows"]) == 3 and before == after


# ---------- B ----------
def synthetic(n_blank):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(
        [
            "Person No",
            "Name of Employee",
            "Month",
            "Personnel Area",
            "Basic Pay",
            "Remarks",
        ]
    )
    for i in range(40):
        ws.append(
            [
                900000 + i,
                f"Test {i}",
                "October 2030",
                "TESTAREA",
                "" if i < n_blank else 1000 + i,
                "",
            ]
        )
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def post(data):
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        f.write(data)
        path = f.name
    p = subprocess.run(
        [
            "curl",
            "-s",
            "-w",
            "\n%{http_code}",
            "-F",
            f"file=@{path}",
            "http://127.0.0.1:8000/upload/salary-xlsx",
        ],
        capture_output=True,
        text=True,
    )
    body, _, code = p.stdout.rpartition("\n")
    return int(code), json.loads(body)


def state():
    with engine.connect() as c:
        t = c.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='salaryregister2030'"
            )
        ).scalar()
        n = (
            c.execute(text("SELECT COUNT(*) FROM salaryregister2030")).scalar()
            if t
            else None
        )
        m = c.execute(
            text("SELECT COUNT(*) FROM employee_master WHERE personnel_area='TESTAREA'")
        ).scalar()
        return {"table_exists": bool(t), "rows": n, "master_rows": m}


try:
    code, r = post(synthetic(3))
    d = r.get("detail", r)
    print(
        f"B) 3/40 blank (7.5%): HTTP {code} status={d.get('status')} rejected={d.get('rejected_count')} | DB after: {state()}"
    )
    print("   message:", d.get("message"))
    code2, r2 = post(synthetic(1))
    print(
        f"B) 1/40 blank (2.5%): HTTP {code2} status={r2.get('status')} processed={r2.get('total_rows_processed')} rejected={r2.get('rejected_count')} "
        f"{[(x['excel_row'], x['column'], x['reason']) for x in r2.get('rejected_rows', [])]} | DB after: {state()}"
    )
finally:
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS salaryregister2030"))
        c.execute(text("DELETE FROM employee_master WHERE personnel_area = 'TESTAREA'"))
    print("   cleanup ->", state())
