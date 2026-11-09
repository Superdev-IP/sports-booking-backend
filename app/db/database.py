from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Înlocuiește cu datele tale de conectare la PostgreSQL
SQLALCHEMY_DATABASE_URL = "postgresql+psycopg://postgres:cristi27@localhost:5432/campus_sports"

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()