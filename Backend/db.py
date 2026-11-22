from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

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
engine = create_engine(DATABASE_URL, echo=False, hide_parameters=True)
SessionLocal = sessionmaker(bind=engine)
