import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

def default_database_path(mode: str) -> str:
    """Keep default simulated and live histories separate. Never move old DBs."""
    filename = "revertops-live.db" if mode == "real" else "revertops-fake.db"
    return os.path.join(os.path.dirname(os.path.dirname(__file__)), filename)


DEFAULT_DB_PATH = default_database_path(os.getenv("REVERTOPS_ADAPTER_MODE", "fake").strip().lower())
DATABASE_URL = os.getenv("REVERTOPS_DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        