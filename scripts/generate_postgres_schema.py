"""Regenerate the non-destructive PostgreSQL schema from SQLAlchemy models."""
from pathlib import Path
import sys

from sqlalchemy import create_mock_engine

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.database import Base
from app import models  # noqa: F401 - registers every ORM table on Base.metadata


OUTPUT = ROOT / "scripts" / "init_postgres.sql"
statements: list[str] = []


def collect(statement, *args, **kwargs):
    rendered = str(statement.compile(dialect=engine.dialect)).strip()
    if rendered:
        statements.append(rendered + ";")


engine = create_mock_engine("postgresql://", collect)
Base.metadata.create_all(engine)

header = """-- VillageCare PostgreSQL schema generated from app/models.py.
-- Safe for creating a new empty database. This file contains no DROP statements.
-- Application startup also applies additive columns for databases from older versions.

"""
OUTPUT.write_text(header + "\n\n".join(statements) + "\n", encoding="utf-8")
print(f"Wrote {OUTPUT.relative_to(ROOT)} with {len(Base.metadata.tables)} tables.")
