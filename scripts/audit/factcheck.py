import sys, glob, collections, openpyxl
ID_HEADERS = {"Person No", "Bank Account Number", "PF Number", "Aadhar No."}
for path in sorted(glob.glob(sys.argv[1] + "/*.XLSX")):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows()
    hdr = [c.value for c in next(rows)]
    n = len(hdr)
    col_num = [collections.Counter() for _ in range(n)]   # numeric formats
    col_kind = [collections.Counter() for _ in range(n)]  # kinds
    nrows = 0
    for r in rows:
        nrows += 1
        for i in range(n):
            c = r[i] if i < len(r) else None
            v = getattr(c, "value", None)
            fmt = getattr(c, "number_format", None)
            if isinstance(v, bool): k = "bool"
            elif isinstance(v, int): k = "int"
            elif isinstance(v, float): k = "float"
            elif v is None: k = "None"
            elif isinstance(v, str): k = "blank" if v.strip() == "" else ("numtext" if v.strip().replace(",", "").replace(".", "", 1).lstrip("-").isdigit() else "str")
            else: k = type(v).__name__
            col_kind[i][k] += 1
            if k in ("int", "float"): col_num[i][fmt] += 1
            if k == "numtext" or (k in ("int","float") and v == 0 and k != "int" and False): pass
    print(f"\n=== {path.split(chr(92))[-1].split('/')[-1]}  rows={nrows} cols={n}")
    dup = [h for h, c in collections.Counter(hdr).items() if c > 1]
    print("  dup headers:", [(h, [i for i, x in enumerate(hdr) if x == h]) for h in dup])
    general_numeric = [hdr[i] for i in range(n) if col_num[i].get("General")]
    print("  numeric cols with General fmt:", general_numeric)
    other_fmt = {hdr[i]: dict(col_num[i]) for i in range(n) if set(col_num[i]) - {"General", "#,##0.00"}}
    print("  numeric cols with other fmt:", other_fmt)
    numtext = [(hdr[i], col_kind[i]["numtext"]) for i in range(n) if col_kind[i]["numtext"]]
    print("  number-as-text cells:", numtext)
    nones = [(hdr[i], col_kind[i]["None"]) for i in range(n) if col_kind[i]["None"]]
    print("  None cells (empty xml cell):", nones)
    blank_cols = [(i, hdr[i], col_kind[i]["blank"]) for i in range(n) if col_kind[i]["blank"]]
    allblank = [(i, h) for i, h, b in blank_cols if b == nrows]
    partial = [(i, h, b) for i, h, b in blank_cols if b != nrows]
    print("  all-blank cols:", allblank)
    print("  partially blank cols:", partial)
    mixed = [(hdr[i], dict(col_kind[i])) for i in range(n) if (col_kind[i]["int"] or col_kind[i]["float"]) and col_kind[i]["str"]]
    print("  numeric+text mixed cols:", mixed)
    # zero cells type
    print("  other kinds:", {hdr[i]: dict(col_kind[i]) for i in range(n) if set(col_kind[i]) - {"int","float","None","blank","str","numtext"}})
