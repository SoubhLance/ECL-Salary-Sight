"""Upload all 11 files in month order via upload_one.py; stop on the first failure.

Per file: wall time and the server's global `Questions` delta (statements the
server received from clients; one multi-row INSERT counts once). Our own probe
queries are subtracted. Assumes nothing else is talking to the server.

Usage (from Backend/, PYTHONPATH=.):  ingest_all.py <out.jsonl> [label]
"""

import json
import os
import subprocess
import sys
import time

from sqlalchemy import text

from db import engine

FILES = [
    ("SalReg0424Final", 5224, "2024-04-01"),
    ("SALREGFINAL052024", 5123, "2024-05-01"),
    ("SALREGFINAL062024", 5103, "2024-06-01"),
    ("SALREGFINAL072024", 5124, "2024-07-01"),
    ("SALREGFINAL082024", 5020, "2024-08-01"),
    ("SalReg0924Final", 5344, "2024-09-01"),
    ("SALREG112024", 4977, "2024-11-01"),
    ("SalReg1224Final", 5561, "2024-12-01"),
    ("SalReg0125Final", 5480, "2025-01-01"),
    ("SalReg0225Final", 5998, "2025-02-01"),
    ("SalReg0325Final", 5097, "2025-03-01"),
]
out_path = sys.argv[1]
label = sys.argv[2] if len(sys.argv) > 2 else ""
here = os.path.dirname(os.path.abspath(__file__))


def questions():
    with engine.connect() as c:
        return int(c.execute(text("SHOW GLOBAL STATUS LIKE 'Questions'")).one()[1])


# Calibrate: how many Questions one probe itself adds (connect + SHOW + pool reset).
q1 = questions()
q2 = questions()
probe = q2 - q1

for stem, rows, month in FILES:
    q_before = questions()
    t = time.perf_counter()
    p = subprocess.run(
        [sys.executable, os.path.join(here, "upload_one.py"), stem, str(rows), month],
        capture_output=True,
        text=True,
    )
    wall = time.perf_counter() - t
    q_after = questions()
    # upload_one itself runs one COUNT query on its own connection (+ pool reset)
    stmts = q_after - q_before - probe - probe
    print(p.stdout.rstrip())
    with open(out_path, "a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "label": label,
                    "file": stem,
                    "wall_s": round(wall, 2),
                    "server_statements": stmts,
                    "ok": p.returncode == 0,
                }
            )
            + "\n"
        )
    if p.returncode != 0:
        print(p.stderr[-2000:])
        print(f"STOPPED at {stem}")
        sys.exit(1)
print("ALL 11 OK")
