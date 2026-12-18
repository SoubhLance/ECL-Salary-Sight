import sys, os, io, collections, re
sys.argv = sys.argv[:1]
exec(open("verify.py", encoding="utf-8").read().split("# --- 1. value conversion")[0])  # stubs + imports
import old_main
import pandas as pd

DS = r"D:\ECL-Salary-Sight\Dataset"
ORDER = ["SalReg0424Final", "SALREGFINAL052024", "SALREGFINAL062024", "SALREGFINAL072024", "SALREGFINAL082024",
         "SalReg0924Final", "SALREG112024", "SalReg1224Final", "SalReg0125Final", "SalReg0225Final", "SalReg0325Final"]

def old_names(cols):
    out = []
    for c in cols:
        n = str(c).lower().strip()
        for a, b in [(" ","_"),("-","_"),(".","_"),("(",""),(")",""),("/","_"),("\\","_"),(":","_"),(";","_"),(",","_"),("'",""),('"',""),("&","and"),("%","percent"),("#","num"),("@","at"),("+","plus"),("*",""),("=",""),("<",""),(">",""),("?",""),("!",""),("$",""),("^",""),("|","_"),("[",""),("]",""),("{",""),("}","")]:
            n = n.replace(a, b)
        n = re.sub(r"_+", "_", n).strip("_")
        out.append({"name_of_employee": "employee_name", "basic": "basic_salary", "month": "month_year"}.get(n, n))
    return out

def months_ok(s):
    p = pd.to_datetime(s, format="mixed", errors="coerce")
    m = p.isna()
    if m.any():
        p[m] = pd.to_datetime(s[m], format="%B %Y", errors="coerce")
    return ~p.isna()

per_file_changes = collections.Counter(); per_file_total = 0
replay = {"old": {}, "new": {}}
collisions = {}
for stem in ORDER:
    b = open(os.path.join(DS, stem + ".XLSX"), "rb").read()
    year = "2025" if stem.startswith(("SalReg0125", "SalReg0225", "SalReg0325")) else "2024"
    # OLD: default read, old names, old inference on dtype of the filtered slice
    odf = pd.read_excel(io.BytesIO(b)); onames = old_names(odf.columns)
    odf.columns = range(len(odf.columns))
    ok = months_ok(odf[onames.index("month_year")])
    odf = odf[ok]
    otypes = [old_main.infer_sql_type(odf[i], onames[i]) for i in range(len(onames))]
    # NEW
    raw = pd.read_excel(io.BytesIO(b), header=None, dtype=object, keep_default_na=False)
    try:
        nnames = main.build_column_names(raw.iloc[0].tolist())
    except main.HeaderCollisionError as e:
        collisions[stem] = e.collisions
        nnames = None
    if nnames is None:
        # still type the columns (by position) for the per-file count
        nnames_for_typing = [main.normalize_header(str(h)) or f"unnamed_{i}" for i, h in enumerate(raw.iloc[0])]
    else:
        nnames_for_typing = nnames
    ndf = raw.iloc[1:].reset_index(drop=True); ndf.columns = range(ndf.shape[1])
    ndf = ndf[months_ok(ndf[nnames_for_typing.index("month_year")]).values]
    ntypes = [main.infer_sql_type(ndf[i], nnames_for_typing[i]) for i in range(len(nnames_for_typing))]
    for i in range(len(ntypes)):
        per_file_total += 1
        if otypes[i] != ntypes[i]:
            per_file_changes[(otypes[i], ntypes[i])] += 1
    # replay: first file to introduce a column fixes its type
    for i, n in enumerate(onames):
        replay["old"].setdefault(year, {}).setdefault(n, otypes[i])
    if nnames is not None:  # collision files fail upload under the new code
        for i, n in enumerate(nnames):
            replay["new"].setdefault(year, {}).setdefault(n, ntypes[i])

print("=== 1.5.4 header collisions (different raw headers -> same name) ===")
for k, v in collisions.items(): print(" ", k, v)
print("\n=== 1.5.2 per-file column types (by position, all 11 files) ===")
print(f"  {sum(per_file_changes.values())} of {per_file_total} file-columns change type")
for (o, n), c in per_file_changes.most_common(): print(f"    {o:>14} -> {n:<14} {c}")
print("\n=== 1.5.2 replayed table schemas (first file to add a column fixes its type) ===")
for y in ["2024", "2025"]:
    o, n = replay["old"][y], replay["new"].get(y, {})
    print(f"  salaryregister{y}: old {len(o)} cols {dict(collections.Counter(o.values()))}")
    print(f"  salaryregister{y}: new {len(n)} cols {dict(collections.Counter(n.values()))}")
    common = set(o) & set(n)
    ch = collections.Counter((o[c], n[c]) for c in common if o[c] != n[c])
    print(f"    columns in both with a different type: {sum(ch.values())} of {len(common)}: {dict(ch)}")
    print(f"    only old: {sorted(set(o)-set(n))}\n    only new: {sorted(set(n)-set(o))}")
n24, n25 = replay["new"]["2024"], replay["new"]["2025"]
both = set(n24) & set(n25)
print(f"\n  new: 2024 vs 2025 type disagreements: {sum(n24[c] != n25[c] for c in both)} of {len(both)}",
      [c for c in both if n24[c] != n25[c]])
o24, o25 = replay["old"]["2024"], replay["old"]["2025"]
bo = set(o24) & set(o25)
print(f"  old: 2024 vs 2025 type disagreements: {sum(o24[c] != o25[c] for c in bo)} of {len(bo)}")
