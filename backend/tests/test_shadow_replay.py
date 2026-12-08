import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db_session
from app.api.simulation import router as simulation_router
from app.api.stream import router as stream_router
from app.database import Base
from app.seed import seed_canonical_network


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    seed_canonical_network(session)
    yield session
    session.close()
    engine.dispose()


def test_complete_30_day_chaos_replay_and_stream(db, tmp_path, monkeypatch):
    import app.api.stream as stream_api
    from app import shadow_eval

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(shadow_eval, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(stream_api, "SessionLocal", lambda: db)
    app = FastAPI()
    app.include_router(simulation_router, prefix="/api/v1")
    app.include_router(stream_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: db

    with TestClient(app) as client:
        forbidden = client.post(
            "/api/v1/simulation/chaos-30d",
            json={"seed": 19},
            headers={"X-User-Id": "pharmacist-1", "X-User-Role": "pharmacist"},
        )
        replay = client.post(
            "/api/v1/simulation/chaos-30d",
            json={"seed": 19, "start_date": "2026-12-08"},
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )
        replay_again = client.post(
            "/api/v1/simulation/chaos-30d",
            json={"seed": 19, "start_date": "2026-12-08"},
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )
        stream = client.get(
            "/api/v1/stream/updates?once=true",
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )

    assert forbidden.status_code == 403
    assert replay.status_code == 200, replay.text
    report = replay.json()
    assert replay_again.status_code == 200
    assert replay_again.json()["benchmark"] == report["benchmark"]
    assert report["horizon_days"] == 30
    assert report["period"] == {"start": "2026-12-08", "end": "2027-01-06"}
    assert report["forecast"]["endpoint"] == "/api/v1/forecaster/run"
    assert report["forecast"]["timeout_fallback_used"] is True
    assert report["forecast"]["fallback_source"] == "cache"
    assert set(report["benchmark"]["stockout_days_avoided_by_ven"]) == {"V", "E", "N"}
    assert all(value > 0 for value in report["benchmark"]["stockout_days_avoided_by_ven"].values())
    policy_service = sum(report["benchmark"]["policy"]["service_level_by_day"]) / 30
    naive_service = sum(report["benchmark"]["naive"]["service_level_by_day"]) / 30
    assert policy_service > naive_service
    assert report["expiry_waste_prevented_units"] >= 0
    assert report["audit_log_completeness"]["percent"] == 100
    assert report["policy_breaches"] == {"total": 0, "approved": 0, "unapproved": 0}
    assert len(report["benchmark"]["policy"]["service_level_by_day"]) == 30
    assert all(0 <= value <= 100 for value in report["benchmark"]["policy"]["service_level_by_day"])
    assert (
        report["audit_log_completeness"]["expected"] == report["audit_log_completeness"]["recorded"]
    )
    assert "Stockout days by VEN tier" in report["markdown_report"]
    assert json.loads(open(report["artifacts"]["json"], encoding="utf-8").read())["seed"] == 19
    assert (
        "Unapproved policy breaches"
        in open(report["artifacts"]["markdown"], encoding="utf-8").read()
    )
    assert stream.status_code == 200
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert "event: snapshot" in stream.text
    assert "chaos_replay_completed" in stream.text
