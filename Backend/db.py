from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
import os
import pymysql.cursors
from dotenv import load_dotenv


class BatchCursor(pymysql.cursors.Cursor):
    # pymysql splits an executemany INSERT into several statements once one
    # exceeds max_stmt_length (default 1,024,000 bytes). A 1,000-row salary
    # chunk (~190 columns) is ~1.4 MB, so raise it to keep one statement per
    # chunk. Must stay below the server's max_allowed_packet (64 MiB default).
    max_stmt_length = 16 * 1024 * 1024


load_dotenv()

# URL.create escapes special characters in the password (#, >, @, :, /);
# an f-string URL would break on them.
DATABASE_URL = URL.create(
    "mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT") or 3306),
    database=os.getenv("DB_NAME"),
)

# hide_parameters: DB error messages must not carry row values (PII).
engine = create_engine(
    DATABASE_URL,
    echo=False,
    hide_parameters=True,
    connect_args={"cursorclass": BatchCursor},
)
SessionLocal = sessionmaker(bind=engine)
