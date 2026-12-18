# ECL Salary Sight — Backend Remediation Brief

Work through these in order, **one stage per commit**, so each diff is reviewable.
Do not start a stage until the previous one is committed.

**Out of scope for this pass** — do not touch:
- `Frontend/` (separate pass later)
- Any LangChain / LangGraph / agent work (separate project phase)
- The dynamic schema-growth design (`add_column` / `get_existing_columns`) — this is
  intentional and correct, given the dataset has 256 distinct columns across 11 files
  with only 159 present in all of them. Do not "simplify" it into a fixed schema.

---

## Context you need

- `Dataset/*.XLSX` = 11 monthly salary registers, Apr 2024 → Mar 2025 (financial year).
  **October 2024 is missing** — there is no `1024` file.
- Each file is ~5,100 rows × ~191 columns. Union across all files = 256 columns,
  of which only 159 appear in every file.
- Columns are Indian coal-industry payroll jargon (`IDA`, `SDA NEx`, `CPRMSNE`,
  `CF HPL Arr`, `UG Allow NON-EX`). Do not rename or "clean up" these.
- PII columns present: `Aadhar No.`, `PAN No.`, `Bank Account Number`, `IFSC Code`,
  plus `Name of Employee`. IDs are masked/sequential in this dataset but treat all of
  these as restricted.
- Ingestion partitions into `salaryregister{YEAR}` tables by **calendar** year.
- DB is MySQL, local-only by design (data must not leave the machine).

---

## Stage 1 — Data correctness (P0)

### 1.1 Replace `REPLACE INTO` with a true upsert
`Backend/db_utils.py:283`

`REPLACE INTO` is DELETE + INSERT in MySQL. Because the table accumulates columns
across uploads but any single file carries only a subset, re-uploading a month
**nulls out every column absent from that file**. This is silent data loss.

Change to `INSERT ... ON DUPLICATE KEY UPDATE`, updating only the columns present in
the incoming record. The correct pattern already exists in this repo — see the
commented-out `upload_area_master` block in `Backend/main.py` (~line 185).

Also: `REPLACE INTO` resets `created_at` on every re-upload. After the fix, confirm
`created_at` is preserved on update and only `updated_at` moves.

### 1.2 Stop silently dropping rows with unparseable dates
`Backend/main.py:360-368`

Currently unparseable `month_year` rows are `print()`-ed and discarded. In payroll,
dropping a record silently is unacceptable — someone is missing from the register and
nothing surfaces it.

Required behaviour:
- Collect rejected rows with their original row index and raw value.
- Return them in the API response as a `rejected_rows` array with a count.
- If rejected rows exceed a threshold (make it configurable, default 5%), fail the
  whole upload rather than partially ingesting.
- Never let a partial ingest look like a success.

### 1.3 Make ingestion atomic per file
If any year-partition fails mid-upload (`main.py:400-450`), earlier years have already
been committed. Wrap the whole upload in a single transaction, or write to staging
tables and swap. A failed upload must leave the DB unchanged.

### 1.4 Flag calendar-vs-financial-year mismatch
The data is a financial year (Apr→Mar) but partitioning uses `dt.year`, so FY2024-25
splits across `salaryregister2024` and `salaryregister2025`. Any FY-level query needs
a UNION.

For this stage: **do not re-partition.** Just add a `financial_year` column
(e.g. `2024-25`) alongside the existing `year` column, indexed. Document the split in
the README. Re-partitioning is a migration decision to make separately.

---

## Stage 2 — Security (P1)

### 2.1 Fix the data-exfiltration endpoint
`Backend/main.py:454-475` — `GET /salary/all/{year}`

Returns the entire table unpaginated, including all PII columns. This defeats the
project's core no-leak constraint.

- Add mandatory pagination (`limit` capped at e.g. 500, `offset`).
- Add an explicit column allowlist; exclude `aadhar_no`, `pan_no`,
  `bank_account_number`, `ifsc_code` by default.
- PII columns should require an explicit opt-in parameter plus authentication, or be
  removed from the API surface entirely.

### 2.2 Parameterize / validate identifier interpolation
`Backend/main.py:463`, `Backend/db_utils.py:211,241,283`

Table and column names are f-string interpolated into SQL. Currently inputs come from
trusted Excel headers, but:
- Validate every table name against `^salaryregister\d{4}$` before use.
- Validate column names against `^[a-z0-9_]+$` before any DDL.
- Add a single `safe_identifier()` helper and route all DDL through it.

This matters more than it looks: a later phase will have an LLM choosing table names.

### 2.3 Audit the other endpoints
`/employee/{person_no}/{personnel_area}` and `/employee-master/stats` both return raw
rows including PII (`stats` returns 5 full sample records). Apply the same allowlist.

### 2.4 CORS
`main.py:22-30` hardcodes `localhost:8080`. Move to an env var.

---

## Stage 3 — README accuracy (P1, fastest win)

The README documents **eight REST endpoints that do not exist**:

```
POST /api/upload, GET /api/employees, PUT /api/update, DELETE /api/delete,
GET /api/analytics, GET /api/trends, POST /api/validate, GET /api/export
```

The actual routes are:

```
GET  /
GET  /employee/{person_no}/{personnel_area}
GET  /employee-master/stats
POST /employee-master/cleanup
POST /upload/salary-xlsx
GET  /salary/all/{year}
```

Tasks:
- Replace the fictional endpoint list with the real one, generated from the code.
- Remove or mark as planned: "Department Analysis", "Export Processed Data",
  "Batch Operations", "Lazy Loading".
- The "40% reduction in data processing time" claim has no benchmark in the repo.
  Either add a reproducible benchmark script or soften the wording to describe the
  upsert design without the number.
- Document the missing October 2024 file and the calendar/financial-year split.

Accuracy over impressiveness. A reviewer who diffs README against code loses trust in
everything else.

---

## Stage 4 — Repo hygiene (P2)

- Remove `Backend/__pycache__/` from git and add to `.gitignore`
  (it currently has `.pyc` files from Python 3.10, 3.11 and 3.12).
- Remove `.vscode/settings.json` from git; add `.vscode/` to `.gitignore`.
- Add `.gitignore` entries: `__pycache__/`, `*.pyc`, `.vscode/`, `*.egg-info/`.
- Pin `Backend/requirements.txt` — currently every dependency is unversioned.
  Pin to the versions actually in use and add `sqlglot` is NOT needed yet.
- `Dataset/` is 94MB of XLSX in git history. Do not rewrite history in this pass, but
  note it in the README and consider Git LFS or a download script going forward.
- Replace employee names with faker-generated equivalents if this repo stays public —
  IDs are masked but names sit next to real salary figures.

---

## Stage 5 — Tests (P1, highest long-term value)

There are currently zero tests. Add `Backend/tests/` with pytest, using a SQLite or
ephemeral MySQL fixture and a small synthetic Excel file (10 rows, ~20 columns).

Minimum coverage:
1. **Upsert idempotency** — ingest the same file twice, assert row count unchanged.
2. **Upsert preserves absent columns** — ingest file A (cols 1-20), then file B
   (cols 1-10) for the same keys, assert cols 11-20 retain their values.
   *This is the regression test for the `REPLACE INTO` bug — write it first and watch
   it fail against the current code.*
3. **Column normalization** — messy headers map to expected snake_case names.
4. **Type inference** — `person_no` with leading zeros stays a string.
5. **Date parsing** — all formats present in the real dataset parse correctly.
6. **Rejected rows** — a file with bad dates returns them rather than dropping them.
7. **Schema growth** — uploading a file with a new column adds it without data loss.

---

## Stage 6 — Performance (P2)

### 6.1 Batch the inserts
`Backend/db_utils.py:260-284` executes one statement per record inside a Python loop —
~5,100 round-trips per file. Convert to batched `executemany` with a configurable chunk
size (start at 1000).

Add a benchmark script so the README claim becomes measurable. This is almost certainly
a far larger win than 40%.

### 6.2 Collapse the normalization chain
`main.py:253-300` chains ~30 `.str.replace()` calls, then **duplicates the same logic**
in the `column_order` loop at `main.py:305-340`. Extract one
`normalize_column_name(str) -> str` function using a single regex, and call it from both
places. Pure refactor — assert identical output on all 256 real column names before and
after.

### 6.3 Replace `print()` with logging
Use the `logging` module with a configured handler. Ingestion diagnostics need to be
greppable.

---

## Definition of done

- Each stage is its own commit with a clear message.
- Test suite passes and includes the `REPLACE INTO` regression test.
- README endpoints match the code exactly.
- No PII column is reachable from an unauthenticated request.
- Re-uploading any dataset file twice is provably a no-op.
- A failed upload leaves the database unchanged.
