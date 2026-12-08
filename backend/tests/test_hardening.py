import json
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import jwt
import pulp
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app import main as app_main
from app import models
from app.api import deps as auth_deps
from app.api.deps import get_current_user, get_db_session
from app.api.inventory import router as inventory_router
from app.api.optimizer import router as optimizer_router
from app.api.transfers import router as transfers_router
from app.contracts import IntegrityRunResponse, OptimizerResponse
from app.database import (
    DATABASE_URL,
    engine,
    normalize_database_url,
    require_deployment_database_url,
)
from app.integrity import run_integrity
from app.optimizer import solve_optimizer
from app.seed import seed_canonical_network


@pytest.fixture
def fallback_db():
    test_engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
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


def test_vercel_requires_a_persistent_database_url():
    with pytest.raises(RuntimeError, match="DATABASE_URL must be configured"):
        require_deployment_database_url(None, is_vercel=True)


def test_local_database_keeps_sqlite_fallback():
    require_deployment_database_url(None, is_vercel=False)


def test_demo_identity_headers_fail_closed_outside_explicit_local_mode(monkeypatch):
    def request_with(headers=None):
        return Request(
            {
                "type": "http",
                "headers": [
                    (key.lower().encode(), value.encode()) for key, value in (headers or {}).items()
                ],
            }
        )

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(HTTPException) as production:
        get_current_user(request_with({"X-User-Id": "admin", "X-User-Role": "admin"}))
    assert production.value.status_code == 401

    monkeypatch.setenv("APP_ENV", "development")
    assert get_current_user(request_with({"X-User-Id": "demo-1", "X-User-Role": "admin"})) == {
        "id": "demo-1",
        "role": "admin",
    }
    with pytest.raises(HTTPException) as missing:
        get_current_user(request_with())
    assert missing.value.status_code == 401
    with pytest.raises(HTTPException) as invalid_role:
        get_current_user(request_with({"X-User-Id": "demo-1", "X-User-Role": "superuser"}))
    assert invalid_role.value.status_code == 403


def test_api_routes_deny_simulated_identity_on_production_deployments(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    client = TestClient(app_main.app)
    response = client.get(
        "/api/v1/facilities",
        headers={"X-User-Id": "admin", "X-User-Role": "admin"},
    )
    client.close()
    assert response.status_code == 401


def test_cors_preflight_allows_bearer_authorization_header():
    client = TestClient(app_main.app)
    response = client.options(
        "/api/v1/facilities",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    client.close()

    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


def test_supabase_asymmetric_access_token_uses_verified_claims(monkeypatch):
    supabase_url = "https://pulse-auth.example"
    monkeypatch.setenv("SUPABASE_URL", supabase_url)
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {
            "sub": "verified-user",
            "aud": "authenticated",
            "iss": f"{supabase_url}/auth/v1",
            "exp": 4_102_444_800,
            "app_metadata": {"role": "district_officer"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    class TestJwksClient:
        def get_signing_key_from_jwt(self, _token):
            return SimpleNamespace(key=private_key.public_key())

    monkeypatch.setattr(auth_deps, "_jwks_client", lambda _url: TestJwksClient())
    request = Request(
        {
            "type": "http",
            "headers": [
                (b"authorization", f"Bearer {token}".encode()),
                (b"x-user-id", b"spoofed-admin"),
                (b"x-user-role", b"admin"),
            ],
        }
    )

    assert get_current_user(request) == {"id": "verified-user", "role": "district_officer"}


def test_supabase_access_token_with_invalid_signature_is_rejected(monkeypatch):
    supabase_url = "https://pulse-auth.example"
    monkeypatch.setenv("SUPABASE_URL", supabase_url)
    issuer_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    unrelated_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {
            "sub": "forged-user",
            "aud": "authenticated",
            "iss": f"{supabase_url}/auth/v1",
            "exp": 4_102_444_800,
            "app_metadata": {"role": "admin"},
        },
        issuer_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    class TestJwksClient:
        def get_signing_key_from_jwt(self, _token):
            return SimpleNamespace(key=unrelated_key.public_key())

    monkeypatch.setattr(auth_deps, "_jwks_client", lambda _url: TestJwksClient())
    request = Request(
        {
            "type": "http",
            "headers": [(b"authorization", f"Bearer {token}".encode())],
        }
    )

    with pytest.raises(HTTPException) as invalid:
        get_current_user(request)
    assert invalid.value.status_code == 401


def test_supabase_shared_secret_token_is_verified_by_auth_service(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://pulse-auth.example")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "public-test-key")
    token = jwt.encode({"sub": "test-user"}, "test-signing-secret", algorithm="HS256")
    calls = []

    def auth_response(url, headers, timeout):
        calls.append((url, headers, timeout))
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"id": "verified-user", "app_metadata": {"role": "admin"}},
        )

    monkeypatch.setattr(auth_deps.httpx, "get", auth_response)
    request = Request(
        {
            "type": "http",
            "headers": [(b"authorization", f"Bearer {token}".encode())],
        }
    )

    assert get_current_user(request) == {"id": "verified-user", "role": "admin"}
    assert calls == [
        (
            "https://pulse-auth.example/auth/v1/user",
            {"apikey": "public-test-key", "Authorization": f"Bearer {token}"},
            5,
        )
    ]


def test_transfer_state_cannot_be_patched_directly():
    app = FastAPI()
    app.include_router(transfers_router, prefix="/api/v1")
    with TestClient(app) as client:
        response = client.patch(
            "/api/v1/transfers/TR-UNTRUSTED",
            json={
                "state": "approved",
                "approved_by_1": "attacker-1",
                "approved_by_2": "attacker-2",
            },
        )
    assert response.status_code == 405


def test_optimizer_proposals_are_server_stamped_and_cannot_be_replayed(fallback_db, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    source = fallback_db.query(models.Facility).filter_by(facility_code="B").one()
    destination = fallback_db.query(models.Facility).filter_by(facility_code="A").one()
    medicine = fallback_db.query(models.Medicine).filter_by(code="X").one()
    proposal = {
        "transfer_id": "TR-RECORDED-PROPOSAL",
        "from_id": source.id,
        "to_id": destination.id,
        "medicine_id": medicine.id,
        "qty_units": 12,
        "packs": 1,
        "batch_id": "BN-X-B-001",
    }
    fallback_db.add(
        models.OptimizerRun(
            run_id="RUN-RECORDED-1",
            snapshot_id="SNAP-RECORDED-1",
            run_timestamp="2026-12-08T12:00:00+00:00",
            plan_json=json.dumps({"transfers": [proposal]}),
        )
    )
    fallback_db.commit()
    app = FastAPI()
    app.include_router(transfers_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: fallback_db
    headers = {"X-User-Id": "pharmacist-1", "X-User-Role": "pharmacist"}
    body = {
        "from_facility_id": source.id,
        "to_facility_id": destination.id,
        "medicine_id": medicine.id,
        "quantity": 12,
        "packs": 1,
        "batch_id": "BN-X-B-001",
        "optimizer_run_id": "RUN-RECORDED-1",
        "proposal_id": "TR-RECORDED-PROPOSAL",
    }
    with TestClient(app) as client:
        created = client.post("/api/v1/transfers", json=body, headers=headers)
        replayed = client.post("/api/v1/transfers", json=body, headers=headers)
        tampered = client.post(
            "/api/v1/transfers", json={**body, "quantity": 24, "packs": 2}, headers=headers
        )

    assert created.status_code == 201
    assert created.json()["transfer_id"] == proposal["transfer_id"]
    assert created.json()["snapshot_id"] == "SNAP-RECORDED-1"
    assert created.json()["milp_run_id"] == "RUN-RECORDED-1"
    assert replayed.status_code == 409
    assert tampered.status_code == 409


def test_inventory_creation_validates_references_and_derives_stock_fields(fallback_db, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    facility = models.Facility(facility_code="D", name="New facility", tier="PHC")
    fallback_db.add(facility)
    fallback_db.commit()
    medicine = fallback_db.query(models.Medicine).filter_by(code="X").one()
    app = FastAPI()
    app.include_router(inventory_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: fallback_db
    headers = {"X-User-Id": "pharmacist-1", "X-User-Role": "pharmacist"}
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/stock",
            json={
                "facility_id": facility.id,
                "medicine_id": medicine.id,
                "on_hand": 10,
                "daily_use": 2,
                "cover_days": 999,
                "status": "Healthy",
            },
            headers=headers,
        )
        duplicate = client.post(
            "/api/v1/stock",
            json={
                "facility_id": facility.id,
                "medicine_id": medicine.id,
                "on_hand": 10,
                "daily_use": 2,
            },
            headers=headers,
        )
        invalid_batch = client.post(
            "/api/v1/batches",
            json={
                "facility_id": facility.id,
                "medicine_id": medicine.id,
                "batch_number": "B-1",
                "qty_units": 8,
                "quantity": 12,
                "expiry_date": "2027-01-01T00:00:00",
            },
            headers=headers,
        )
        missing_facility = client.post(
            "/api/v1/batches",
            json={
                "facility_id": 999,
                "medicine_id": medicine.id,
                "batch_number": "B-2",
                "quantity": 12,
                "expiry_date": "2027-01-01T00:00:00",
            },
            headers=headers,
        )

    assert created.status_code == 201
    assert created.json()["cover_days"] == 5
    assert created.json()["status"] == "Watch"
    assert duplicate.status_code == 409
    assert invalid_batch.status_code == 422
    assert missing_facility.status_code == 404


def test_optimizer_reports_invalid_persisted_inventory_as_client_error(fallback_db, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    stock = fallback_db.query(models.Stock).first()
    stock.on_hand = -1
    fallback_db.commit()
    app = FastAPI()
    app.include_router(optimizer_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: fallback_db
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/optimizer/solve",
            json={},
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )
    assert response.status_code == 422
    assert "negative inventory" in response.json()["detail"]


def test_vercel_never_accepts_demo_identity_headers(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.setenv("VERCEL", "1")
    request = Request(
        {
            "type": "http",
            "headers": [(b"x-user-id", b"admin"), (b"x-user-role", b"admin")],
        }
    )
    with pytest.raises(HTTPException) as error:
        get_current_user(request)
    assert error.value.status_code == 401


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

    monkeypatch.setattr(
        app_main,
        "engine",
        SimpleNamespace(
            dialect=SimpleNamespace(name="postgresql"),
            begin=begin,
        ),
    )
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
        "atc_substitutes": {
            "id",
            "medicine_id",
            "substitute_medicine_id",
            "conversion_ratio",
            "clinical_notes",
        },
        "credit_ledger": {
            "id",
            "facility_id",
            "entry_type",
            "amount",
            "balance_after",
            "reason",
            "ref_id",
            "created_at",
        },
        "audit_logs": {
            "id",
            "actor_id",
            "actor_role",
            "action",
            "target_type",
            "target_id",
            "reason_code",
            "payload_json",
            "created_at",
        },
        "alerts": {
            "id",
            "facility_id",
            "medicine_id",
            "tier",
            "severity",
            "message",
            "disposition_status",
            "acknowledged_by",
            "created_at",
        },
    }
    for table, columns in expected.items():
        assert columns <= {column.name for column in models.Base.metadata.tables[table].columns}


def test_integrity_run_matches_its_strict_api_contract(fallback_db):
    result = run_integrity(fallback_db, today=date.today())
    parsed = IntegrityRunResponse.model_validate(result)
    assert parsed.as_of == date.today()
    assert parsed.issues


def test_optimizer_uses_whole_pack_fallback_when_solver_is_not_optimal(fallback_db, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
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
        response = client.post(
            "/api/v1/optimizer/solve",
            json={"current_date": date.today().isoformat()},
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["solver"] == "deterministic_heuristic_fallback"
