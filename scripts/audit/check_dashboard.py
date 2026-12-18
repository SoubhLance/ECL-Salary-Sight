"""Check /dashboard endpoints against values computed independently.

- summary gross/net == sum of the 11 per-month DB totals printed by verify_db.py
  (which verify_db.py already proved equal to Excel, to the paisa)
- headcount == COUNT(DISTINCT person_no) across both year tables (direct SQL)
- monthly: 12 entries Apr->Mar, Oct-24 null, other months == verify_db's month totals
Usage (from Backend/, PYTHONPATH=.):  check_dashboard.py <verify_db_output.txt> [base_url]
"""

import json
import re
import subprocess
import sys
from decimal import Decimal

from sqlalchemy import text

from db import engine

verify_out, base = (
    sys.argv[1],
    (sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"),
)


def get(path):
    p = subprocess.run(
        ["curl", "-s", "-w", "\n%{http_code} %{size_download}", base + path],
        capture_output=True,
        text=True,
    )
    body, _, tail = p.stdout.rpartition("\n")
    code, size = tail.split()
    return int(code), json.loads(body), int(size)


# verify_db per-month lines: "2024-04    5224/5224   B = B   G = G   N = N ..."
month_tot = {}
for line in open(verify_out, encoding="utf-8"):
    m = re.match(
        r"^(\d{4}-\d{2})\s+\d+/\d+\s+(\S+) = \S+\s+(\S+) = \S+\s+(\S+) = \S+", line
    )
    if m:
        month_tot[m.group(1)] = {
            "gross": Decimal(m.group(3)),
            "net": Decimal(m.group(4)),
        }
assert len(month_tot) == 11, month_tot.keys()
exp_gross = sum(v["gross"] for v in month_tot.values())
exp_net = sum(v["net"] for v in month_tot.values())
with engine.connect() as c:
    exp_head = c.execute(text("SELECT COUNT(DISTINCT person_no) FROM (SELECT person_no, gross_salary FROM salaryregister2024 UNION ALL SELECT person_no, gross_salary FROM salaryregister2025) u WHERE gross_salary > 0")).scalar()
    exp_listed = c.execute(text("SELECT COUNT(DISTINCT person_no) FROM (SELECT person_no FROM salaryregister2024 UNION ALL SELECT person_no FROM salaryregister2025) u")).scalar()
    exp_ded = c.execute(
        text(
            "SELECT (SELECT SUM(total_deduction) FROM salaryregister2024) + (SELECT SUM(total_deduction) FROM salaryregister2025)"
        )
    ).scalar()

code, fys, size_fys = get("/dashboard/fys")
print(f"GET /dashboard/fys -> {code}, {size_fys} bytes: " + json.dumps(fys))
code, s, size_s = get("/dashboard/summary?fy=2024-25")
print(f"GET /dashboard/summary?fy=2024-25 -> {code}, {size_s} bytes: " + json.dumps(s))
code, mo, size_m = get("/dashboard/monthly?fy=2024-25")
print(f"GET /dashboard/monthly?fy=2024-25 -> {code}, {size_m} bytes")
for e in mo["months"]:
    print(
        f"   {e['label']:<9} gross={e['total_gross']}  avg_net/employee={e['avg_net_per_employee']}  headcount={e['headcount']}"
    )
print("   missing_months:", mo["missing_months"])

ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(f"  [{'OK' if cond else 'FAIL'}] {name}")


print("checks:")
check(
    f"summary total_gross {s['total_gross']} == sum of verify_db month gross {exp_gross}",
    Decimal(str(s["total_gross"])) == exp_gross,
)
check(
    f"summary total_net {s['total_net']} == sum of verify_db month net {exp_net}",
    Decimal(str(s["total_net"])) == exp_net,
)
check(
    f"summary total_deductions {s['total_deductions']} == direct SQL {exp_ded}",
    Decimal(str(s["total_deductions"])) == exp_ded,
)
check(f"headcount {s['headcount']} == people with gross > 0 {exp_head}", s["headcount"] == exp_head)
check(f"listed {s['listed']} == COUNT(DISTINCT person_no) across both tables {exp_listed}", s["listed"] == exp_listed)
check(
    "monthly has 12 entries Apr->Mar",
    [e["month"][5:] for e in mo["months"]]
    == ["04", "05", "06", "07", "08", "09", "10", "11", "12", "01", "02", "03"],
)
oct_ = [e for e in mo["months"] if e["month"] == "2024-10"][0]
check(
    "Oct-24 is null (not 0)",
    oct_["total_gross"] is None
    and oct_["avg_net_per_employee"] is None
    and oct_["headcount"] is None,
)
check(
    "other 11 months' gross == verify_db month gross",
    all(
        Decimal(str(e["total_gross"])) == month_tot[e["month"]]["gross"]
        for e in mo["months"]
        if e["month"] != "2024-10"
    ),
)
check(
    "sum of monthly gross == summary gross",
    sum(
        Decimal(str(e["total_gross"]))
        for e in mo["months"]
        if e["total_gross"] is not None
    )
    == Decimal(str(s["total_gross"])),
)
for path in [
    "/dashboard/summary?fy=2023-24",
    "/dashboard/monthly?fy=2023-24",
    "/dashboard/summary?fy=abc",
    "/dashboard/summary?fy=",
    "/dashboard/summary",
]:
    code, body, _ = get(path)
    print(f"  {path} -> {code} {body}")
print("ALL DASHBOARD CHECKS OK" if ok else "SOME DASHBOARD CHECKS FAILED")
