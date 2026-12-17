from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import DATABASE_URL

connect_args = {}
engine_kwargs = {"echo": False}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
else:
    engine_kwargs["pool_pre_ping"] = True

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    **engine_kwargs,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def add_safe_columns():
    """Apply additive changes across SQLite and PostgreSQL without data loss."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    is_postgres = engine.dialect.name == "postgresql"
    bool_true = "true" if is_postgres else "1"
    bool_false = "false" if is_postgres else "0"
    additions = {
        "users": {"preferred_language": "VARCHAR(10) NOT NULL DEFAULT 'en'"},
        "patients": {
            "care_notes": "TEXT",
            "caregiver_name": "VARCHAR(150)",
            "caregiver_phone": "VARCHAR(30)",
            "caregiver_consent": f"BOOLEAN NOT NULL DEFAULT {bool_false}",
        },
        "medication_schedules": {"duration_days": "INTEGER"},
        "ocr_results": {
            "verified_by_role": "VARCHAR(40)",
            "verified_at": "DATETIME" if not is_postgres else "TIMESTAMP",
            "correction_history_json": "TEXT",
        },
        "healthcare_content": {"seed_key": "VARCHAR(100)"},
        "facilities": {"address": "TEXT", "verified": f"BOOLEAN NOT NULL DEFAULT {bool_true}"},
    }
    with engine.begin() as connection:
        for table, fields in additions.items():
            if table not in tables:
                continue
            columns = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in fields.items():
                if name not in columns:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
        if "healthcare_content" in tables:
            connection.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_healthcare_content_seed_key "
                "ON healthcare_content (seed_key)"
            ))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
