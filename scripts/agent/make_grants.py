"""Print GRANT statements for the read-only agent user.

Column-level SELECT on salaryregisterYYYY and employee_master, PII columns
left out, so MySQL itself refuses PII even if check_sql misses something.
Re-run after a new year table or new columns appear.

Run from Backend/:
  $env:PYTHONPATH="."; ..\\venv\\python.exe ..\\scripts\\agent\\make_grants.py > ..\\scripts\\agent\\grants.sql
"""

import re

from sqlalchemy import inspect

from db import engine
from db_utils import safe_column, safe_table
from schemas import is_pii_column

AGENT_USER = "'ecl_agent'@'localhost'"
_SALARY_RE = re.compile(r"^salaryregister\d{4}$")


def main() -> None:
    insp = inspect(engine)
    db_name = safe_column(engine.url.database)
    tables = sorted(t for t in insp.get_table_names() if _SALARY_RE.match(t))
    tables.append("employee_master")

    for table in tables:
        cols = [c["name"] for c in insp.get_columns(table)]
        allowed = [safe_column(c) for c in cols if not is_pii_column(c)]
        blocked = [c for c in cols if is_pii_column(c)]
        col_list = ", ".join(f"`{c}`" for c in allowed)
        print(f"-- {table}: {len(allowed)} granted, blocked: {', '.join(blocked) or 'none'}")
        print(f"GRANT SELECT ({col_list}) ON `{db_name}`.`{safe_table(table)}` TO {AGENT_USER};")


if __name__ == "__main__":
    main()
