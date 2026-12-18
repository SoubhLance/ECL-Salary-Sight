"""Scratch: ee_pf_cont_arr collision + first-file typing risk. Uses the real
main.normalize_header / main.infer_sql_type (fastapi and db stubbed by verify.py's header)."""

import os
import collections
import io

exec(
    open(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify.py"),
        encoding="utf-8",
    )
    .read()
    .split("# --- 1. value conversion")[0]
)
import pandas as pd

DS = os.environ.get("DATASET_DIR", r"D:\ECL-Salary-Sight\Dataset")
ORDER = [
    "SalReg0424Final",
    "SALREGFINAL052024",
    "SALREGFINAL062024",
    "SALREGFINAL072024",
    "SALREGFINAL082024",
    "SalReg0924Final",
    "SALREG112024",
    "SalReg1224Final",
    "SalReg0125Final",
    "SalReg0225Final",
    "SalReg0325Final",
]


def load(stem):
    b = open(os.path.join(DS, stem + ".XLSX"), "rb").read()
    raw = pd.read_excel(io.BytesIO(b), header=None, dtype=object, keep_default_na=False)
    headers = ["" if h is None else str(h) for h in raw.iloc[0].tolist()]
    df = raw.iloc[1:].reset_index(drop=True)
    df.columns = range(df.shape[1])
    mi = headers.index("Month")
    p = pd.to_datetime(df[mi], format="mixed", errors="coerce")
    m = p.isna()
    if m.any():
        p[m] = pd.to_datetime(df[mi][m], format="%B %Y", errors="coerce")
    return headers, df[~p.isna()].reset_index(drop=True)


def same(a, b):
    if main.is_number(a) and main.is_number(b):
        return float(a) == float(b)
    return a == b


def nonzero(v):
    return not (main.is_number(v) and v == 0) and not main.is_blank(v)


print("=== 1. ee_pf_cont_arr collision ===")
names_typing = {}
frames = {}
for stem in ORDER:
    headers, df = load(stem)
    frames[stem] = (headers, df)
    spell = [
        (i, h)
        for i, h in enumerate(headers)
        if main.normalize_header(h) == "ee_pf_cont_arr"
    ]
    if len(spell) < 2:
        print(f"  {stem}: {spell if spell else 'neither spelling'}")
        continue
    (ia, ha), (ib, hb) = spell
    a, b = df[ia], df[ib]
    pn = df[headers.index("Person No")]
    eq = [same(x, y) for x, y in zip(a, b)]
    print(
        f"  {stem}: {ha!r} @ col {ia} (Excel col {ia + 1}), {hb!r} @ col {ib} (Excel col {ib + 1}); rows={len(df)}"
    )
    print(f"     identical rows: {sum(eq)}, differing: {len(eq) - sum(eq)}")
    print(
        f"     {ha!r}: all zero={not any(nonzero(v) for v in a)}, non-zero rows={sum(nonzero(v) for v in a)}, types={dict(collections.Counter(type(v).__name__ for v in a))}"
    )
    print(
        f"     {hb!r}: all zero={not any(nonzero(v) for v in b)}, non-zero rows={sum(nonzero(v) for v in b)}, types={dict(collections.Counter(type(v).__name__ for v in b))}"
    )
    both_nz = sum(nonzero(x) and nonzero(y) for x, y in zip(a, b))
    only_a = sum(nonzero(x) and not nonzero(y) for x, y in zip(a, b))
    only_b = sum(nonzero(y) and not nonzero(x) for x, y in zip(a, b))
    print(
        f"     of differing rows: only {ha!r} non-zero={only_a}, only {hb!r} non-zero={only_b}, both non-zero and different={both_nz - sum(e and nonzero(x) for e, x in zip(eq, a))}"
    )
    diff_idx = [i for i, e in enumerate(eq) if not e][:5]
    for i in diff_idx:
        print(f"       Person No {pn[i]}: {ha!r}={a[i]!r}  {hb!r}={b[i]!r}")

print("\n=== 2. first-file typing risk (new inference, month order) ===")
created = {}  # (year, name) -> (type, file)
flagged = {}
for stem in ORDER:
    headers, df = frames[stem]
    year = (
        "2025"
        if stem.startswith(("SalReg0125", "SalReg0225", "SalReg0325"))
        else "2024"
    )
    # positional names as build_column_names would give, ignoring the collision error
    seen = collections.Counter()
    for i, h in enumerate(headers):
        base = main.normalize_header(h)
        if not base:
            name = f"unnamed_{i}"
        else:
            seen[h] += 1
            name = base if seen[h] == 1 else f"{base}_{seen[h]}"
        col = df[i]
        key = (year, name)
        if key not in created:
            created[key] = (main.infer_sql_type(col, name), stem)
            continue
        t, origin = created[key]
        if ("CHAR" in t or "TEXT" in t) and key not in flagged:
            nums = [v for v in col if main.is_number(v)]
            if nums and name not in main.ID_COLUMNS:
                flagged[key] = (t, origin, stem, nums[0], len(nums), len(col))
        if ("CHAR" in t or "TEXT" in t) and name in main.ID_COLUMNS:
            pass  # IDs are VARCHAR by design and arrive as ints

if not flagged:
    print("  none")
for (year, name), (t, origin, stem, sample, n, rows) in sorted(flagged.items()):
    print(
        f"  salaryregister{year}.{name}: {t} created by {origin}; first number in {stem} ({n}/{rows} rows numeric), sample={sample!r}"
    )
# also: text columns whose *creating* file already mixes numbers and text
print("  (ID columns excluded: VARCHAR by design, ints converted with str(int(v)))")
