# ECL Salary Sight — Backend Audit

Audited at commit `58ac568` (branch `backend-remediation`). Working tree: `FIXES.md` untracked, no other changes. No code was changed for this audit.

**Method.** I read every line of the backend code. For the dataset findings I wrote a throwaway harness that sends all 11 `Dataset/*.XLSX` files, in month order (Apr 2024 → Mar 2025), through the real `POST /upload/salary-xlsx` handler. The database underneath is a fake: it tracks table/column schema and records every SQL statement and its bound parameters. No MySQL/MariaDB server is available on this machine, so **nothing here was run against a real database**. Wherever a conclusion depends on server behaviour, I mark it *(server behaviour, not executed)*. `schema_inventory.json` was generated the same way. Its runtime types match the replayed DDL exactly, column for column (0 mismatches).

---

## 0. Most severe findings

| # | Severity | Finding | Where |
|---|---|---|---|
| 1 | **Data corruption** | Every `0` in a BIGINT/INT column is stored as `NULL`. Replay: **3,144,041 cells** in the 8 files for 2024, **79,420** in the 3 files for 2025. | `db_utils.py:418` |
| 2 | **Data corruption** | Fractional money values going into BIGINT columns are truncated: 351 values, e.g. Dec-2024 `special_allow_adjustment` −58.79 → −58 (163 rows), `hra_adjustnon_urban` (74 rows). | `db_utils.py:416-418`, types locked at `main.py:480-485` |
| 3 | **Data loss** | Two different source columns (`Ee PF cont Arr`, `EE PF Cont Arr`) normalize to the same name, `ee_pf_cont_arr`, in Jun-24, Dec-24 and Feb-25. One of them is silently dropped. In Dec-24 the two differ on 791 rows. | `main.py:315-354`, `main.py:524` → `main.py:45` |
| 4 | **Schema corruption** | The four footer rows in Jan-25 make pandas read every numeric column as float64. Since Jan-25 creates `salaryregister2025`, that table gets `DECIMAL(15,2)` where 2024 has `BIGINT`: **96 columns differ in type between the two halves of FY 2024-25**. | `main.py:261`, `main.py:89-93` |
| 5 | **PII exposure** | `GET /salary/all/{year}`, `GET /employee/...` and `GET /employee-master/stats` return Aadhaar, PAN, bank account, IFSC and name to any caller. There is no authentication anywhere. | `main.py:560-578`, `103-110`, `113-158` |
| 6 | **PII exposure (error path)** | A failed upload returns `str(exc)` in its 500 body. For SQLAlchemy DB errors that string contains the SQL and the bound parameters of the failing row, beginning with `person_no` and `employee_name`. | `main.py:465`, `db_utils.py:449` |
| 7 | **CSRF** | `POST /upload/salary-xlsx` (multipart) and `POST /employee-master/cleanup` (no body) are CORS "simple requests", so any web page the user visits can fire them at `127.0.0.1:8000`. CORS only stops that page from reading the response. | `main.py:30-39` |
| 8 | **Doc error introduced in Stage 1** | The README's FY query example selects `basic_salary`, a column that **no dataset file produces** (`Basic Pay` normalizes to `basic_pay`). The query fails with "Unknown column". | `README.md:137-142` |

---

## 1. Remediation status (FIXES.md stages)

Branches: `main` = `origin/main` = `b8d13e8`. `backend-remediation` = `58ac568` (1 commit ahead of `main`, not pushed, no PR). No other local or remote branches exist. The only remediation commit anywhere is `58ac568`.

| Stage | Status | Commit | Notes |
|---|---|---|---|
| 1 — Data correctness | **Done, with contradictions** | `58ac568` | See 1.1 below. Never executed against MySQL/MariaDB. |
| 2 — Security | **Not started** | — | 2.1: `main.py:569` is still `SELECT *` with no pagination. 2.2: there is no `safe_identifier()`, and identifiers are still interpolated (§6.5). 2.3: both endpoints still return raw rows. 2.4: CORS is still hardcoded at `main.py:32-35`. |
| 3 — README accuracy | **Partial (1 of 4 bullets, incidentally)** | `58ac568` | Only the calendar/FY split was documented, and that section contains a broken query (finding 8). The fictional endpoints (`README.md:67-74`), the 40% claim (`:22`, `:225`), "Department Analysis" (`:62`), "Batch Operations" (`:57`), "Lazy Loading" (`:79`) and the missing October file are all unchanged. |
| 4 — Repo hygiene | **Not started** | — | 7 `.pyc` files are still tracked (py3.10/3.11/3.12). `.vscode/settings.json` (contents `{}`) is still tracked. `.gitignore` has only `venv/` and `.env`. `requirements.txt` has no pins at all. |
| 5 — Tests | **Not started** | — | `Backend/tests/` does not exist. There are zero test files in the repo. |
| 6 — Performance | **Not started** | — | Rows are still written one statement at a time (`db_utils.py:407-441`), plus 2 more statements per row for employee_master (`:131`, `:153`/`:161`). The normalization chain is still duplicated (`main.py:268-302` vs `316-349`). `print()` is still used (`db_utils.py:77`, `:170`). |

### 1.1 Stage 1: where the code contradicts what was claimed

- **"Data correctness."** Stage 1 swapped `REPLACE INTO` for a proper upsert, but the value-cleaning loop the upsert feeds from was left in place. That loop converts zeros to NULL and truncates floats (findings 1 and 2). Those corruptions predate Stage 1. Stage 1 neither caused nor fixed them.
- **"Re-uploading a dataset file twice is a no-op"** holds for the `salaryregister*` tables. It does **not** hold for `employee_master`: `batch_upsert_employee_master` overwrites the single row per (person_no, personnel_area) with whichever month was uploaded last, including `month_year` (`db_utils.py:139-153`). Re-uploading April after May rolls the master back to April data.
- **"A failed upload leaves the DB unchanged"** (commit message; `main.py:437-441`). It is best-effort:
  - `ensure_financial_year_index` (`main.py:502`) creates an index that is never recorded or undone.
  - The undo itself can fail. Errors are reported (`main.py:467-472`), but the DB is then changed.
  - A process crash between phase 1 (`main.py:476`) and phase 2 (`main.py:536`) leaves the new tables and columns in place.
  - Concurrent uploads: upload A adds column X and upload B writes to X and commits. If A then fails, A's undo drops X and destroys B's committed values.
- **"Never let a partial ingest look like a success" (1.2).** The API returns `"status": "partial"`, but with **HTTP 200**. The only shipped client ignores `status`, `rejected_count` and `warning` and shows "Upload Successful!" (`Frontend/ecl-salary-sight/src/components/dashboard/UploadDataModal.tsx:79-95`). For the real Jan-25 file, the user sees success.
- **Empty file.** A sheet with headers and zero rows returns `"status": "success"` with 0 rows processed. `total_rows == 0` skips the rejection branch (`main.py:393-397`), and no years are processed.
- **`VALUES(col)` in `ON DUPLICATE KEY UPDATE`** (`db_utils.py:433`) is deprecated since MySQL 8.0.20. It still works, but every row raises a warning *(server behaviour, not executed)*.

### 1.2 Facts in FIXES.md that the data contradicts

- "Union across all files = 256 columns, 159 in every file". Measured: **257** distinct raw header strings, **255** after normalization, **160** normalized names present in all 11 files. The differences come from the `Ee PF cont Arr`/`EE PF Cont Arr` pair and from a spurious `Unnamed: 203` column in Jan-25.
- "~191 columns" per file: the actual range is **185–219**.
- FIXES 1.1 calls the commented-out `upload_area_master` block "the correct pattern". **It is not.** `area_master`'s only key is `area_id AUTO_INCREMENT` (`Salary_Sight.sql:57-62`), and the records never contain `area_id`. So `ON DUPLICATE KEY UPDATE` can never fire, and every sync inserts duplicates.

---

## 2. API surface

FastAPI also serves `/docs`, `/redoc` and `/openapi.json` by default (they are not disabled at `main.py:28`). None of the endpoints require authentication. Bind address: the README tells users to run `uvicorn main:app --reload` (`README.md:188`), which binds to 127.0.0.1 by default.

| Method | Path | Params | Returns | PII reachable? |
|---|---|---|---|---|
| GET | `/` | — | Hardcoded `{"status":"running","database":"MySQL"}` (`main.py:98-100`). It never touches the DB, so it reports "running" while MySQL is down. | No |
| GET | `/employee/{person_no}/{personnel_area}` | 2 path strings | The full `SELECT *` row from `employee_master` (`db_utils.py:39-49`). | **Yes: all five** plus `pf_number` and `basic_pay`. Person numbers in this dataset are sequential (123456–128679) and there are only 2–4 areas per file, so the whole master can be enumerated in about 25k requests. A DB error is swallowed and shows up as a 404 (`db_utils.py:51-52`). |
| GET | `/employee-master/stats` | — | Counts, a duplicate count, and **5 full `SELECT *` rows** (`main.py:123-129`). The 500 path returns the raw exception text (`:156`). | **Yes: all five** |
| POST | `/employee-master/cleanup` | — | A destructive `DELETE` self-join (`main.py:167-175`). No confirmation, no auth, CSRF-able. Under the current upsert logic it deletes 0 rows, because the app never creates more than one row per (person, area). | No |
| POST | `/upload/salary-xlsx` | multipart `file` | 200: `status` (`success`/`partial`), row counts, `rejected_rows` (unbounded list), `employees_synced`, `years_processed`. 422: rejection detail. 500: `{"status":"failed","message","error": str(exc)}`. | **Yes on the 500 path** (finding 6). The 200 and 422 responses only carry the raw `month_year` values. CSRF-able. |
| GET | `/salary/all/{year}` | `year: int` | `SELECT * FROM salaryregister{year}`, unpaginated (`main.py:569-572`): for 2024, ~41.5k rows × 248 columns in one response. A DB outage makes `table_exists` return False, which shows up as a 404 "No data" (`db_utils.py:6-12`). The 500 path returns `str(e)`. | **Yes: all five** for every row |

### README vs code

| README says | Reality |
|---|---|
| `README.md:67-74`: `POST /api/upload`, `GET /api/employees`, `PUT /api/update`, `DELETE /api/delete`, `GET /api/analytics`, `GET /api/trends`, `POST /api/validate`, `GET /api/export` | **None exist.** No route has an `/api` prefix, and there are no PUT or DELETE routes. Real routes are in the table above. |
| `:34` "RESTful architecture with 8+ endpoints" | 6 routes (plus FastAPI's docs routes) |
| `:32` "PostgreSQL/MySQL" | MySQL/MariaDB only. The code uses `pymysql`, MySQL DDL and `ON DUPLICATE KEY`. |
| `:22`, `:225` "40% reduction in data processing time" | There is no benchmark in the repo, and nothing measures timing |
| `:227` "Data Accuracy ~85% → ~99%" | Nothing in the repo measures accuracy, and findings 1–4 show measurable corruption |
| `:21`, `:56` "deduplication" / "Smart Deduplication" | Only the manual `cleanup` endpoint, which the current upsert makes a no-op |
| `:55`, `:23`, `:102` "Real-time validation", "Robust validation", "Validation Layer" | The only validation is the required-columns check (`main.py:356-359`) and the month_year parse (`:366-411`). There is no type, range or PII-format validation. |
| `:57` Batch Operations, `:62` Department Analysis, `:79` Lazy Loading, `:81` Caching Strategy, `:74` export | No code for any of these in the backend |
| `:16`, `:226`, `:230` "10,000+ employees" | The dataset has **5,998** distinct person numbers (6,549 distinct person+area pairs) |
| `:61`, `:233` "5+ financial years" | The dataset covers **one** financial year (2024-25), and Oct 2024 is missing |
| `:204` frontend at `localhost:5173` | `vite.config.ts` sets port 8080, and CORS only allows 8080. On 5173, every request would be CORS-blocked. |
| `:137-142` FY query on `basic_salary` | That column does not exist (finding 8) |
| Missing October 2024 file | Not mentioned anywhere in the README |

---

## 3. Schema as created at runtime

The code creates only `salaryregister{YEAR}` tables. It **never creates `employee_master`**, yet every upload depends on it: the master upsert runs inside the upload transaction (`db_utils.py:404` → `:183`), so if `Salary_Sight.sql` was never run, every upload fails with a 500. `area_master` and the `salaryregister` template table from `Salary_Sight.sql` are never used, apart from the dead `get_existing_columns` (`db_utils.py:455`). Re-running `Salary_Sight.sql` fails at `CREATE INDEX idx_person_no` (`:52`), because it has no `IF NOT EXISTS`.

### 3.1 How a column's type is decided

`infer_sql_type` (`main.py:64-95`) runs **once per column, on the file that first introduces that column into a year table**. After that the type is never revisited.

| Condition | Type |
|---|---|
| `person_no`, `personnel_area` | `VARCHAR(100)` NOT NULL |
| `month_year` | `DATE` NOT NULL |
| `year` | `INT` |
| `financial_year` | `VARCHAR(7)` |
| no non-null values in that file's slice | `TEXT` (locked forever) |
| pandas int dtype | `BIGINT` |
| pandas float dtype (which includes any int column with even one NaN) | `DECIMAL(15,2)` |
| anything else (strings, mixed, datetimes) | `TEXT` |

`to_mysql_type` (`db_utils.py:244-258`) passes these through unchanged. `create_salary_table` (`db_utils.py:261-298`) adds `created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP` and `updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP`, plus:
- `PRIMARY KEY (person_no, personnel_area, month_year)`
- `INDEX idx_financial_year (financial_year)`
- `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`, with the server default collation, which differs from the `utf8mb4_unicode_ci` that `Salary_Sight.sql` uses

There are no other indexes: `year` is not indexed, unlike `idx_salary_year` in the SQL template. `add_column` (`db_utils.py:301-314`) adds a nullable column of the inferred type. `ensure_updated_at_column` / `ensure_financial_year_index` (`:329-352`) retrofit tables created before Stage 1.

### 3.2 Result of uploading all 11 files in month order (replayed)

| Table | Created by | Columns | DECIMAL(15,2) | BIGINT | TEXT | VARCHAR(100) | VARCHAR(7) | DATE | INT | TIMESTAMP |
|---|---|---|---|---|---|---|---|---|---|---|
| `salaryregister2024` | `SalReg0424Final.XLSX` (+33 columns added by later files) | 248 | 113 | 106 | 22 | 2 | 1 | 1 | 1 | 2 |
| `salaryregister2025` | `SalReg0125Final.XLSX` (+33 columns added by later files) | 241 | 202 | 11 | 21 | 2 | 1 | 1 | 1 | 2 |

Defects in this schema:
- **The two tables of one financial year disagree on type for 96 columns** (BIGINT in 2024, DECIMAL in 2025). Cause: 4 footer rows in Jan-25 with every column blank except a few totals, which makes pandas promote every numeric column to float64 (finding 4).
- **PII stored as numbers:** `aadhar_no`, `bank_account_number`, `pf_number`, `pay_scale_type` and `for_period` are BIGINT in 2024 and DECIMAL(15,2) in 2025. Any leading zero is lost at `pd.read_excel` (`main.py:261`). A real 16–18 digit bank account number would exceed DECIMAL(15,2)'s 13 integer digits (*rejected in strict mode, clamped otherwise; server behaviour, not executed*) and would already have lost precision as float64 above 2^53. The dataset's IDs are masked at 7–8 digits, so this doesn't trigger here. It would on real data.
- **Columns locked to TEXT** because they were empty in the creating file: in 2024, `cf_study_leave_ar`, `cf_rh_arr`, `cf_others_arr_1`, `cf_iod_arr`, `cf_ml_arr`, `cf_ccl_arr`, `issue_in_net_amount` (among 22 TEXT columns). In 2025, `unnamed_203`, an artefact column whose only 2 values sit in the rejected footer rows. Numbers uploaded later into these columns are stored as strings.
- **Names don't line up with `employee_master`:** the dataset produces `personnel_sub_area` and `employee_sub_group`. `employee_master` and the enrichment code use `personnel_subarea` and `employee_subgroup` (`db_utils.py:103,105,208,210`; `Salary_Sight.sql:23,26`). Those master columns are always NULL.
- Per-column, per-file detail is in `schema_inventory.json` (`runtime_sql_type`, `by_file`).

---

## 4. `schema_inventory.json`

Machine-readable, at the repo root. Top-level keys:
- `files`: per file: month, rows, rejected rows, ingested rows, column count
- `summary`
- `primary_key`
- `derived_columns`: `year`, `financial_year`, `created_at`, `updated_at`
- `columns`: 255 entries

Each column entry has:
- `name` (normalized, as it lands in MySQL), `original_names`
- `inferred_sql_type` (or `"CONFLICT"`) and `inferred_sql_types_seen`
- `runtime_sql_type` per table, with `created_by`
- `files`, `missing_from`, `file_count`, `in_all_files`
- `non_null_total`
- `by_file`: dtype, inferred type, non-null, rows
- `pii`, `primary_key`

Types are inferred by importing the real `main.infer_sql_type`, applied to the rows that survive month rejection, which is exactly what the runtime does. Summary:
- 255 columns, 160 of them in all 11 files
- 20 columns appear in only one file
- **116** columns infer as BIGINT in some files and DECIMAL in others

---

## 5. Data flow: one file, upload to stored row

Each step below lists the line, the transform, and any point where a row or value is **dropped (D)**, **altered (A)**, or **fails, silently (S) or wholesale (F)**.

1. **`main.py:256`, extension check.** `.xls` is accepted, but `openpyxl` cannot read `.xls` and `xlrd` is not in requirements, so every `.xls` gets a 400. If `file.filename` is `None`, `AttributeError` gives a **500 (F)**.
2. **`main.py:260-261`, `await file.read()` then `pd.read_excel`.** The whole file is held in memory, with no size limit. Only the first sheet is read, with the header assumed on row 1. Pandas picks dtypes per column:
   - numeric IDs become int64, losing leading zeros **(A)**
   - any blank cell turns an int column into float64 **(A)**, e.g. Jan-25 `person_no` is bound as `123456.0` (pymysql renders `123456.0e0`; MySQL stores `'123456'` in the VARCHAR *(server behaviour, not executed)*)
3. **`main.py:268-305`, header normalization, pass 1 (`df.columns`).** Lower-case, strip, ~30 single-character replacements, collapse `_`. It is not a whitelist: a backtick, tab, newline or non-ASCII character passes straight into DDL identifiers (§6.5).
4. **`main.py:307-312`, rename map.** `basic → basic_salary` never matches any dataset file (dead). `rename(inplace=True)` raises a pandas 3.1 deprecation warning. Because `requirements.txt` is unpinned, a future pandas release that removes the keyword breaks every upload **(F)**.
5. **`main.py:314-354`, normalization pass 2 (`column_order`), a copy-paste of pass 1.** `orig_col.lower()` (`:317`) raises `AttributeError` on a non-string header (e.g. a numeric or date header cell), giving an unhandled **500 (F)**. Pass 1 guards against this with `astype(str)`; pass 2 doesn't. **Collisions are not detected:** `Ee PF cont Arr` and `EE PF Cont Arr` both become `ee_pf_cont_arr` **(D, step 10)**.
6. **`main.py:356-359`, required columns.** Missing `person_no`, `month_year` or `personnel_area` gives a 400. Fine.
7. **`main.py:366-376`, date parse.** `format="mixed"`, then a `"%B %Y"` fallback. The dataset's values are all `"Month YYYY"`, which is unambiguous, and the day becomes 01. A format with a day in it would keep the day, giving a different primary key per day within one month **(A)**.
8. **`main.py:380-413`, rejection.** Unparseable rows are returned in `rejected_rows`. Above the threshold the upload gets a 422. Otherwise the rows are dropped **(D, reported)**. Real data: Jan-25 has 4 footer rows (2 blank, 1 totals row of about 50 values, 1 single cell), giving `status: partial`. Gaps:
   - A row with a valid month but a blank `person_no` or `personnel_area` is **not** rejected. It hits the NOT NULL constraint at insert, and the whole upload fails with a 500 **(F)**.
   - A header-only file returns `"success"`.
   - The threshold is read once at import (`main.py:26`). A non-numeric env value crashes startup.
9. **`main.py:415-432`, derive `year` and `financial_year`, reorder to `column_order`.** `month_year` is formatted to a string. If passes 1 and 2 ever diverge, `df[column_order]` raises `KeyError`, an unhandled **500 (F)**.
10. **`main.py:476-513`, phase 1 DDL, one auto-committed statement per table/column.** Types are locked from the first file to touch a table (§3) **(A: every later file's values are coerced to that type)**. With a duplicate column name, `year_data[col]` returns a DataFrame and inference falls back to TEXT. In this dataset the column already exists from April, so no DDL runs.
11. **`main.py:516-524`, phase 2: `backfill_financial_year` then `json_safe_records`.** NaN/inf become `None`, numpy scalars become Python. Strings are not trimmed (no padding was found in the dataset's keys). **`df.to_dict` with duplicate column labels keeps only the last one: one `ee_pf_cont_arr` column is silently lost in Jun-24, Dec-24 and Feb-25 (D)**. Pandas warns "DataFrame columns are not unique", but the warning goes nowhere.
12. **`db_utils.py:83-174`, `batch_upsert_employee_master`, 2 statements per row.** It filters each record to 22 fields and runs `SELECT COUNT(*)` by (person_no, personnel_area), then `UPDATE` or `INSERT`:
    - The `UPDATE` overwrites `month_year` and every master field with this file's values, so the master reflects the last *uploaded* month, not the latest month **(A)**.
    - `person_no` is bound as an int against a VARCHAR column. MySQL compares numerically, so the primary key index can't be used and every row's check is a full table scan *(server behaviour, not executed)*. With ~6.5k master rows, that is about 33M row comparisons per file.
    - The `personnel_subarea` and `employee_subgroup` master fields never match dataset columns (§3), so they stay NULL.
13. **`db_utils.py:186-235`, enrichment.** Loads all of `employee_master` (`SELECT *`), keyed by `(str person_no, area)`. Records are keyed by `int` (or `float` for Jan-25), so **the keys never match and enrichment is a no-op**. Latent failure: if any file has a text person number, those rows *do* match. Enrichment then adds `personnel_subarea` and `employee_subgroup` keys, which don't exist in any `salaryregister` table, giving "Unknown column" and failing the **whole upload (F)**. It also copies PII and `basic_pay` from a *different month's* master row into fields that are null **(A)**.
14. **`db_utils.py:407-424`, value cleaning against the column types read back from the table.**
    - **INT/BIGINT columns: `int(value) if value else None`.** **`0` becomes NULL (A)**: about 3.2M cells over the full dataset. Fractional floats are **truncated (A)**: 351 values, money and leave days. Non-numeric strings become NULL **(A, silent)**.
    - DECIMAL and TEXT columns: passed through. Extra decimals are rounded by MySQL **(A)**. Values of 1e13 or more overflow *(strict mode: fails wholesale; otherwise clamped; server behaviour, not executed)*.
15. **`db_utils.py:426-441`, `INSERT … ON DUPLICATE KEY UPDATE col = VALUES(col)`, one statement per row.** Any column present in the file overwrites the stored value, including with NULL. That is correct for genuinely blank cells, but combined with step 14 a re-upload turns previously stored zeros into NULL **(A)**.
16. **`main.py:536-541`, a single commit.** On any exception: roll back, best-effort schema undo, then a 500 with `str(exc)`, which leaks PII (finding 6).

All four handlers are `async def` but make blocking pandas and SQLAlchemy calls (`main.py:104, 114, 162, 253`). A ~5k-row upload of about 15k statements blocks the event loop, so every other request waits until it finishes.

---

## 6. Dead and risky code

### 6.1 Commented-out / dead code
- `main.py:198-249`: the `upload_area_master` block, commented out. It is not a valid upsert (§1.2).
- `main.py:307-311`: the `"basic": "basic_salary"` mapping never matches any dataset column.
- `db_utils.py:455-457`: `get_existing_columns()` is unused, exported in `__all__`, and reads the unused `salaryregister` template table.
- `db_utils.py:163-174`: `batch_upsert_employee_master`'s own-session path, unused since Stage 1 (the only caller passes a session). On failure it prints and returns `False`, so a caller would never see the error.
- `db_utils.py:400-402`, `:443-452`: `insert_salary_register`'s own-session path, likewise unused.
- `db_utils.py:186-235`: the enrichment, a no-op on this data (step 13), but still costs a full `SELECT * FROM employee_master` per year table per upload.
- `main.py:350`: `import re` inside the per-column loop.
- `main.py:361`, `:364`: stale comments ("for debugging", "FIXED:").
- `Backend/check.sql`: an empty file. `.vscode/settings.json`: `{}`. `Backend/__pycache__/*.pyc`: 7 tracked binaries.

### 6.2 Exception swallowing
There are no literal bare `except:` clauses, but these `except Exception` blocks discard the error:
- `db_utils.py:11-12`, `:21-22`, `:31-32`: a DB outage reads as "table does not exist" or "no columns". So `GET /salary/all` gives a 404, and an upload attempts `CREATE TABLE` / `ADD COLUMN` on an existing table, then fails with a confusing error.
- `db_utils.py:51-52`: any DB error in `get_employee_from_master` returns `None`, which the endpoint turns into a 404.
- `db_utils.py:76-78`: prints and returns `{}`.
- `main.py:451`, `:456`: intentional (collects undo errors), but still a broad `except Exception`.

### 6.3 `print()` debugging
- `db_utils.py:77`, `db_utils.py:170`. There is no logging configured anywhere.

### 6.4 Hardcoded or fragile config
- `main.py:32-35`: CORS origins are hardcoded and don't include the README's 5173.
- `Frontend/ecl-salary-sight/src/lib/api.ts:1`: `API_BASE = "http://127.0.0.1:8000"` is hardcoded.
- `db.py:8-11`: the DB URL is built with an f-string:
  - A password containing `@`, `:`, `/` or `#` breaks the URL (no `quote_plus`).
  - Missing env vars produce the literal string `None` (e.g. `mysql+pymysql://None:None@None:None/None`), and the error only appears on the first query, where `table_exists` swallows it.
  - There is no `pool_pre_ping`, so idle XAMPP connections go stale.
  - There is no `hide_parameters=True`, which is what makes finding 6 possible.
- `Backend/.env.example`: `DB_USER=root` with an empty password.
- `requirements.txt`: nothing is pinned. The pandas deprecation in step 4 is already firing on pandas 3.1.1.

### 6.5 SQL built by string interpolation
Values are bound in every statement. **Identifiers** are interpolated in all of these:

| Location | What is interpolated | Source of the identifier |
|---|---|---|
| `main.py:569` | table name | `year: int` (FastAPI-validated, so safe as written) |
| `db_utils.py:141-161` | column names, **unquoted**, in `UPDATE employee_master SET …` and `INSERT INTO employee_master (…)` | fixed whitelist `master_fields`, so safe as written |
| `db_utils.py:274`, `:283-289` | table and column names in `CREATE TABLE` | Excel headers |
| `db_utils.py:307` | table, column, type in `ALTER TABLE … ADD COLUMN` | Excel headers |
| `db_utils.py:334`, `:349`, `:357`, `:363`, `:375` | table and column names in DDL / `UPDATE` | year + constants / Excel headers |
| `db_utils.py:427-440` | table and column names, and **bind-parameter names** `:{k}` | Excel headers |

The headers are only partly sanitised (`main.py:268-305`): backticks, tabs, newlines and non-ASCII characters all survive.
- A header containing `` ` `` breaks out of the backtick quoting in every DDL statement above.
- A header with a character that isn't a word character, such as `₹`, produces a bind name SQLAlchemy can't parse. The statement then fails, and the upload fails wholesale.
- There is no length check, so a normalized name over 64 characters fails DDL. None of the dataset's 255 names hit this.

---

*Not covered: `Frontend/` beyond the API client and the upload modal (§2, §1.1), and LangChain/agent work (none exists).*
