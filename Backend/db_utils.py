import logging
import math
import re
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional, Set

from sqlalchemy import text, inspect
from sqlalchemy.exc import OperationalError

from db import SessionLocal, engine

logger = logging.getLogger(__name__)

_TABLE_RE = re.compile(r"^salaryregister\d{4}$")
_COLUMN_RE = re.compile(r"^[a-z0-9_]+$")
_ALLOWED_TABLES = {"employee_master"}


def safe_table(name: str) -> str:
    if _TABLE_RE.match(name) or name in _ALLOWED_TABLES:
        return name
    raise ValueError(f"Illegal table name: {name!r}")


def safe_column(name: str) -> str:
    if _COLUMN_RE.match(name):
        return name
    raise ValueError(f"Illegal column name: {name!r}")


def table_exists(table_name: str) -> bool:
    """Check if a table exists in the database"""
    safe_table(table_name)
    try:
        inspector = inspect(engine)
        return table_name in inspector.get_table_names()
    except OperationalError:
        raise
    except Exception:
        return False


def get_table_columns(table_name: str) -> Set[str]:
    """Get existing columns for a specific table"""
    safe_table(table_name)
    try:
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name)
        return {col["name"] for col in columns}
    except Exception:
        return set()


def get_table_column_types(table_name: str) -> Dict[str, str]:
    """Get column names and their data types for a specific table"""
    safe_table(table_name)
    try:
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name)
        return {col["name"]: str(col["type"]) for col in columns}
    except Exception:
        return {}


def get_employee_from_master(person_no: str, personnel_area: str) -> Optional[Dict]:
    """Get employee details from employee_master table"""
    session = SessionLocal()
    try:
        query = text("""
            SELECT * FROM employee_master 
            WHERE person_no = :person_no AND personnel_area = :personnel_area
            LIMIT 1
        """)
        result = session.execute(
            query, {"person_no": person_no, "personnel_area": personnel_area}
        )
        row = result.fetchone()
        if row:
            return dict(row._mapping)
        return None
    except OperationalError:
        raise
    except Exception:
        return None
    finally:
        session.close()


def batch_upsert_employee_master(employee_records: List[Dict], session=None) -> bool:
    """Batch insert/update employees in employee_master table.

    One row per (person_no, personnel_area); the latest month wins. Uploading an
    older month never overwrites a newer one: every non-key column is only
    updated when the incoming month_year >= the stored one.

    If a session is given, writes join the caller's transaction: nothing is
    committed here and any error is raised so the caller can roll back.
    """
    if not employee_records:
        return True

    own_session = session is None
    if own_session:
        session = SessionLocal()
    try:
        master_fields = [
            "person_no",
            "employee_name",
            "designation",
            "month_year",
            "for_period",
            "personnel_area",
            "personnel_sub_area",
            "employee_group",
            "employee_sub_group",
            "pay_scale_type",
            "pay_scale_area",
            "pay_scale_group",
            "pay_scale_level",
            "bank_account_number",
            "ifsc_code",
            "pf_number",
            "aadhar_no",
            "pan_no",
            "profit_center",
            "cost_center",
        ]

        by_columns = {}
        for emp in employee_records:
            filtered = {k: v for k, v in emp.items() if k in master_fields}
            if "person_no" not in filtered or "personnel_area" not in filtered:
                continue
            by_columns.setdefault(tuple(filtered), []).append(filtered)

        for keys, rows in by_columns.items():
            columns = ", ".join(f"`{safe_column(k)}`" for k in keys)
            placeholders = ", ".join(f":{k}" for k in keys)
            # Keep a newer stored month: each column takes the incoming value
            # only if new.month_year >= the stored month_year. MySQL applies the
            # assignments left to right and later ones see earlier results, so
            # month_year itself must be assigned LAST.
            newer = "new.`month_year` >= employee_master.`month_year`"
            update_cols = [
                k
                for k in keys
                if k not in ("person_no", "personnel_area", "month_year")
            ]
            if "month_year" in keys:
                update_cols.append("month_year")
                assignments = [
                    f"`{safe_column(k)}` = IF({newer}, new.`{safe_column(k)}`, employee_master.`{safe_column(k)}`)"
                    for k in update_cols
                ]
            else:  # no month to compare against: leave existing rows alone
                assignments = ["`person_no` = employee_master.`person_no`"]
            upsert_query = text(f"""
                INSERT INTO employee_master ({columns}) VALUES ({placeholders}) AS new
                ON DUPLICATE KEY UPDATE {", ".join(assignments)}
            """)
            for start in range(0, len(rows), UPSERT_CHUNK_ROWS):
                session.execute(upsert_query, rows[start : start + UPSERT_CHUNK_ROWS])

        if own_session:
            session.commit()
        return True
    except Exception as e:
        if not own_session:
            raise
        session.rollback()
        print(f"Error batch upserting employee_master: {e}")
        return False
    finally:
        if own_session:
            session.close()


# Columns managed by the database itself; never written from upload data.
AUDIT_COLUMNS = {"created_at", "updated_at"}
PRIMARY_KEY_COLUMNS = ("person_no", "personnel_area", "month_year")
FINANCIAL_YEAR_INDEX = "idx_financial_year"


def to_mysql_type(col_type: str) -> str:
    """Map an inferred type to a MySQL column type.

    Full SQL types (e.g. VARCHAR(100), DECIMAL(15,2), INT) pass through unchanged;
    the short aliases numeric/bigint/date are expanded; anything else is TEXT.
    """
    if "(" in col_type or col_type.upper() in {"DATE", "INT", "BIGINT", "TEXT"}:
        return col_type
    if col_type == "numeric":
        return "DECIMAL(15,2)"
    if col_type == "bigint":
        return "BIGINT"
    if col_type == "date":
        return "DATE"
    return "TEXT"


def create_salary_table(table_name: str, column_definitions: Dict[str, str]):
    """
    Create a new salary register table for a specific year
    column_definitions: dict of {column_name: sql_type}
    """
    safe_table(table_name)
    session = SessionLocal()
    try:
        cols = []
        for col_name, col_type in column_definitions.items():
            if col_name in AUDIT_COLUMNS:
                continue
            safe_column(col_name)
            final_type = to_mysql_type(col_type)
            null_constraint = "NOT NULL" if col_name in PRIMARY_KEY_COLUMNS else "NULL"
            cols.append(f"`{col_name}` {final_type} {null_constraint}")

        columns_sql = ",\n    ".join(cols)
        index_sql = (
            f",\n            INDEX `{FINANCIAL_YEAR_INDEX}` (`financial_year`)"
            if "financial_year" in column_definitions
            else ""
        )

        create_table_sql = f"""
        CREATE TABLE `{table_name}` (
            {columns_sql},
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (`person_no`, `personnel_area`, `month_year`){index_sql}
        ) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
        """

        session.execute(text(create_table_sql))
        session.commit()
    except Exception as e:
        session.rollback()
        logger.exception("Failed to create table %s", table_name)
        raise Exception(f"Failed to create table {table_name}") from e
    finally:
        session.close()


def add_column(table_name: str, col_name: str, col_type: str):
    """Add a new column to an existing table"""
    safe_table(table_name)
    safe_column(col_name)
    session = SessionLocal()
    try:
        alter_sql = f"ALTER TABLE `{table_name}` ADD COLUMN `{col_name}` {to_mysql_type(col_type)} NULL"
        session.execute(text(alter_sql))
        session.commit()
    except Exception as e:
        session.rollback()
        logger.exception("Failed to add column %s to %s", col_name, table_name)
        raise Exception(f"Failed to add column {col_name} to {table_name}") from e
    finally:
        session.close()


def _run_ddl(sql: str, error_message: str):
    session = SessionLocal()
    try:
        session.execute(text(sql))
        session.commit()
    except Exception as e:
        session.rollback()
        logger.exception(error_message)
        raise Exception(error_message) from e
    finally:
        session.close()


def ensure_updated_at_column(table_name: str) -> bool:
    """Add `updated_at` to tables created before it existed. Returns True if added."""
    safe_table(table_name)
    if "updated_at" in get_table_columns(table_name):
        return False
    _run_ddl(
        f"ALTER TABLE `{table_name}` ADD COLUMN `updated_at` TIMESTAMP "
        f"DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP",
        f"Failed to add updated_at to {table_name}",
    )
    return True


def ensure_financial_year_index(table_name: str) -> bool:
    """Index `financial_year` if the column exists and isn't indexed yet. Returns True if created."""
    safe_table(table_name)
    if "financial_year" not in get_table_columns(table_name):
        return False
    for idx in inspect(engine).get_indexes(table_name):
        if (idx.get("column_names") or [None])[0] == "financial_year":
            return False
    _run_ddl(
        f"CREATE INDEX `{FINANCIAL_YEAR_INDEX}` ON `{table_name}` (`financial_year`)",
        f"Failed to index financial_year on {table_name}",
    )
    return True


def drop_table(table_name: str):
    """Compensating action for a table created by a failed upload."""
    safe_table(table_name)
    _run_ddl(f"DROP TABLE IF EXISTS `{table_name}`", f"Failed to drop {table_name}")


def drop_column(table_name: str, col_name: str):
    """Compensating action for a column added by a failed upload."""
    safe_table(table_name)
    safe_column(col_name)
    _run_ddl(
        f"ALTER TABLE `{table_name}` DROP COLUMN `{col_name}`",
        f"Failed to drop {col_name} from {table_name}",
    )


def backfill_financial_year(session, table_name: str):
    """Fill financial_year (Apr-Mar, e.g. '2024-25') for rows that predate the column.

    Runs inside the caller's transaction.
    """
    safe_table(table_name)
    session.execute(
        text(f"""
        UPDATE `{table_name}`
        SET financial_year = CASE
            WHEN MONTH(month_year) >= 4
                THEN CONCAT(YEAR(month_year), '-', LPAD(MOD(YEAR(month_year) + 1, 100), 2, '0'))
            ELSE CONCAT(YEAR(month_year) - 1, '-', LPAD(MOD(YEAR(month_year), 100), 2, '0'))
        END
        WHERE financial_year IS NULL
    """)
    )


# Numeric identifiers: always stored as strings, never through float.
ID_COLUMNS = {"person_no", "bank_account_number", "pf_number", "aadhar_no"}
TWO_PLACES = Decimal("0.01")
UPSERT_CHUNK_ROWS = (
    1000  # rows per executemany call (salary and employee_master upserts)
)
DECIMAL_15_2_LIMIT = Decimal("1e13")  # DECIMAL(15,2) holds 13 integer digits


class RowRejected(Exception):
    """A value that can't be stored as-is; the row is skipped and reported."""

    def __init__(self, column: str, value, reason: str):
        self.column = column
        self.value = value
        self.reason = reason
        super().__init__(f"{column}: {reason} ({value!r})")


def _is_blank(value) -> bool:
    return isinstance(value, str) and not value.strip()


def _is_int(value) -> bool:
    # numpy ints are converted to int by json_safe_records; bool is not a number here
    return isinstance(value, int) and not isinstance(value, bool)


def _to_decimal(col: str, value) -> Decimal:
    if _is_blank(value):
        raise RowRejected(col, value, "blank value in a DECIMAL column")
    if isinstance(value, bool):
        raise RowRejected(col, value, "boolean in a DECIMAL column")
    try:
        number = Decimal(str(value).strip()).quantize(TWO_PLACES)
    except InvalidOperation:
        raise RowRejected(col, value, "non-numeric value in a DECIMAL column")
    if not number.is_finite() or abs(number) >= DECIMAL_15_2_LIMIT:
        raise RowRejected(col, value, "value out of range for DECIMAL(15,2)")
    return number


def _to_text(col: str, value) -> str:
    if isinstance(value, str):
        # A blank cell is stored as '' (whitespace-only counts as blank).
        return "" if not value.strip() else value
    if col in ID_COLUMNS:
        if _is_int(value):
            return str(int(value))
        raise RowRejected(col, value, "identifier is not an integer or text")
    if isinstance(value, bool):
        return str(value)
    if _is_int(value):
        # A number landing in a text column is stored as written: 3 -> "3",
        # 202501 -> "202501". No 2-decimal reformatting.
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite value reached the writer for column {col!r}")
        # repr is the shortest round-trip form: 12.5 -> "12.5", 107278.95 -> "107278.95"
        return repr(value)
    return str(value)


def _to_int(col: str, value) -> int:
    if _is_int(value):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value)
    raise RowRejected(col, value, "not a whole number in an INT column")


def convert_value(col: str, value, col_type: str):
    """Convert one cell for a column of the given SQL type.

    Raises ValueError for None/NaN (they must never reach here) and RowRejected
    for a value that can't be stored without changing it.
    """
    if value is None or (isinstance(value, float) and math.isnan(value)):
        raise ValueError(f"None/NaN reached the writer for column {col!r}")
    col_type = col_type.upper()
    if col in PRIMARY_KEY_COLUMNS and _is_blank(value):
        raise RowRejected(col, value, "blank primary key value")
    if "DECIMAL" in col_type or "NUMERIC" in col_type:
        return _to_decimal(col, value)
    if "INT" in col_type:  # INT, BIGINT (year; legacy tables)
        return _to_int(col, value)
    if "CHAR" in col_type or "TEXT" in col_type:
        return _to_text(col, value)
    return value  # DATE (month_year is already 'YYYY-MM-DD'), etc.


def clean_record(record: Dict, column_types: Dict[str, str]) -> Dict:
    """Convert every value of a record by its column's type. See convert_value."""
    cleaned = {}
    for col, value in record.items():
        if col in AUDIT_COLUMNS:
            continue
        if col in column_types:
            cleaned[col] = convert_value(col, value, str(column_types[col]))
        else:
            if value is None:
                raise ValueError(f"None reached the writer for column {col!r}")
            cleaned[col] = value
    return cleaned


def insert_salary_register(
    table_name: str, records: List[Dict], session=None, row_indexes=None
):
    """Upsert records into the specified salary register table.

    Uses INSERT ... ON DUPLICATE KEY UPDATE, updating only the columns present in
    the incoming record. Unlike REPLACE INTO (DELETE + INSERT), this preserves
    columns absent from the current file and preserves `created_at`; `updated_at`
    moves only when a value actually changes.

    If a session is given, writes join the caller's transaction and nothing is
    committed here; otherwise a private session is used and committed.

    Values are converted by column type (see convert_value). A row with a value
    that can't be stored unchanged (e.g. a blank in a DECIMAL column) is written
    to neither table; it is returned in "rejected_rows", keyed by its entry in
    row_indexes (default: position in records).
    """
    safe_table(table_name)
    if not records:
        return {"status": "success", "rows_inserted": 0, "rejected_rows": []}
    if row_indexes is None:
        row_indexes = list(range(len(records)))

    own_session = session is None
    if own_session:
        session = SessionLocal()
    try:
        column_types = get_table_column_types(table_name)

        cleaned_records = []
        rejected_rows = []
        for row_index, record in zip(row_indexes, records):
            try:
                cleaned_records.append(clean_record(record, column_types))
            except RowRejected as r:
                rejected_rows.append(
                    {
                        "row_index": int(row_index),
                        "column": r.column,
                        "raw_value": str(r.value),
                        "reason": r.reason,
                    }
                )

        batch_upsert_employee_master(cleaned_records, session=session)

        # One statement per column set (every record of a file has the same
        # columns, so normally one), executed with a list of records: SQLAlchemy
        # hands it to cursor.executemany and pymysql sends a multi-row INSERT.
        by_columns = {}
        for cleaned_record in cleaned_records:
            by_columns.setdefault(tuple(cleaned_record), []).append(cleaned_record)

        for keys, rows in by_columns.items():
            for k in keys:
                safe_column(k)
            columns = ", ".join([f"`{k}`" for k in keys])
            placeholders = ", ".join([f":{k}" for k in keys])
            update_cols = [k for k in keys if k not in PRIMARY_KEY_COLUMNS]
            if update_cols:
                update_clause = ", ".join(f"`{k}` = new.`{k}`" for k in update_cols)
            else:
                update_clause = "`person_no` = new.`person_no`"

            upsert_query = text(f"""
                INSERT INTO `{table_name}` ({columns}) VALUES ({placeholders}) AS new
                ON DUPLICATE KEY UPDATE {update_clause}
            """)
            for start in range(0, len(rows), UPSERT_CHUNK_ROWS):
                session.execute(upsert_query, rows[start : start + UPSERT_CHUNK_ROWS])

        if own_session:
            session.commit()
        return {
            "status": "success",
            "rows_inserted": len(cleaned_records),
            "rejected_rows": rejected_rows,
        }
    except Exception as e:
        if own_session:
            session.rollback()
        logger.exception("Failed to insert records into %s", table_name)
        raise Exception("Failed to insert records") from e
    finally:
        if own_session:
            session.close()


def get_existing_columns():
    """Get columns from default salaryregister table (deprecated)"""
    return get_table_columns("salaryregister")


__all__ = [
    "table_exists",
    "get_table_columns",
    "get_table_column_types",
    "create_salary_table",
    "add_column",
    "to_mysql_type",
    "ensure_updated_at_column",
    "ensure_financial_year_index",
    "drop_table",
    "drop_column",
    "backfill_financial_year",
    "insert_salary_register",
    "safe_table",
    "safe_column",
    "get_existing_columns",
    "get_employee_from_master",
    "batch_upsert_employee_master",
    "clean_record",
    "convert_value",
    "RowRejected",
]
