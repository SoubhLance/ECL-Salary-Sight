from sqlalchemy import text, inspect
from db import SessionLocal, engine
from typing import Dict, List, Optional, Set


def table_exists(table_name: str) -> bool:
    """Check if a table exists in the database"""
    try:
        inspector = inspect(engine)
        return table_name in inspector.get_table_names()
    except Exception:
        return False


def get_table_columns(table_name: str) -> Set[str]:
    """Get existing columns for a specific table"""
    try:
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name)
        return {col["name"] for col in columns}
    except Exception:
        return set()


def get_table_column_types(table_name: str) -> Dict[str, str]:
    """Get column names and their data types for a specific table"""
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
    except Exception:
        return None
    finally:
        session.close()


def get_all_employees_from_master(session=None) -> Dict:
    """Get ALL employees from employee_master table as a lookup dictionary.

    If a session is given, the read happens inside it (so it sees uncommitted
    writes from the same upload transaction) and errors propagate to the caller.
    """
    if session is not None:
        result = session.execute(text("SELECT * FROM employee_master"))
        lookup = {}
        for row in result:
            row_dict = dict(row._mapping)
            lookup[(row_dict.get("person_no"), row_dict.get("personnel_area"))] = (
                row_dict
            )
        return lookup

    own_session = SessionLocal()
    try:
        return get_all_employees_from_master(own_session)
    except Exception as e:
        print(f"Error fetching employees: {e}")
        return {}
    finally:
        own_session.close()


def batch_upsert_employee_master(employee_records: List[Dict], session=None) -> bool:
    """Batch insert/update employees in employee_master table.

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
            "personnel_subarea",
            "employee_group",
            "employee_subgroup",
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
            "basic_pay",
            "basic_pay_adjustment",
        ]

        for emp in employee_records:
            filtered = {k: v for k, v in emp.items() if k in master_fields}
            if "person_no" not in filtered or "personnel_area" not in filtered:
                continue

            # Check if employee exists
            check_query = text("""
                SELECT COUNT(*) as cnt FROM employee_master 
                WHERE person_no = :person_no AND personnel_area = :personnel_area
            """)
            exists = session.execute(
                check_query,
                {
                    "person_no": filtered["person_no"],
                    "personnel_area": filtered["personnel_area"],
                },
            ).scalar()

            if exists:
                # Update existing
                set_clause = ", ".join(
                    [
                        f"{k} = :{k}"
                        for k in filtered.keys()
                        if k not in ["person_no", "personnel_area"]
                    ]
                )
                if set_clause:
                    update_query = text(f"""
                        UPDATE employee_master SET {set_clause}
                        WHERE person_no = :person_no AND personnel_area = :personnel_area
                    """)
                    session.execute(update_query, filtered)
            else:
                # Insert new
                columns = ", ".join(filtered.keys())
                placeholders = ", ".join([f":{k}" for k in filtered.keys()])
                insert_query = text(f"""
                    INSERT INTO employee_master ({columns}) VALUES ({placeholders})
                """)
                session.execute(insert_query, filtered)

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


def enrich_salary_records_with_master(records: List[Dict], session=None) -> List[Dict]:
    """Enrich salary records with employee_master data - OPTIMIZED VERSION"""
    if not records:
        return []

    # STEP 1: Batch upsert all employees to master
    batch_upsert_employee_master(records, session=session)

    # STEP 2: Get ALL employees from master in one call
    employee_lookup = get_all_employees_from_master(session)

    # STEP 3: Enrich records using in-memory lookup
    enriched_records = []

    for record in records:
        person_no = record.get("person_no")
        personnel_area = record.get("personnel_area")

        if not person_no or not personnel_area:
            enriched_records.append(record)
            continue

        employee_data = employee_lookup.get((person_no, personnel_area))

        if employee_data:
            enriched = record.copy()

            master_to_salary_fields = [
                "employee_name",
                "designation",
                "for_period",
                "personnel_subarea",
                "employee_group",
                "employee_subgroup",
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
                "basic_pay",
                "basic_pay_adjustment",
            ]

            for field in master_to_salary_fields:
                if field in employee_data:
                    if field not in enriched or enriched[field] is None:
                        enriched[field] = employee_data[field]

            enriched_records.append(enriched)
        else:
            enriched_records.append(record)

    return enriched_records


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
    session = SessionLocal()
    try:
        cols = []
        for col_name, col_type in column_definitions.items():
            if col_name in AUDIT_COLUMNS:
                continue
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
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """

        session.execute(text(create_table_sql))
        session.commit()
    except Exception as e:
        session.rollback()
        raise Exception(f"Failed to create table {table_name}: {str(e)}")
    finally:
        session.close()


def add_column(table_name: str, col_name: str, col_type: str):
    """Add a new column to an existing table"""
    session = SessionLocal()
    try:
        # Full SQL types from infer_sql_type (e.g. DECIMAL(15,2), VARCHAR(7))
        # pass through; previously they were all silently downgraded to TEXT.
        alter_sql = f"ALTER TABLE `{table_name}` ADD COLUMN `{col_name}` {to_mysql_type(col_type)} NULL"
        session.execute(text(alter_sql))
        session.commit()
    except Exception as e:
        session.rollback()
        raise Exception(f"Failed to add column {col_name} to {table_name}: {str(e)}")
    finally:
        session.close()


def _run_ddl(sql: str, error_message: str):
    session = SessionLocal()
    try:
        session.execute(text(sql))
        session.commit()
    except Exception as e:
        session.rollback()
        raise Exception(f"{error_message}: {str(e)}")
    finally:
        session.close()


def ensure_updated_at_column(table_name: str) -> bool:
    """Add `updated_at` to tables created before it existed. Returns True if added."""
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
    _run_ddl(f"DROP TABLE IF EXISTS `{table_name}`", f"Failed to drop {table_name}")


def drop_column(table_name: str, col_name: str):
    """Compensating action for a column added by a failed upload."""
    _run_ddl(
        f"ALTER TABLE `{table_name}` DROP COLUMN `{col_name}`",
        f"Failed to drop {col_name} from {table_name}",
    )


def backfill_financial_year(session, table_name: str):
    """Fill financial_year (Apr-Mar, e.g. '2024-25') for rows that predate the column.

    Runs inside the caller's transaction.
    """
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


def insert_salary_register(table_name: str, records: List[Dict], session=None):
    """Upsert records into the specified salary register table.

    Uses INSERT ... ON DUPLICATE KEY UPDATE, updating only the columns present in
    the incoming record. Unlike REPLACE INTO (DELETE + INSERT), this preserves
    columns absent from the current file and preserves `created_at`; `updated_at`
    moves only when a value actually changes.

    If a session is given, writes join the caller's transaction and nothing is
    committed here; otherwise a private session is used and committed.
    """
    if not records:
        return None

    own_session = session is None
    if own_session:
        session = SessionLocal()
    try:
        enriched_records = enrich_salary_records_with_master(records, session=session)
        column_types = get_table_column_types(table_name)

        for record in enriched_records:
            cleaned_record = {}
            for col, value in record.items():
                if col in AUDIT_COLUMNS:
                    continue
                if value is None:
                    cleaned_record[col] = None
                elif col in column_types:
                    col_type = str(column_types[col]).upper()
                    if "BIGINT" in col_type or "INT" in col_type:
                        try:
                            cleaned_record[col] = int(value) if value else None
                        except (ValueError, TypeError):
                            cleaned_record[col] = None
                    else:
                        cleaned_record[col] = value
                else:
                    cleaned_record[col] = value

            keys = list(cleaned_record.keys())
            columns = ", ".join([f"`{k}`" for k in keys])
            placeholders = ", ".join([f":{k}" for k in keys])
            # VALUES(col) rather than the MySQL 8.0.19+ row-alias syntax so this
            # also runs on MariaDB (XAMPP).
            update_cols = [k for k in keys if k not in PRIMARY_KEY_COLUMNS]
            if update_cols:
                update_clause = ", ".join(f"`{k}` = VALUES(`{k}`)" for k in update_cols)
            else:
                update_clause = "`person_no` = `person_no`"

            upsert_query = text(f"""
                INSERT INTO `{table_name}` ({columns}) VALUES ({placeholders})
                ON DUPLICATE KEY UPDATE {update_clause}
            """)
            session.execute(upsert_query, cleaned_record)

        if own_session:
            session.commit()
        return {"status": "success", "rows_inserted": len(enriched_records)}
    except Exception as e:
        if own_session:
            session.rollback()
        raise Exception(f"Failed to insert records: {str(e)}")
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
    "get_existing_columns",
    "get_employee_from_master",
    "get_all_employees_from_master",
    "batch_upsert_employee_master",
    "enrich_salary_records_with_master",
]
