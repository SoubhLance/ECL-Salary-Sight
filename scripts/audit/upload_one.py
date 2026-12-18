"""Upload one dataset file via POST /upload/salary-xlsx and report.

Usage: upload_one.py <stem> <expected_file_rows> <YYYY-MM-01>
Exit 0 = as expected; 1 = stop (unexpected status / rejection / count mismatch).
Run from Backend/ with the venv python (uses the app's db engine for the count).
"""

import json
import subprocess
import sys
import time

from sqlalchemy import text

from db import engine

DS = r"D:\ECL-Salary-Sight\Dataset"
stem, file_rows, month = sys.argv[1], int(sys.argv[2]), sys.argv[3]
path = f"{DS}\\{stem}.XLSX"

t0 = time.time()
out = subprocess.run(
    [
        "curl",
        "-s",
        "-w",
        "\n%{http_code}",
        "--max-time",
        "1800",
        "-F",
        f"file=@{path}",
        "http://127.0.0.1:8000/upload/salary-xlsx",
    ],
    capture_output=True,
    text=True,
)
body, _, code = out.stdout.rpartition("\n")
secs = time.time() - t0
code = int(code or 0)
try:
    r = json.loads(body)
except Exception:
    print(f"{stem}: HTTP {code} in {secs:.0f}s, non-JSON body: {body[:500]}")
    sys.exit(1)

if code not in (200, 207):
    print(f"{stem}: HTTP {code} in {secs:.0f}s\n{json.dumps(r, indent=1)[:3000]}")
    sys.exit(1)

rejected = r.get("rejected_rows", [])
reasons = {}
for x in rejected:
    reasons.setdefault((x["column"], x["reason"]), []).append(x["excel_row"])
processed = r["total_rows_processed"]
years = {
    y: (v["status"], v["rows"], v.get("rejected_rows", 0))
    for y, v in r["years_processed"].items()
}

# DB count for this file's month
with engine.connect() as c:
    db_rows = c.execute(
        text(f"SELECT COUNT(*) FROM salaryregister{month[:4]} WHERE month_year = :m"),
        {"m": month},
    ).scalar()
print(
    f"{stem}: HTTP {code} status={r['status']} in {secs:.0f}s | rows in file={r['total_rows_in_file']} "
    f"(expected {file_rows}) processed={processed} rejected={r['rejected_count']} "
    f"employees_synced={r['employees_synced']} years={years} | DB rows for {month}={db_rows}"
)
for (col, reason), rows in reasons.items():
    print(f"   rejected: {len(rows)} x {col}: {reason} at Excel rows {rows}")

ok = (
    r["total_rows_in_file"] == file_rows
    and processed + r["rejected_count"] == file_rows
    and db_rows == processed
)
jan_footer = (
    stem == "SalReg0125Final"
    and r["rejected_count"] == 4
    and set(reasons) == {("month_year", "unparseable date")}
)
if r["rejected_count"] and not jan_footer:
    ok = False
if stem == "SalReg0125Final" and not jan_footer:
    ok = False
sys.exit(0 if ok else 1)
