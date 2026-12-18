"""Print phase tables from prof_out.jsonl. Usage: prof_table.py <jsonl> [label-substring ...]"""

import json
import sys

recs = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
wall = {}
for a in sys.argv[2:]:
    if "=" in a:
        k, v = a.split("=")
        wall[k] = float(v)
for r in recs:
    tot = r["handler_total_s"]
    w = wall.get(r["label"])
    print(
        f"\n### {r['label']}  handler total {tot:.2f} s"
        + (f"  (client wall {w:.2f} s)" if w else "")
    )
    print(
        f"| {'phase':<40} | {'s':>8} | {'%':>6} | {'round trips':>11} | {'stmts':>6} | {'executemany':>11} |"
    )
    print(f"|{'-' * 42}|{'-' * 10}|{'-' * 8}|{'-' * 13}|{'-' * 8}|{'-' * 13}|")
    rows = sorted(r["phases"], key=lambda p: -p["s"])
    tt = 0
    for p in rows:
        tt += p["round_trips"]
        print(
            f"| {p['phase']:<40} | {p['s']:>8.3f} | {100 * p['s'] / tot:>5.1f}% | {p['round_trips']:>11,} | {p['stmts']:>6,} | {p['executemany']:>11} |"
        )
    print(
        f"| {'TOTAL':<40} | {tot:>8.3f} | 100.0% | {tt:>11,} | {sum(p['stmts'] for p in rows):>6,} | {sum(p['executemany'] for p in rows):>11} |"
    )
    if r.get("sample_upsert_sql"):
        print("upsert SQL starts:", r["sample_upsert_sql"][:160].replace("\n", " "))
