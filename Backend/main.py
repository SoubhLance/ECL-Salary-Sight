from fastapi import FastAPI, HTTPException, Path, Query, Response, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
import pandas as pd
import numpy as np
import io
import logging
import os
import re
import uuid

from db_utils import (
    insert_salary_register,
    add_column,
    table_exists,
    create_salary_table,
    get_table_columns,
    get_employee_from_master,
    ensure_updated_at_column,
    ensure_financial_year_index,
    backfill_financial_year,
    drop_table,
    drop_column,
    safe_table,
    ID_COLUMNS,
)
from db import SessionLocal
from dashboard import router as dashboard_router
from schemas import (
    EmployeeMasterStatsResponse,
    EmployeeResponse,
    SalaryAllResponse,
    is_pii_column,
    strip_pii,
)

# Maximum fraction of rows with an unparseable month_year before the whole upload
# is rejected. 0 means any bad row fails the upload.
MAX_REJECTED_ROW_FRACTION = float(os.getenv("MAX_REJECTED_ROW_FRACTION", "0.05"))

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

app = FastAPI(title="ECL Salary Ingestion API")
app.include_router(dashboard_router)


@app.exception_handler(OperationalError)
async def _db_error(_request, exc):
    eid = uuid.uuid4().hex[:8]
    logger.error("Database unavailable error_id=%s: %s", eid, exc, exc_info=True)
    return Response(
        status_code=503,
        content=f'{{"detail":"Database unavailable","ref":"{eid}"}}',
        media_type="application/json",
    )


_default_origins = "http://localhost:8080,http://127.0.0.1:8080"
_cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", _default_origins).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def exceeds_rejection_limit(rejected: int, total: int) -> bool:
    return bool(rejected) and (
        rejected == total or rejected / total > MAX_REJECTED_ROW_FRACTION
    )


def json_safe_records(df: pd.DataFrame):
    """Convert a DataFrame to records of plain Python values.

    Blank cells are '' and stay ''. NaN/None/inf must never get here (the file is
    read with keep_default_na=False); if one does, fail loudly instead of turning
    it into NULL.
    """
    if not df.columns.is_unique:
        raise ValueError("Duplicate column labels; to_dict would silently drop one")
    records = df.to_dict(orient="records")

    for record in records:
        for key, value in list(record.items()):
            if value is None or (
                isinstance(value, (float, np.floating)) and not np.isfinite(value)
            ):
                raise ValueError(
                    f"Missing/non-finite value in column {key!r}: {value!r}"
                )
            if isinstance(value, (np.integer, np.floating, np.bool_)):
                record[key] = value.item()

    return records


# Type for a column that is blank in every row of the file that creates it.
ALL_BLANK_COLUMN_TYPE = "VARCHAR(255)"


def is_blank(value) -> bool:
    return isinstance(value, str) and not value.strip()


def is_number(value) -> bool:
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(
        value, (bool, np.bool_)
    )


def infer_sql_type(series, column_name: str):
    col = column_name.lower()

    # --- PRIMARY KEY COLUMNS (FORCED TYPES) ---
    if col == "person_no":
        return "VARCHAR(100)"

    if col == "personnel_area":
        return "VARCHAR(100)"

    if col == "month_year":
        return "DATE"

    if col == "year":
        return "INT"

    if col == "financial_year":
        return "VARCHAR(7)"

    if col in ID_COLUMNS:
        return "VARCHAR(100)"

    # --- DATA COLUMNS ---
    # Decided from the cell values, not the pandas dtype: the file is read with
    # dtype=object, so each value keeps the type Excel gave it.
    values = [v for v in series.tolist() if not is_blank(v)]

    if len(values) == 0:
        return ALL_BLANK_COLUMN_TYPE

    # Every numeric column is money/days: DECIMAL, whether the cells are int or float.
    if all(is_number(v) for v in values):
        return "DECIMAL(15,2)"

    return "TEXT"


RENAME_MAP = {
    "name_of_employee": "employee_name",
    "basic": "basic_salary",
    "month": "month_year",
}


def normalize_header(raw: str) -> str:
    normalized = (
        raw.lower()
        .strip()
        .replace(" ", "_")
        .replace("-", "_")
        .replace(".", "_")
        .replace("(", "")
        .replace(")", "")
        .replace("/", "_")
        .replace("\\", "_")
        .replace(":", "_")
        .replace(";", "_")
        .replace(",", "_")
        .replace("'", "")
        .replace('"', "")
        .replace("&", "and")
        .replace("%", "percent")
        .replace("#", "num")
        .replace("@", "at")
        .replace("+", "plus")
        .replace("*", "")
        .replace("=", "")
        .replace("<", "")
        .replace(">", "")
        .replace("?", "")
        .replace("!", "")
        .replace("$", "")
        .replace("^", "")
        .replace("|", "_")
        .replace("[", "")
        .replace("]", "")
        .replace("{", "")
        .replace("}", "")
    )
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return RENAME_MAP.get(normalized, normalized)


# Exact raw header -> column name. Checked before normalization and before the
# positional duplicate rule, so the mapping never depends on column order.
# ee_pf_cont_arr_alt appears only in Jun-24, Dec-24, Feb-25. It contains
# entries/reversals that offset ee_pf_cont_arr (e.g. 3705 / -3705). Total PF
# arrear = ee_pf_cont_arr + ee_pf_cont_arr_alt. Pending mentor confirmation.
HEADER_OVERRIDES = {
    "EE PF Cont Arr": "ee_pf_cont_arr",
    "Ee PF cont Arr": "ee_pf_cont_arr_alt",
}


class HeaderCollisionError(ValueError):
    def __init__(self, collisions):
        self.collisions = collisions
        super().__init__(
            "Different raw headers normalize to the same column name: "
            + "; ".join(
                f"{c['column']!r} <- " + ", ".join(repr(r) for r in c["raw_headers"])
                for c in collisions
            )
        )


def build_column_names(raw_headers):
    """Map raw Excel headers to column names, by position.

    A raw header that repeats keeps its name on the first occurrence and gets
    _2, _3, ... on later ones (CF Others Arr -> cf_others_arr, cf_others_arr_2).
    Two DIFFERENT raw headers that normalize to the same name are an error: we
    can't tell which one the column should be, so nothing is auto-resolved.
    A blank header becomes unnamed_<position>. An exact match in
    HEADER_OVERRIDES takes its name from there instead of normalization.
    """
    names = []
    raw_by_name = {}  # final name -> raw headers that produced it
    occurrences = {}  # raw header -> times seen so far
    for position, raw in enumerate(raw_headers):
        raw_str = "" if raw is None else str(raw)
        base = HEADER_OVERRIDES.get(raw_str) or normalize_header(raw_str)
        if not base:
            name = f"unnamed_{position}"
        else:
            occurrences[raw_str] = occurrences.get(raw_str, 0) + 1
            n = occurrences[raw_str]
            name = base if n == 1 else f"{base}_{n}"
        raw_by_name.setdefault(name, []).append(raw_str)
        names.append(name)

    collisions = [
        {"column": name, "raw_headers": raws}
        for name, raws in raw_by_name.items()
        if len(raws) > 1
    ]
    if collisions:
        raise HeaderCollisionError(collisions)
    return names


def read_salary_excel(file_bytes: bytes) -> pd.DataFrame:
    """Read the first sheet with every cell as Excel gave it.

    keep_default_na=False: a blank cell is '' (not NaN).
    dtype=object: no pandas type coercion, so text like '03' stays '03', ints stay
    ints and a blank in a numeric column can't turn the column into float.
    header=None: the raw header row is read by position, so a repeated header is
    not renamed to 'X.1' by pandas.
    """
    raw = pd.read_excel(
        io.BytesIO(file_bytes), header=None, dtype=object, keep_default_na=False
    )
    df = raw.iloc[1:].reset_index(drop=True)
    df.columns = build_column_names(raw.iloc[0].tolist())
    return df


@app.get("/")
def health():
    return {"status": "running", "database": "MySQL"}


@app.get("/employee/{person_no}/{personnel_area}", response_model=EmployeeResponse)
async def get_employee(
    person_no: str = Path(pattern=r"^\d{6}$"),
    personnel_area: str = Path(pattern=r"^[A-Za-z ]{2,30}$"),
):
    """Get employee details from employee_master"""
    employee = get_employee_from_master(person_no, personnel_area)
    if employee:
        return {"status": "success", "employee": strip_pii(employee)}
    else:
        raise HTTPException(404, f"Employee not found: {person_no} in {personnel_area}")


@app.get("/employee-master/stats", response_model=EmployeeMasterStatsResponse)
async def get_employee_master_stats():
    """Get statistics about employee_master table (counts only, no sample records)"""
    session = SessionLocal()
    try:
        total = session.execute(text("SELECT COUNT(*) FROM employee_master")).scalar()

        dup_result = session.execute(
            text(
                "SELECT COUNT(*) FROM ("
                "  SELECT person_no, personnel_area FROM employee_master"
                "  GROUP BY person_no, personnel_area HAVING COUNT(*) > 1"
                ") d"
            )
        ).scalar()

        unique_count = session.execute(
            text(
                "SELECT COUNT(DISTINCT CONCAT(person_no, '-', personnel_area))"
                " FROM employee_master"
            )
        ).scalar()

        return {
            "status": "success",
            "total_employees": total,
            "unique_employees": unique_count,
            "duplicates_found": dup_result,
        }
    except OperationalError:
        session.close()
        raise
    except Exception:
        eid = uuid.uuid4().hex[:8]
        logger.exception("employee-master/stats error_id=%s", eid)
        raise HTTPException(500, f"Internal error (ref {eid})")
    finally:
        session.close()


# @app.post("/upload/area-master")
# async def upload_area_master(file: UploadFile = File(...)):
#     """Upload and sync area_master table"""

#     if not file.filename.lower().endswith((".xlsx", ".xls")):
#         raise HTTPException(400, "Invalid file type. Only .xlsx or .xls allowed")

#     try:
#         df = pd.read_excel(file.file)
#     except Exception as e:
#         raise HTTPException(400, f"Error reading Excel file: {str(e)}")

#     df.columns = (
#         df.columns.astype(str)
#         .str.lower()
#         .str.strip()
#         .str.replace(" ", "_", regex=False)
#         .str.replace("-", "_", regex=False)
#     )

#     required = {"personnel_area"}
#     if "personnel_area" not in df.columns:
#         raise HTTPException(400, "Missing required column: personnel_area")

#     records = json_safe_records(df)

#     session = SessionLocal()
#     try:
#         for record in records:
#             columns = ", ".join([f"`{k}`" for k in record.keys()])
#             placeholders = ", ".join([f":{k}" for k in record.keys()])
#             update_clause = ", ".join([f"`{k}` = :{k}" for k in record.keys() if k != "area_id"])

#             upsert_query = text(f"""
#                 INSERT INTO area_master ({columns})
#                 VALUES ({placeholders})
#                 ON DUPLICATE KEY UPDATE {update_clause}
#             """)
#             session.execute(upsert_query, record)

#         session.commit()

#         return {
#             "status": "success",
#             "rows_processed": len(records),
#             "message": "Area master data synced successfully"
#         }
#     except Exception as e:
#         session.rollback()
#         raise HTTPException(500, f"Error syncing area_master: {str(e)}")
#     finally:
#         session.close()


@app.post("/upload/salary-xlsx")
async def upload_salary_xlsx(http_response: Response, file: UploadFile = File(...)):
    """Upload and process salary Excel file with year-wise table segregation"""

    if not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(400, "Invalid file type. Only .xlsx or .xls allowed")

    try:
        file_bytes = await file.read()
        df = read_salary_excel(file_bytes)
    except HeaderCollisionError as e:
        raise HTTPException(
            400,
            {
                "status": "rejected",
                "message": f"{e} Rename one of them in the file and re-upload.",
                "header_collisions": e.collisions,
            },
        )
    except Exception:
        eid = uuid.uuid4().hex[:8]
        logger.exception("Excel read error_id=%s", eid)
        raise HTTPException(400, f"Could not read the uploaded file (ref {eid})")

    column_order = df.columns.tolist()

    required = {"person_no", "month_year", "personnel_area"}
    if not required.issubset(df.columns):
        missing = required - set(df.columns)
        raise HTTPException(400, f"Missing required columns: {missing}")

    # Store original values before conversion for debugging
    original_month_year = df["month_year"].copy()

    # FIXED: Better date parsing that handles multiple formats
    # Try parsing with different formats
    df["month_year"] = pd.to_datetime(df["month_year"], format="mixed", errors="coerce")

    # If that fails, try specific format for "January 2025" style dates
    if df["month_year"].isna().any():
        # Try to parse as "Month YYYY" format
        mask = df["month_year"].isna()
        df.loc[mask, "month_year"] = pd.to_datetime(
            original_month_year[mask],
            format="%B %Y",  # e.g., "January 2025"
            errors="coerce",
        )

    # Rows whose month_year could not be parsed are never dropped silently: they
    # are collected and returned, and too many of them fail the whole upload.
    invalid_dates_mask = df["month_year"].isna()
    rejected_rows = [
        {
            "row_index": int(idx),
            "excel_row": int(idx) + 2,  # +1 for 1-based rows, +1 for the header row
            "column": "month_year",
            "raw_value": None if pd.isna(raw) else str(raw),
            "reason": "unparseable date",
        }
        for idx, raw in original_month_year[invalid_dates_mask].items()
    ]
    total_rows = len(df)
    rejected_count = len(rejected_rows)
    rejected_fraction = rejected_count / total_rows if total_rows else 0.0

    if exceeds_rejection_limit(rejected_count, total_rows):
        raise HTTPException(
            422,
            {
                "status": "rejected",
                "message": (
                    f"{rejected_count} of {total_rows} rows ({rejected_fraction:.1%}) have an "
                    f"unparseable month_year, above the {MAX_REJECTED_ROW_FRACTION:.1%} threshold. "
                    "Nothing was written."
                ),
                "total_rows": total_rows,
                "rejected_count": rejected_count,
                "rejected_rows": rejected_rows,
            },
        )

    df = df[~invalid_dates_mask].copy()

    df["year"] = df["month_year"].dt.year
    # Financial year runs Apr -> Mar, e.g. Apr 2024..Mar 2025 = "2024-25".
    # Tables are still partitioned by calendar year (see README).
    fy_start = df["month_year"].dt.year.where(
        df["month_year"].dt.month >= 4, df["month_year"].dt.year - 1
    )
    df["financial_year"] = (
        fy_start.astype(str) + "-" + ((fy_start + 1) % 100).astype(str).str.zfill(2)
    )
    df["month_year"] = df["month_year"].dt.strftime("%Y-%m-%d")

    for derived in ("year", "financial_year"):
        if derived not in column_order:
            column_order.append(derived)

    df = df[column_order]

    # Blanks are '' by construction; a NaN/None here means something upstream
    # changed. Fail before any schema change rather than store NULLs.
    nan_cells = df.isna().sum()
    nan_cells = nan_cells[nan_cells > 0]
    if len(nan_cells):
        raise HTTPException(
            500,
            {
                "status": "failed",
                "message": "NaN/None values found before insert; nothing was written.",
                "nan_cells_by_column": {c: int(n) for c, n in nan_cells.items()},
            },
        )

    years = sorted(int(y) for y in df["year"].unique())

    results = {}
    employees_synced = set()

    # MySQL DDL commits implicitly and cannot be rolled back, so the upload runs in
    # two phases: (1) all schema changes, recorded so they can be undone; (2) all
    # row writes for every year partition plus employee_master in ONE transaction.
    # If anything fails, the transaction is rolled back and the schema changes are
    # reversed, leaving the database as it was before the upload.
    created_tables = []
    added_columns = []  # (table_name, column_name)
    plan = []

    def undo_schema_changes():
        errors = []
        for table_name, col in reversed(added_columns):
            try:
                drop_column(table_name, col)
            except Exception:
                logger.exception(
                    "Rollback: failed to drop column %s.%s", table_name, col
                )
                errors.append(f"{table_name}.{col}")
        for table_name in reversed(created_tables):
            try:
                drop_table(table_name)
            except Exception:
                logger.exception("Rollback: failed to drop table %s", table_name)
                errors.append(table_name)
        return errors

    def fail(stage: str, year_int, exc: Exception):
        eid = uuid.uuid4().hex[:8]
        logger.exception(
            "Upload failed stage=%s year=%s error_id=%s", stage, year_int, eid
        )
        undo_errors = undo_schema_changes()
        rollback_failed = bool(undo_errors)
        if rollback_failed:
            msg = (
                f"Upload failed during {stage} for year {year_int}; no rows were written, "
                f"but some schema changes could not be reverted. (ref {eid})"
            )
        else:
            msg = f"Upload failed during {stage} for year {year_int}; no rows were written. (ref {eid})"
        raise HTTPException(
            500,
            {
                "status": "failed",
                "message": msg,
                "rollback_failed": rollback_failed,
            },
        )

    # Phase 1: schema
    for year_int in years:
        table_name = f"salaryregister{year_int}"
        year_data = df[df["year"] == year_int].copy()
        try:
            if not table_exists(table_name):
                column_definitions = {
                    col: infer_sql_type(year_data[col], col)
                    for col in year_data.columns
                }
                create_salary_table(table_name, column_definitions)
                created_tables.append(table_name)
                results[year_int] = {
                    "table": table_name,
                    "status": "created",
                    "rows": len(year_data),
                }
            else:
                if ensure_updated_at_column(table_name):
                    added_columns.append((table_name, "updated_at"))

                existing_cols = get_table_columns(table_name)
                new_cols = [c for c in year_data.columns if c not in existing_cols]
                for col in new_cols:
                    add_column(table_name, col, infer_sql_type(year_data[col], col))
                    added_columns.append((table_name, col))

                ensure_financial_year_index(table_name)

                results[year_int] = {
                    "table": table_name,
                    "status": "updated",
                    "rows": len(year_data),
                    "new_columns": new_cols,
                }
        except Exception as e:
            fail("schema update", year_int, e)

        plan.append((year_int, table_name, year_data))

    # Phase 2: rows, all years in a single transaction
    session = SessionLocal()
    current_year = None
    value_rejected_rows = []  # rows with a value that can't be stored (e.g. blank money)
    too_many_rejected = False
    try:
        for year_int, table_name, year_data in plan:
            current_year = year_int
            # Rows that predate the financial_year column get it filled in.
            backfill_financial_year(session, table_name)

            records = json_safe_records(year_data)

            outcome = insert_salary_register(
                table_name,
                records,
                session=session,
                row_indexes=year_data.index.tolist(),
            )
            rejected_here = {r["row_index"] for r in outcome["rejected_rows"]}
            for r in outcome["rejected_rows"]:
                r["excel_row"] = r["row_index"] + 2
                value_rejected_rows.append(r)

            unique_employees = set()
            for idx, record in zip(year_data.index, records):
                if idx in rejected_here:
                    continue
                emp_key = f"{record.get('person_no')}_{record.get('personnel_area')}"
                unique_employees.add(emp_key)
                employees_synced.add(emp_key)

            results[year_int]["rows"] = outcome["rows_inserted"]
            results[year_int]["rejected_rows"] = len(rejected_here)
            results[year_int]["unique_employees"] = len(unique_employees)

        too_many_rejected = exceeds_rejection_limit(
            rejected_count + len(value_rejected_rows), total_rows
        )
        if too_many_rejected:
            session.rollback()
        else:
            session.commit()
    except OperationalError:
        session.rollback()
        session.close()
        raise
    except Exception as e:
        session.rollback()
        fail("row upsert", current_year, e)
    finally:
        session.close()

    rejected_rows.extend(value_rejected_rows)
    rejected_count = len(rejected_rows)

    if too_many_rejected:
        undo_errors = undo_schema_changes()
        detail = {
            "status": "rejected",
            "message": (
                f"{rejected_count} of {total_rows} rows were rejected, above the "
                f"{MAX_REJECTED_ROW_FRACTION:.1%} threshold. Nothing was written."
            ),
            "total_rows": total_rows,
            "rejected_count": rejected_count,
            "rejected_rows": rejected_rows,
        }
        if undo_errors:
            detail["schema_rollback_errors"] = undo_errors
        raise HTTPException(422, detail)

    response = {
        "status": "partial" if rejected_count else "success",
        "total_rows_in_file": total_rows,
        "total_rows_processed": len(df) - len(value_rejected_rows),
        "rejected_count": rejected_count,
        "rejected_rows": rejected_rows,
        "employees_synced": len(employees_synced),
        "years_processed": results,
    }
    if rejected_count:
        response["warning"] = (
            f"{rejected_count} row(s) were NOT ingested (see rejected_rows for the reason "
            "per row). Fix them and re-upload; re-uploading is safe (upsert)."
        )
        # 207 so a partial ingest is never a plain 200 success.
        http_response.status_code = 207
    return response


@app.get("/salary/all/{year}", response_model=SalaryAllResponse)
def get_all_salary(
    year: int = Path(ge=2000, le=2100),
    limit: int = Query(ge=1, le=500, description="Rows to return (max 500)"),
    offset: int = Query(default=0, ge=0, description="Row offset"),
):
    table_name = f"salaryregister{year}"
    try:
        safe_table(table_name)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid year: {year}")

    if not table_exists(table_name):
        raise HTTPException(status_code=404, detail=f"No data for year {year}")

    safe_columns = [c for c in get_table_columns(table_name) if not is_pii_column(c)]
    cols_sql = ", ".join(f"`{c}`" for c in safe_columns)

    session = SessionLocal()
    try:
        total = session.execute(text(f"SELECT COUNT(*) FROM `{table_name}`")).scalar()
        rows = (
            session.execute(
                text(f"SELECT {cols_sql} FROM `{table_name}` LIMIT :lim OFFSET :off"),
                {"lim": limit, "off": offset},
            )
            .mappings()
            .all()
        )
        return {
            "year": year,
            "total_records": total,
            "limit": limit,
            "offset": offset,
            "data": [dict(r) for r in rows],
        }
    except OperationalError:
        session.close()
        raise
    except Exception:
        eid = uuid.uuid4().hex[:8]
        logger.exception("/salary/all error_id=%s", eid)
        raise HTTPException(status_code=500, detail=f"Internal error (ref {eid})")
    finally:
        session.close()
