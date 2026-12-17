
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


# Resolve the absolute project root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_database_path(mode: str) -> str:
    """Keep live and simulated histories separate."""
    filename = (
        "revertops-live.db"
        if mode == "real"
        else "revertops-fake.db"
    )

    return (PROJECT_ROOT / filename).as_posix()


ADAPTER_MODE = os.getenv(
    "REVERTOPS_ADAPTER_MODE", "fake"
).strip().lower()

DEFAULT_DB_PATH = default_database_path(ADAPTER_MODE)

DATABASE_URL = os.getenv("REVERTOPS_DATABASE_URL")

if not DATABASE_URL:
    # Do not silently initialize a missing live database.
    if ADAPTER_MODE == "real" and not Path(DEFAULT_DB_PATH).is_file():
        raise RuntimeError(
            f"Live database not found: {DEFAULT_DB_PATH}"
        )

    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH}"


connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args
)

# Report the actual selected database during startup.
if engine.url.get_backend_name() == "sqlite":
    print(f"[RevertOps] Database: {engine.url.database}")

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
