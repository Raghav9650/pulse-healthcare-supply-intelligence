"""FastAPI application for Last-Mile Healthcare Supply Intelligence.

Safe startup hook:
  1. Base.metadata.create_all(bind=engine) first (when models are imported)
  2. If seed_canonical_network is defined and facilities table is empty,
     automatically call seed_canonical_network()
  3. Guarded with explicit checks so early scaffolding never fails startup.
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import engine, Base, SessionLocal, upgrade_sqlite_schema
from . import models
from .seed import seed_canonical_network, seed_failure_injections
from .api import facilities, inventory, transfers, milp, forecast, ledger, optimizer, integrity, forecaster, governance, copilot, stream, simulation

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Upgrade pre-existing SQLite files, ensure the full schema, then seed only an
    # empty facility network. Schema or seed failures must prevent a false healthy startup.
    upgrade_sqlite_schema()
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables ensured via Base.metadata.create_all")
    db = SessionLocal()
    try:
        facility_count = db.query(models.Facility).count()
        if facility_count == 0:
            seed_canonical_network(db)
            logger.info("Canonical network seeded (facilities were empty)")
        else:
            # Idempotently backfill canonical edge-case fixtures on databases created
            # before the ledger/failure-injection seed existed.
            seed_failure_injections(db)
            logger.info("Canonical network already present (%d facilities)", facility_count)
    finally:
        db.close()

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
