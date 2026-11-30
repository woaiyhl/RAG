from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from app.core.config import settings

# Create data directory if not exists
os.makedirs(settings.DATA_DIRECTORY, exist_ok=True)

SQLALCHEMY_DATABASE_URL = f"sqlite:///{settings.DATA_DIRECTORY / 'sql_app.db'}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
