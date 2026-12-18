"""Scratch verification for Stage 1.5. NOT committed.

Stubs only `fastapi` and `db` (not installed / no DB server); every function under
test is the real code from Backend/main.py and Backend/db_utils.py.
"""

import sys
import types
import collections
import os

BACKEND = r"D:\ECL-Salary-Sight\Backend"
sys.path.insert(0, BACKEND)

# --- stubs -------------------------------------------------------------------
fa = types.ModuleType("fastapi")


class _App:
    def __init__(self, *a, **k):
        pass

    def add_middleware(self, *a, **k):
        pass

    def _deco(self, *a, **k):
        return lambda f: f

    get = post = _deco


class HTTPException(Exception):
    def __init__(self, status_code, detail=None):
        self.status_code, self.detail = status_code, detail


fa.FastAPI, fa.HTTPException = _App, HTTPException
fa.UploadFile = object
fa.File = lambda *a, **k: None
fa.Response = object
cors = types.ModuleType("fastapi.middleware.cors")
cors.CORSMiddleware = object
sys.modules.update(
    {
        "fastapi": fa,
        "fastapi.middleware": types.ModuleType("m"),
        "fastapi.middleware.cors": cors,
    }
)
dbm = types.ModuleType("db")
dbm.SessionLocal = None
dbm.engine = None
sys.modules["db"] = dbm

import numpy as np
import pandas as pd
import main
import db_utils
from db_utils import convert_value, RowRejected

# --- 1. value conversion -------------------------------------------------------
print("=== 1. convert_value ===")
inputs = [0, "0", 0.0, "0.00", np.int64(0), 107278.95, "", "  ", None]


def show(col, v, t):
    try:
        r = convert_value(col, v.item() if isinstance(v, np.generic) else v, t)
        return f"{type(r).__name__} {r!r}"
    except RowRejected as e:
        return f"REJECT ({e.reason})"
    except ValueError as e:
        return f"ERROR ({e})"


for v in inputs:
    print(
        f"  {v!r:>20} ({type(v).__name__:>7}) | DECIMAL(15,2): {show('basic_pay', v, 'DECIMAL(15,2)'):<45} | TEXT: {show('remarks', v, 'TEXT')}"
    )
print(
    "  (np.int64 is passed through .item(), as json_safe_records does; raw np.int64 direct:",
    show("basic_pay", np.int64(0), "DECIMAL(15,2)"),
    ")",
)
print("  IDs:")
for col, v in [
    ("person_no", 123456),
    ("person_no", np.int64(128679)),
    ("bank_account_number", 12345678),
    ("aadhar_no", 98765432),
    ("pf_number", "0012345"),
    ("pf_number", 1234567.0),
    ("person_no", ""),
    ("bank_account_number", ""),
]:
    print(f"    {col:<20} {v!r:>22} -> {show(col, v, 'VARCHAR(100)')}")

# --- 1b. a number in a text column is stored as written --------------------------
print("  Numbers in text columns (stored as written, no 2-decimal reformat):")
for col, t, v, want in [
    ("pay_scale_type", "TEXT", 3, "3"),
    ("for_period", "TEXT", 202501, "202501"),
    ("for_period", "TEXT", np.int64(202501), "202501"),
    ("cf_rh_arr", "VARCHAR(255)", 0, "0"),
    ("cf_rh_arr", "VARCHAR(255)", 12.5, "12.5"),
    ("cf_rh_arr", "VARCHAR(255)", 107278.95, "107278.95"),
    ("remarks", "TEXT", "03", "03"),
]:
    got = convert_value(col, v.item() if isinstance(v, np.generic) else v, t)
    status = "OK" if got == want else "FAIL"
    print(f"    [{status}] {col:<15} {t:<13} {v!r:>18} -> {got!r}")
    assert got == want, (col, v, got, want)

# --- 2. json_safe_records refuses NaN ------------------------------------------
print("\n=== 2. json_safe_records ===")
print(
    "  ok:",
    main.json_safe_records(pd.DataFrame({"a": [np.int64(0), ""], "b": ["", "x"]})),
)
try:
    main.json_safe_records(pd.DataFrame({"a": [1.0, np.nan]}))
except ValueError as e:
    print("  NaN ->", e)


# --- 3. dry run: read + reject + infer (same steps as the handler) -------------
def dry_run(path):
    with open(path, "rb") as f:
        df = main.read_salary_excel(f.read())
    raw_month = df["month_year"].copy()
    parsed = pd.to_datetime(df["month_year"], format="mixed", errors="coerce")
    mask = parsed.isna()
    if mask.any():
        parsed[mask] = pd.to_datetime(raw_month[mask], format="%B %Y", errors="coerce")
        mask = parsed.isna()
    rejected = [(int(i) + 2, raw_month[i]) for i in df.index[mask]]
    kept = df[~mask]
    types_ = {c: main.infer_sql_type(kept[c], c) for c in kept.columns}
    return df, kept, rejected, types_


DS = r"D:\ECL-Salary-Sight\Dataset"
for name in ["SalReg0325Final.XLSX", "SalReg0125Final.XLSX"]:
    df, kept, rejected, t = dry_run(os.path.join(DS, name))
    print(
        f"\n=== 3. dry run {name}: rows={len(df)} rejected={len(rejected)} kept={len(kept)} cols={len(df.columns)}"
    )
    print("  rejected (excel_row, raw month):", rejected)
    print("  NaN/None cells in kept frame:", int(kept.isna().sum().sum()))
    r = kept["remarks"]
    print(
        f"  remarks: '' = {(r == '').sum()}, NULL/NaN = {int(r.isna().sum())}, non-blank = {(r != '').sum()}, type={t['remarks']}"
    )
    print(
        f"  cf_rh_arr: {t['cf_rh_arr']}, '' = {(kept['cf_rh_arr'] == '').sum()} of {len(kept)}"
    )
    for c in ["cf_others_arr", "cf_others_arr_2"]:
        print(
            f"  {c}: exists={c in kept.columns}, type={t.get(c)}, values={dict(collections.Counter(map(repr, kept[c])).most_common(2))}"
        )
    for c in [
        "person_no",
        "bank_account_number",
        "pf_number",
        "aadhar_no",
        "personnel_area",
        "month_year",
    ]:
        print(f"  {c}: {t[c]}  sample={kept[c].iloc[0]!r}")
    for c in ["for_period", "pay_scale_type"]:
        print(f"  {c}: {t[c]}  sample={kept[c].iloc[0]!r}")
    dec = [c for c, v in t.items() if v == "DECIMAL(15,2)"]
    whole = [c for c in dec if all(isinstance(v, int) for v in kept[c])]
    allow = [c for c in dec if "allow" in c][:6]
    print(f"  DECIMAL(15,2) columns: {len(dec)}; allowance sample: {allow}")
    print(
        f"  DECIMAL columns holding only whole numbers: {len(whole)}, e.g. {whole[:5]}"
    )
    print("  type counts:", dict(collections.Counter(t.values())))
    if "unnamed_203" in t:
        print("  unnamed_203:", t["unnamed_203"])
    # Convert every kept row the way insert_salary_register would, against the inferred types
    recs = main.json_safe_records(kept)
    rej = collections.Counter()
    for rec in recs:
        try:
            db_utils.clean_record(rec, t)
        except RowRejected as e:
            rej[(e.column, e.reason)] += 1
    print("  rows rejected by value conversion against these types:", dict(rej) or 0)
    sample = db_utils.clean_record(recs[0], t)
    print(
        "  row 1 cleaned sample:",
        {
            k: sample[k]
            for k in [
                "person_no",
                "basic_pay",
                "ida",
                "remarks",
                "cf_rh_arr",
                "cf_others_arr",
                "aadhar_no",
            ]
        },
    )

# --- 0b. route annotations resolve (FastAPI evaluates them at startup) ----------
print("\n=== 0b. upload route annotations ===")
print("  ", {k: getattr(v, "__name__", v) for k, v in main.upload_salary_xlsx.__annotations__.items()})

# --- 4. header overrides + collision scan on all 11 files -----------------------
print("\n=== 4. header overrides / collision scan (all 11 files) ===")
# Unit checks on build_column_names
assert main.build_column_names(["Ee PF cont Arr", "EE PF Cont Arr"]) == ["ee_pf_cont_arr_alt", "ee_pf_cont_arr"]
assert main.build_column_names(["EE PF Cont Arr", "Ee PF cont Arr"]) == ["ee_pf_cont_arr", "ee_pf_cont_arr_alt"]
assert main.build_column_names(["CF Others Arr", "X", "CF Others Arr"]) == ["cf_others_arr", "x", "cf_others_arr_2"]
for bad in (["EE PF Cont Arr", "ee pf cont arr"], ["Ee PF cont Arr", "EE PF Cont Arr Alt"], ["Basic Pay", "basic pay"]):
    try:
        main.build_column_names(bad)
        raise AssertionError(f"no collision raised for {bad}")
    except main.HeaderCollisionError as e:
        print(f"  still raises for {bad}: {e.collisions}")
print("  unit checks: order-independent override, _2 duplicate rule, other collisions raise -> OK")

ORDER = ["SalReg0424Final", "SALREGFINAL052024", "SALREGFINAL062024", "SALREGFINAL072024",
         "SALREGFINAL082024", "SalReg0924Final", "SALREG112024", "SalReg1224Final",
         "SalReg0125Final", "SalReg0225Final", "SalReg0325Final"]
EXPECT = {"SALREGFINAL062024": (557, 1), "SalReg1224Final": (789, 2), "SalReg0225Final": (536, 5)}
collisions = 0
for stem in ORDER:
    path = os.path.join(DS, stem + ".XLSX")
    try:
        with open(path, "rb") as f:
            df = main.read_salary_excel(f.read())
    except main.HeaderCollisionError as e:
        collisions += 1
        print(f"  {stem}: COLLISION {e.collisions}")
        continue
    raw_hdr = pd.read_excel(path, header=None, nrows=1, dtype=object).iloc[0].tolist()
    kept = df[pd.to_datetime(df["month_year"], format="%B %Y", errors="coerce").notna()]
    nz = lambda c: int(sum(1 for v in kept[c] if main.is_number(v) and v != 0))
    has_alt = "ee_pf_cont_arr_alt" in kept.columns
    main_raw = raw_hdr[list(df.columns).index("ee_pf_cont_arr")]
    line = f"  {stem}: ee_pf_cont_arr <- {main_raw!r} non-zero={nz('ee_pf_cont_arr')}"
    if has_alt:
        alt_raw = raw_hdr[list(df.columns).index("ee_pf_cont_arr_alt")]
        line += f" | ee_pf_cont_arr_alt <- {alt_raw!r} non-zero={nz('ee_pf_cont_arr_alt')}"
    else:
        line += " | ee_pf_cont_arr_alt: absent"
    print(line)
    assert main_raw == "EE PF Cont Arr"
    if stem in EXPECT:
        assert has_alt and (nz("ee_pf_cont_arr"), nz("ee_pf_cont_arr_alt")) == EXPECT[stem], stem
    else:
        assert not has_alt, stem
print(f"  collisions raised: {collisions}")
assert collisions == 0

# --- 4b. in files without the lowercase spelling, every name is what it was without overrides
saved = dict(main.HEADER_OVERRIDES)
for stem in ORDER:
    if stem in EXPECT:
        continue
    hdr = pd.read_excel(os.path.join(DS, stem + ".XLSX"), header=None, nrows=1, dtype=object, keep_default_na=False).iloc[0].tolist()
    with_ov = main.build_column_names(hdr)
    main.HEADER_OVERRIDES.clear()
    without = main.build_column_names(hdr)
    main.HEADER_OVERRIDES.update(saved)
    assert with_ov == without, stem
print("  8 files without 'Ee PF cont Arr': all column names identical with and without overrides -> OK")
