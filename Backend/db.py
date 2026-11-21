from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = (
    f"mysql+pymysql://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}"
    f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
)

# hide_parameters: DB error messages must not carry row values (PII).
engine = create_engine(DATABASE_URL, echo=False, hide_parameters=True)
SessionLocal = sessionmaker(bind=engine)
