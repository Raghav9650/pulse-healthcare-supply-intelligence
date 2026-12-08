"""FastAPI application and database startup for healthcare supply intelligence."""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import models
from .api import (
    copilot,
    facilities,
    forecast,
    forecaster,
    governance,
    integrity,
    inventory,
    ledger,
    milp,
    optimizer,
    simulation,
    stream,
    transfers,
)
from .api.deps import get_current_user_dep
from .database import (
    Base,
    SessionLocal,
    engine,
    require_deployment_database_url,
    upgrade_sqlite_schema,
)
from .seed import seed_canonical_network, seed_failure_injections

logger = logging.getLogger("uvicorn.error")
_POSTGRES_STARTUP_LOCK_ID = 0x50554C534532


def _seed_network() -> None:
    db = SessionLocal()
    try:
        if engine.dialect.name == "postgresql":
            db.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"),
                {"lock_id": _POSTGRES_STARTUP_LOCK_ID},
            )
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
    require_deployment_database_url(
        os.getenv("DATABASE_URL"),
        is_vercel=bool(os.getenv("VERCEL")),
    )
    # Upgrade pre-existing SQLite files before ensuring the full schema.
    upgrade_sqlite_schema()
    if engine.dialect.name == "postgresql":
        # Transaction-scoped lock serializes DDL across concurrent serverless startups.
        with engine.begin() as connection:
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"),
                {"lock_id": _POSTGRES_STARTUP_LOCK_ID},
            )
            Base.metadata.create_all(bind=connection)
    else:
        Base.metadata.create_all(bind=engine)
    logger.info("Database tables ensured via Base.metadata.create_all")
    _seed_network()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database and canonical seed before serving requests."""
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
    allow_headers=["Authorization", "Content-Type", "X-User-Id", "X-User-Role"],
)


# Health
@app.get("/health")
def health():
    """Report that the API process is responsive."""
    return {"status": "ok"}


# Mount routers
_api_dependencies = [Depends(get_current_user_dep)]
app.include_router(facilities.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(inventory.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(transfers.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(milp.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(forecast.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(ledger.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(optimizer.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(integrity.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(forecaster.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(governance.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(copilot.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(stream.router, prefix="/api/v1", dependencies=_api_dependencies)
app.include_router(simulation.router, prefix="/api/v1", dependencies=_api_dependencies)
