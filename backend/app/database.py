"""SQLAlchemy database configuration.

SQLite by default for zero-setup local execution; PostgreSQL compatible
via DATABASE_URL environment variable.
"""

import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker


def normalize_database_url(database_url: str | None) -> str:
    """Normalize supported PostgreSQL URLs and default to local SQLite."""
    if database_url is None:
        return "sqlite:///./app.db"
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg2://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return database_url


def require_deployment_database_url(database_url: str | None, *, is_vercel: bool) -> None:
    """Prevent Vercel from silently starting with ephemeral SQLite storage."""
    if is_vercel and not database_url:
        raise RuntimeError("DATABASE_URL must be configured for Vercel deployments.")


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL"))

is_sqlite = DATABASE_URL.startswith("sqlite:")
connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=not is_sqlite)


if is_sqlite:

    @event.listens_for(engine, "connect")
    def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
        """Enable WAL and enforce foreign keys for every pooled SQLite connection."""
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA cache_size=-64000")
        finally:
            cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def upgrade_sqlite_schema() -> None:
    """Additive migration for databases created by the Part 0 prototype."""
    if not DATABASE_URL.startswith("sqlite:"):
        return
    additions = {
        "facilities": {
            "district_id": "VARCHAR",
            "cold_chain_capable": "BOOLEAN NOT NULL DEFAULT 0",
            "controlled_license": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "medicines": {
            "ven_tier": "VARCHAR",
            "pack_size": "INTEGER NOT NULL DEFAULT 12",
            "unit_volume": "FLOAT NOT NULL DEFAULT 0",
            "cold_chain_required": "BOOLEAN NOT NULL DEFAULT 0",
            "is_controlled": "BOOLEAN NOT NULL DEFAULT 0",
            "atc_code": "VARCHAR",
        },
        "batches": {"batch_id": "VARCHAR", "receipt_date": "DATE", "qty_units": "INTEGER"},
        "transfers": {"batch_id": "VARCHAR", "received_at": "DATETIME"},
        "alerts": {
            "tier": "VARCHAR NOT NULL DEFAULT 'passive'",
            "status": "VARCHAR NOT NULL DEFAULT 'open'",
            "disposition": "TEXT",
            "disposition_status": "VARCHAR(24) NOT NULL DEFAULT 'open'",
            "acknowledged_by": "VARCHAR(120)",
        },
        "atc_substitutes": {
            "conversion_ratio": "FLOAT NOT NULL DEFAULT 1.0",
            "clinical_notes": "TEXT",
        },
        "credit_ledger": {
            "entry_type": "VARCHAR(40) NOT NULL DEFAULT 'credit'",
            "balance_after": "FLOAT NOT NULL DEFAULT 0",
            "reason": "TEXT NOT NULL DEFAULT ''",
            "ref_id": "VARCHAR(160)",
        },
        "audit_logs": {
            "actor_id": "VARCHAR(120)",
            "actor_role": "VARCHAR(40)",
            "action": "VARCHAR(100)",
            "target_type": "VARCHAR(80)",
            "target_id": "VARCHAR(160)",
            "reason_code": "VARCHAR(80)",
            "payload_json": "TEXT",
        },
    }
    with engine.begin() as connection:
        for table, columns in additions.items():
            present = {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
            if not present:
                continue
            for name, definition in columns.items():
                if name not in present:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                    )
        atc_columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(atc_substitutes)")
        }
        if "equivalence_ratio" in atc_columns and "conversion_ratio" in atc_columns:
            connection.exec_driver_sql(
                "UPDATE atc_substitutes SET conversion_ratio = equivalence_ratio "
                "WHERE equivalence_ratio IS NOT NULL AND conversion_ratio = 1.0"
            )
        alert_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(alerts)")}
        if {"status", "disposition_status"}.issubset(alert_columns):
            connection.exec_driver_sql(
                "UPDATE alerts SET disposition_status = status WHERE status IS NOT NULL"
            )
        audit_columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(audit_logs)")
        }
        if {"event_type", "action"}.issubset(audit_columns):
            connection.exec_driver_sql(
                "UPDATE audit_logs SET action = event_type WHERE action IS NULL"
            )
        if {"user_id", "actor_id"}.issubset(audit_columns):
            connection.exec_driver_sql(
                "UPDATE audit_logs SET actor_id = user_id WHERE actor_id IS NULL"
            )
        if {"user_role", "actor_role"}.issubset(audit_columns):
            connection.exec_driver_sql(
                "UPDATE audit_logs SET actor_role = user_role WHERE actor_role IS NULL"
            )
        tables = {
            row[0]
            for row in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "batches" in tables:
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_batches_batch_id ON batches(batch_id)"
            )


def get_db():
    """Yield a request-scoped session and always close it after use."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
