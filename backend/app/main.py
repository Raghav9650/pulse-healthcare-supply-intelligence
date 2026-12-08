"""FastAPI application and database startup for healthcare supply intelligence."""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.engine import Connection

from .database import engine, Base, SessionLocal, upgrade_sqlite_schema
from . import models
from .seed import seed_canonical_network, seed_failure_injections
from .api import facilities, inventory, transfers, milp, forecast, ledger, optimizer, integrity, forecaster, governance, copilot, stream, simulation

logger = logging.getLogger("uvicorn.error")
_POSTGRES_STARTUP_LOCK_ID = 0x50554C53


def _seed_network(bind: Connection | None = None) -> None:
    db = SessionLocal(bind=bind)
    try:
        facility_count = db.query(models.Facility).count()
        if facility_count == 0:
            seed_canonical_network(db)
            logger.info("Canonical network seeded (facilities were empty)")
        else:
            # Backfill canonical fixtures for databases created before these seeds existed.
            seed_failure_injections(db)
            logger.info("Canonical network already present (%d facilities)", facility_count)
    finally:
        db.close()


def _initialize_database() -> None:
    # Upgrade pre-existing SQLite files before ensuring the full schema.
    upgrade_sqlite_schema()
    if engine.dialect.name != "postgresql":
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables ensured via Base.metadata.create_all")
        _seed_network()
        return

    # Vercel can start multiple instances at once; PostgreSQL enum/table DDL is
    # not safe when concurrent create_all calls race.
    with engine.connect() as connection:
        connection.execute(
            text("SELECT pg_advisory_lock(:lock_id)"),
            {"lock_id": _POSTGRES_STARTUP_LOCK_ID},
        )
        connection.commit()
        try:
            Base.metadata.create_all(bind=connection)
            logger.info("Database tables ensured via Base.metadata.create_all")
            _seed_network(bind=connection)
        finally:
            connection.rollback()
            unlocked = connection.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"),
                {"lock_id": _POSTGRES_STARTUP_LOCK_ID},
            ).scalar_one()
            connection.commit()
            if not unlocked:
                raise RuntimeError("PostgreSQL startup advisory lock was not held")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema or seed failures must prevent a false healthy startup.
    _initialize_database()

    yield


app = FastAPI(
    title="Last-Mile Healthcare Supply Intelligence",
    version="0.1.0",
    lifespan=lifespan,
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
for vercel_host in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    host = os.getenv(vercel_host)
    if host:
        allowed_origins.append(host if "://" in host else f"https://{host}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-User-Id", "X-User-Role"],
)


# Health
@app.get("/health")
def health():
    return {"status": "ok"}


# Mount routers
app.include_router(facilities.router, prefix="/api/v1")
app.include_router(inventory.router, prefix="/api/v1")
app.include_router(transfers.router, prefix="/api/v1")
app.include_router(milp.router, prefix="/api/v1")
app.include_router(forecast.router, prefix="/api/v1")
app.include_router(ledger.router, prefix="/api/v1")
app.include_router(optimizer.router, prefix="/api/v1")
app.include_router(integrity.router, prefix="/api/v1")
app.include_router(forecaster.router, prefix="/api/v1")
app.include_router(governance.router, prefix="/api/v1")
app.include_router(copilot.router, prefix="/api/v1")
app.include_router(stream.router, prefix="/api/v1")
app.include_router(simulation.router, prefix="/api/v1")
