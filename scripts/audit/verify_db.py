"""Verify the ingested DB against the Excel files read directly with openpyxl.

Run from Backend/ with PYTHONPATH=. and the venv python. Read-only except the
SHOW WARNINGS probe, which runs inside a transaction that is rolled back.
"""

import collections
from decimal import Decimal

import openpyxl
from sqlalchemy import text

from db import engine, SessionLocal
from db_utils import insert_salary_register

DS = "D:/ECL-Salary-Sight/Dataset/"
FILES = [
    ("2024-04", "SalReg0424Final"),
    ("2024-05", "SALREGFINAL052024"),
    ("2024-06", "SALREGFINAL062024"),
    ("2024-07", "SALREGFINAL072024"),
    ("2024-08", "SALREGFINAL082024"),
    ("2024-09", "SalReg0924Final"),
    ("2024-11", "SALREG112024"),
    ("2024-12", "SalReg1224Final"),
    ("2025-01", "SalReg0125Final"),
    ("2025-02", "SalReg0225Final"),
    ("2025-03", "SalReg0325Final"),
]
MONEY = [
    ("Basic Pay", "basic_pay"),
    ("Gross salary", "gross_salary"),
    ("Net Pay", "net_pay"),
]
ZERO_COL = ("House Rent Allowance", "house_rent_allowance")
EE = ("EE PF Cont Arr", "Ee PF cont Arr")


def excel_stats(stem):
    ws = openpyxl.load_workbook(
        DS + stem + ".XLSX", read_only=True, data_only=True
    ).worksheets[0]
    rows = ws.iter_rows(values_only=True)
    hdr = list(next(rows))
    ix = {h: i for i, h in reversed(list(enumerate(hdr)))}  # first occurrence wins
    st = {
        "rows": 0,
        "sums": collections.defaultdict(Decimal),
        "zeros": 0,
        "remarks_blank": 0,
        "ee": collections.Counter(),
        "headers": set(h for h in hdr if h),
    }
    for r in rows:
        m = r[ix["Month"]]
        if m is None or (isinstance(m, str) and not m.strip()):
            continue  # Jan-25 footer rows (rejected by the app)
        st["rows"] += 1
        for h, _ in MONEY:
            st["sums"][h] += Decimal(str(r[ix[h]]))
        if r[ix[ZERO_COL[0]]] == 0:
            st["zeros"] += 1
        rem = r[ix["Remarks"]]
        if isinstance(rem, str) and not rem.strip():
            st["remarks_blank"] += 1
        for h in EE:
            if h in ix and r[ix[h]] != 0:
                st["ee"][h] += 1
    return st


results = []
with engine.connect() as c:
    for ym, stem in FILES:
        ex = excel_stats(stem)
        t = f"salaryregister{ym[:4]}"
        m = {"m": ym + "-01"}
        cols = {r[0] for r in c.execute(text(f"SHOW COLUMNS FROM {t}"))}
        db = (
            c.execute(
                text(
                    "SELECT COUNT(*) n, SUM(basic_pay) b, SUM(gross_salary) g, SUM(net_pay) np, "
                    "SUM(house_rent_allowance = 0.00) z, SUM(house_rent_allowance IS NULL) zn, "
                    "SUM(remarks = '') rb, SUM(remarks IS NULL) rn, "
                    "SUM(ee_pf_cont_arr <> 0) ee"
                    + (
                        ", SUM(ee_pf_cont_arr_alt <> 0) alt, SUM(ee_pf_cont_arr_alt IS NULL) altnull"
                        if "ee_pf_cont_arr_alt" in cols
                        else ""
                    )
                    + f" FROM {t} WHERE month_year = :m"
                ),
                m,
            )
            .mappings()
            .one()
        )
        results.append((ym, ex, dict(db)))

print("=== Per month: DB vs Excel ===")
hdr = f"{'month':8} {'rows xl/db':>13} {'Basic Pay xl = db':>32} {'Gross salary xl = db':>34} {'Net Pay xl = db':>32} {'HRA zeros xl/db':>16} {'Remarks blank xl/db (NULL)':>27} {'ee_pf / _alt':>14}"
print(hdr)
tot_xl = tot_db = 0
all_ok = True
for ym, ex, db in results:
    sums_ok = all(
        ex["sums"][h] == db[k]
        for (h, k) in [(MONEY[0][0], "b"), (MONEY[1][0], "g"), (MONEY[2][0], "np")]
    )
    ok = (
        ex["rows"] == db["n"]
        and sums_ok
        and ex["zeros"] == db["z"]
        and db["zn"] == 0
        and ex["remarks_blank"] == db["rb"]
        and db["rn"] == 0
        and ex["ee"][EE[0]] == db["ee"]
        and ex["ee"][EE[1]] == (db.get("alt") or 0)
    )
    all_ok &= ok
    tot_xl += ex["rows"]
    tot_db += db["n"]
    alt = (
        f"{db['alt']}"
        if "alt" in db and db["alt"] is not None and EE[1] in ex["headers"]
        else "-"
    )
    print(
        f"{ym:8} {ex['rows']:>6}/{db['n']:<6} "
        f"{str(ex['sums']['Basic Pay']):>15} = {str(db['b']):<15} "
        f"{str(ex['sums']['Gross salary']):>16} = {str(db['g']):<16} "
        f"{str(ex['sums']['Net Pay']):>15} = {str(db['np']):<15} "
        f"{ex['zeros']:>7}/{db['z']:<7} "
        f"{ex['remarks_blank']:>9}/{db['rb']:<6}({db['rn']}) "
        f"{db['ee']:>5} / {alt:<3} {'OK' if ok else 'MISMATCH'}"
    )
print(f"TOTAL rows: Excel {tot_xl}, DB {tot_db}  (expected 58047)")

print("\n=== NULLs in DECIMAL columns ===")
with engine.connect() as c:
    for t in ("salaryregister2024", "salaryregister2025"):
        dec_cols = (
            c.execute(
                text(
                    "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = :t AND DATA_TYPE = 'decimal'"
                ),
                {"t": t},
            )
            .scalars()
            .all()
        )
        months = (
            c.execute(text(f"SELECT DISTINCT month_year FROM {t} ORDER BY 1"))
            .scalars()
            .all()
        )
        stems = dict(FILES)
        null_in_present, null_in_absent, cells = 0, 0, 0
        for mth in months:
            ym = mth.strftime("%Y-%m")
            hdrs = next(
                openpyxl.load_workbook(DS + stems[ym] + ".XLSX", read_only=True)
                .worksheets[0]
                .iter_rows(max_row=1, values_only=True)
            )
            import main  # noqa: E402 (naming rules of the app, no DB access)

            present = set(main.build_column_names(list(hdrs)))
            parts = ", ".join(f"SUM(`{col}` IS NULL)" for col in dec_cols)
            nulls = c.execute(
                text(f"SELECT {parts} FROM {t} WHERE month_year = :m"), {"m": mth}
            ).one()
            n = c.execute(
                text(f"SELECT COUNT(*) FROM {t} WHERE month_year = :m"), {"m": mth}
            ).scalar()
            for col, k in zip(dec_cols, nulls):
                k = int(k or 0)
                if col in present:
                    null_in_present += k
                    cells += n
                else:
                    null_in_absent += k
                    assert k == n, (t, mth, col, k, n)
        print(
            f"  {t}: {len(dec_cols)} DECIMAL columns; NULLs where the month's file HAS the column: "
            f"{null_in_present} (of {cells:,} cells); NULLs only where the file lacks the column: {null_in_absent:,}"
        )

print("\n=== SHOW WARNINGS after an upsert (rolled back) ===")
s = SessionLocal()
try:
    row = (
        s.execute(
            text(
                "SELECT * FROM salaryregister2025 WHERE month_year = '2025-03-01' LIMIT 1"
            )
        )
        .mappings()
        .one()
    )
    rec = {k: v for k, v in row.items() if k not in ("created_at", "updated_at")}
    rec["month_year"] = rec["month_year"].isoformat()
    rec = {
        k: ("" if v is None else v) for k, v in rec.items()
    }  # columns absent from Mar-25 are NULL in the DB
    rec = {k: v for k, v in rec.items() if v != "" or k in ("remarks",)}
    out = insert_salary_register("salaryregister2025", [rec], session=s)
    w = s.execute(text("SHOW WARNINGS")).all()
    print(
        f"  row-alias upsert (app code, {len(rec)} columns): rejected={out['rejected_rows']}, SHOW WARNINGS -> {w or 'none'}"
    )
    s.execute(
        text(
            "INSERT INTO salaryregister2025 (person_no, personnel_area, month_year, remarks) "
            "VALUES (:p, :a, :m, :r) ON DUPLICATE KEY UPDATE remarks = VALUES(remarks)"
        ),
        {
            "p": rec["person_no"],
            "a": rec["personnel_area"],
            "m": rec["month_year"],
            "r": rec["remarks"],
        },
    )
    w2 = s.execute(text("SHOW WARNINGS")).all()
    print(f"  control: old VALUES(col) form on the same row -> {w2 or 'none'}")
finally:
    s.rollback()
    s.close()
print("\nALL MONTH CHECKS OK" if all_ok else "\nSOME MONTH CHECKS FAILED")
