from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import pulp
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main as app_main
from app import models
from app.database import DATABASE_URL, engine, normalize_database_url
from app.api.deps import get_db_session
from app.api.optimizer import router as optimizer_router
from app.contracts import OptimizerResponse
from app.contracts import IntegrityRunResponse
from app.integrity import run_integrity
from app.optimizer import solve_optimizer
from app.seed import seed_canonical_network


@pytest.fixture
def fallback_db():
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(test_engine)
    session = sessionmaker(bind=test_engine, autoflush=False)()
    seed_canonical_network(session)
    yield session
    session.close()
    test_engine.dispose()


def test_application_sqlite_connections_enable_wal_and_foreign_keys():
    if not DATABASE_URL.startswith("sqlite"):
        pytest.skip("SQLite PRAGMAs apply only to SQLite connections")
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        mode = connection.exec_driver_sql("PRAGMA journal_mode").scalar_one().lower()
        if "memory" not in DATABASE_URL:
            assert mode == "wal"
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 30000


@pytest.mark.parametrize(
    ("configured_url", "expected_url"),
    [
        (None, "sqlite:///./app.db"),
        ("postgres://user:pass@host/db", "postgresql+psycopg2://user:pass@host/db"),
        ("postgresql://user:pass@host/db", "postgresql+psycopg2://user:pass@host/db"),
        ("postgresql+psycopg2://user:pass@host/db", "postgresql+psycopg2://user:pass@host/db"),
    ],
)
def test_database_url_normalization(configured_url, expected_url):
    assert normalize_database_url(configured_url) == expected_url


@pytest.mark.parametrize("schema_fails", [False, True])
def test_postgresql_startup_serializes_schema_and_seed(monkeypatch, schema_fails):
    operations = []

    class FakeConnection:
        def execute(self, statement, parameters):
            operations.append(str(statement))

    class FakeSession:
        def execute(self, statement, parameters):
            operations.append(str(statement))

        def query(self, model):
            operations.append("query")
            return SimpleNamespace(count=lambda: 1)

        def close(self):
            operations.append("close")

    def create_all(bind):
        operations.append("create_all")
        if schema_fails:
            raise RuntimeError("schema creation failed")

    @contextmanager
    def begin():
        yield FakeConnection()

    monkeypatch.setattr(app_main, "engine", SimpleNamespace(
        dialect=SimpleNamespace(name="postgresql"),
        begin=begin,
    ))
    monkeypatch.setattr(app_main, "upgrade_sqlite_schema", lambda: None)
    monkeypatch.setattr(app_main.Base.metadata, "create_all", create_all)
    monkeypatch.setattr(app_main, "SessionLocal", lambda: FakeSession())
    monkeypatch.setattr(app_main, "seed_failure_injections", lambda db: operations.append("seed"))

    if schema_fails:
        with pytest.raises(RuntimeError, match="schema creation failed"):
            app_main._initialize_database()
        assert operations == [
            "SELECT pg_advisory_xact_lock(:lock_id)",
            "create_all",
        ]
    else:
        app_main._initialize_database()
        assert operations == [
            "SELECT pg_advisory_xact_lock(:lock_id)",
            "create_all",
            "SELECT pg_advisory_xact_lock(:lock_id)",
            "query",
            "seed",
            "close",
        ]


def test_governance_and_substitution_tables_have_canonical_columns():
    expected = {
        "atc_substitutes": {"id", "medicine_id", "substitute_medicine_id", "conversion_ratio", "clinical_notes"},
        "credit_ledger": {"id", "facility_id", "entry_type", "amount", "balance_after", "reason", "ref_id", "created_at"},
        "audit_logs": {"id", "actor_id", "actor_role", "action", "target_type", "target_id", "reason_code", "payload_json", "created_at"},
        "alerts": {"id", "facility_id", "medicine_id", "tier", "severity", "message", "disposition_status", "acknowledged_by", "created_at"},
    }
    for table, columns in expected.items():
        assert columns <= {column.name for column in models.Base.metadata.tables[table].columns}


def test_integrity_run_matches_its_strict_api_contract(fallback_db):
    result = run_integrity(fallback_db, today=date.today())
    parsed = IntegrityRunResponse.model_validate(result)
    assert parsed.as_of == date.today()
    assert parsed.issues


def test_optimizer_uses_whole_pack_fallback_when_solver_is_not_optimal(fallback_db, monkeypatch):
    monkeypatch.setattr(pulp.LpProblem, "solve", lambda self, solver=None: -1)
    result = solve_optimizer(fallback_db, current_date=date.today(), snapshot_id="SNAP-FALLBACK")
    assert result["solver"] == "deterministic_heuristic_fallback"
    assert result["fallback_reason"]
    assert all(row["qty_units"] == row["packs"] * 12 for row in result["transfers"])
    assert all(row["snapshot_id"] == "SNAP-FALLBACK" for row in result["transfers"])
    OptimizerResponse.model_validate(result)

    app = FastAPI()
    app.include_router(optimizer_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: fallback_db
    with TestClient(app) as client:
        response = client.post("/api/v1/optimizer/solve", json={"current_date": date.today().isoformat()})
    assert response.status_code == 200, response.text
    assert response.json()["solver"] == "deterministic_heuristic_fallback"
