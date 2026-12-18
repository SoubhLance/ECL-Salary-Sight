"""employee_master checks after the (person_no, personnel_area) key change.

1. Row count == distinct (person_no, personnel_area) across all salary tables.
2. For every pair, master fields == the latest month's row in the salary tables
   (5 sample people printed, plus totals). Prints IDs and match results only,
   never field values (PII).
Usage (from Backend/, PYTHONPATH=.):  master_checks.py [checksum]
  'checksum' prints only a fingerprint of the table (for the rollback test).
"""

import hashlib
import sys

from sqlalchemy import text

from db import engine

MASTER_FIELDS = [
    "employee_name",
    "designation",
    "for_period",
    "personnel_sub_area",
    "employee_group",
    "employee_sub_group",
    "pay_scale_type",
    "pay_scale_area",
    "pay_scale_group",
    "pay_scale_level",
    "bank_account_number",
    "ifsc_code",
    "pf_number",
    "aadhar_no",
    "pan_no",
    "profit_center",
    "cost_center",
]


def fingerprint(c):
    cols = [r[0] for r in c.execute(text("SHOW COLUMNS FROM employee_master"))]
    h = hashlib.sha256()
    n = 0
    for row in c.execute(
        text(
            f"SELECT {', '.join(f'`{x}`' for x in cols)} FROM employee_master ORDER BY person_no, personnel_area"
        )
    ):
        h.update(repr(tuple(row)).encode())
        n += 1
    checksum = c.execute(text("CHECKSUM TABLE employee_master")).one()[1]
    months = dict(
        c.execute(
            text(
                "SELECT DATE_FORMAT(month_year, '%Y-%m'), COUNT(*) FROM employee_master GROUP BY 1 ORDER BY 1"
            )
        ).all()
    )
    return {
        "rows": n,
        "sha256_all_columns_incl_updated_at": h.hexdigest()[:16],
        "CHECKSUM TABLE": checksum,
        "max_updated_at": str(
            c.execute(text("SELECT MAX(updated_at) FROM employee_master")).scalar()
        ),
        "rows_by_month_year": months,
    }


with engine.connect() as c:
    if sys.argv[1:] == ["checksum"]:
        print(fingerprint(c))
        sys.exit(0)

    tables = ["salaryregister2024", "salaryregister2025"]
    latest = {}  # (person, area) -> (month, {field: value})
    present_fields = {}
    for t in tables:
        cols = {r[0] for r in c.execute(text(f"SHOW COLUMNS FROM {t}"))}
        fields = [f for f in MASTER_FIELDS if f in cols]
        present_fields[t] = fields
        q = f"SELECT person_no, personnel_area, month_year, {', '.join(f'`{f}`' for f in fields)} FROM {t}"
        for row in c.execute(text(q)).mappings():
            k = (row["person_no"], row["personnel_area"])
            if k not in latest or row["month_year"] > latest[k][0]:
                latest[k] = (row["month_year"], {f: row[f] for f in fields})

    master = {
        (r["person_no"], r["personnel_area"]): r
        for r in c.execute(text("SELECT * FROM employee_master")).mappings()
    }
    print(
        f"1. employee_master rows = {len(master)}; distinct (person_no, personnel_area) in salary tables = {len(latest)}; "
        f"{'EQUAL' if len(master) == len(latest) and set(master) == set(latest) else 'DIFFERENT'}"
    )

    mismatch_pairs = 0
    mismatch_fields = {}
    null_in_salary = {}
    for k, (month, vals) in latest.items():
        m = master.get(k)
        bad = []
        if m is None or m["month_year"] != month:
            bad.append("month_year")
        for f, v in vals.items():
            if v is None:
                null_in_salary[f] = null_in_salary.get(f, 0) + 1
                continue  # column absent from that month's file: not sent to master
            if m is None or m[f] != v:
                bad.append(f)
        if bad:
            mismatch_pairs += 1
            for f in bad:
                mismatch_fields[f] = mismatch_fields.get(f, 0) + 1
    compared = sorted(set(present_fields[tables[0]]) | set(present_fields[tables[1]]))
    print(
        f"2. pairs whose master row != their latest month (month_year + {len(compared)} fields): {mismatch_pairs} of {len(latest)}"
    )
    if mismatch_fields:
        print("   mismatching fields:", mismatch_fields)
    print(
        "   fields never in any salary table (always NULL in master):",
        [f for f in MASTER_FIELDS if f not in compared],
    )
    if null_in_salary:
        print(
            "   latest-month cells that are NULL in the salary table (column absent from that month's file; skipped):",
            null_in_salary,
        )

    # 5 samples: earliest leaver, a person in 2 areas, a Mar-25 person, a Jan-25-only month, a mid-year one
    by_month = {}
    for k, (month, _) in latest.items():
        by_month.setdefault(month, []).append(k)
    persons = {}
    for k in latest:
        persons.setdefault(k[0], []).append(k[1])
    multi = [p for p, areas in persons.items() if len(areas) > 1]
    months = sorted(by_month)
    samples = [
        sorted(by_month[months[0]])[0],
        sorted(by_month[months[-1]])[0],
        sorted(by_month[months[len(months) // 2]])[0],
    ]
    if multi:
        samples += [(multi[0], a) for a in sorted(persons[multi[0]])[:2]]
    for k in samples[:5]:
        month, vals = latest[k]
        m = master[k]
        same = (
            all(v is None or m[f] == v for f, v in vals.items())
            and m["month_year"] == month
        )
        print(
            f"   sample person_no={k[0]} area={k[1]}: latest salary month {month}, master month_year {m['month_year']}, "
            f"{len(vals)} fields -> {'MATCH' if same else 'MISMATCH'}"
        )
    print(f"   people in more than one area: {len(multi)}")
