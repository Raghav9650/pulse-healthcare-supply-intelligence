from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.api.deps import get_db_session
from app.api.forecaster import router as forecaster_router
from app.contracts import ForecasterRequest
from app.database import Base
from app.forecaster import generate_forecast
from app.integrity import recover_demand, run_integrity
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


def test_censored_and_rationed_demand_recovers_but_outbreak_is_preserved():
    today = date.today()
    events = [
        SimpleNamespace(
            effective_date=today - timedelta(days=3),
            qty_units=-10,
            event_type="dispense",
            is_zero_stock=False,
            is_rationed=False,
        ),
        SimpleNamespace(
            effective_date=today - timedelta(days=2),
            qty_units=-2,
            event_type="dispense",
            is_zero_stock=False,
            is_rationed=True,
        ),
        SimpleNamespace(
            effective_date=today - timedelta(days=1),
            qty_units=-40,
            event_type="dispense",
            is_zero_stock=False,
            is_rationed=False,
        ),
    ]
    recovered = recover_demand(
        events, intermittent=False, outbreak_dates={today - timedelta(days=1)}
    )
    assert recovered[today - timedelta(days=2)] > 2
    assert recovered[today - timedelta(days=1)] == 40
    intermittent = recover_demand(
        events, intermittent=True, outbreak_dates={today - timedelta(days=1)}
    )
    assert intermittent[today - timedelta(days=2)] > 2
    assert intermittent[today - timedelta(days=1)] == 40


def test_integrity_lanes_and_auto_adjust_event_are_idempotent(db):
    facility = db.query(models.Facility).filter_by(facility_code="B").one()
    medicine = db.query(models.Medicine).filter_by(code="Z").one()
    db.add(
        models.PhysicalCount(
            facility_id=facility.id,
            medicine_id=medicine.id,
            count_date=date.today(),
            physical_qty=14,
            system_qty=15,
        )
    )
    db.commit()
    first = run_integrity(db)
    second = run_integrity(db)
    auto = [
        row
        for row in first["auto_adjust"]
        if row["facility_id"] == facility.id and row["medicine_id"] == medicine.id
    ]
    assert auto and auto[0]["iri"] == -1 and auto[0]["adjustment_written"]
    assert (
        db.query(models.StockEvent).filter_by(event_key=f"iri-count-{auto[0]['id']}").count() == 1
    )
    assert (
        db.query(models.Stock)
        .filter_by(facility_id=facility.id, medicine_id=medicine.id)
        .one()
        .on_hand
        == 14
    )
    assert len(second["issues"]) == len(first["issues"])
    assert any(row["lane"] == "count_now" and abs(row["iri"]) == 5 for row in first["issues"])


def test_forecast_uses_district_prior_and_returns_ordered_quantiles(db):
    facility = db.query(models.Facility).filter_by(facility_code="A").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    result = generate_forecast(
        db,
        ForecasterRequest(
            facility_id=facility.id,
            medicine_id=medicine.id,
            horizon_days=5,
            current_date=date.today(),
        ),
    )
    series = result.series[0]
    assert series.sparse_history is True
    assert series.model == "district_prior"
    assert all(p.p10 <= p.p50 <= p.p90 <= p.p99 for p in series.points)


def test_intermittent_forecast_uses_named_estimator_and_empirical_quantiles(db):
    today = date.today()
    facility = db.query(models.Facility).filter_by(facility_code="A").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    db.query(models.StockEvent).filter_by(
        facility_id=facility.id,
        medicine_id=medicine.id,
    ).delete()
    for offset in [*range(89, 29, -3), *range(29, -1, -3)]:
        day = today - timedelta(days=offset)
        db.add(
            models.StockEvent(
                event_key=f"croston-{offset}",
                stockcard_id="A-X",
                facility_id=facility.id,
                medicine_id=medicine.id,
                event_timestamp=datetime.combine(day, datetime.min.time()),
                effective_date=day,
                event_type="dispense",
                qty_units=-12,
            )
        )
    db.commit()

    series = generate_forecast(
        db,
        ForecasterRequest(
            facility_id=facility.id, medicine_id=medicine.id, horizon_days=1, current_date=today
        ),
    ).series[0]

    assert series.model == "intermittent_croston"
    assert (
        series.points[0].p10,
        series.points[0].p50,
        series.points[0].p90,
        series.points[0].p99,
    ) == (0, 0, 12, 12)


def test_declining_intermitent_forecast_uses_tsb_estimator(db):
    today = date.today()
    facility = db.query(models.Facility).filter_by(facility_code="A").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    db.query(models.StockEvent).filter_by(
        facility_id=facility.id,
        medicine_id=medicine.id,
    ).delete()
    offsets = [*range(89, 29, -2), *range(29, 19, -2)]
    for offset in offsets:
        day = today - timedelta(days=offset)
        db.add(
            models.StockEvent(
                event_key=f"tsb-{offset}",
                stockcard_id="A-X",
                facility_id=facility.id,
                medicine_id=medicine.id,
                event_timestamp=datetime.combine(day, datetime.min.time()),
                effective_date=day,
                event_type="dispense",
                qty_units=-12,
            )
        )
    db.commit()

    series = generate_forecast(
        db,
        ForecasterRequest(
            facility_id=facility.id, medicine_id=medicine.id, horizon_days=1, current_date=today
        ),
    ).series[0]

    assert series.model == "intermittent_tsb"


def test_forced_forecast_timeout_returns_success_cache(db, monkeypatch):
    import app.api.forecaster as endpoint

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    app = FastAPI()
    app.include_router(forecaster_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: db
    facility = db.query(models.Facility).filter_by(facility_code="A").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    body = {
        "facility_id": facility.id,
        "medicine_id": medicine.id,
        "horizon_days": 3,
        "current_date": date.today().isoformat(),
    }
    headers = {"X-User-Id": "pharmacist-1", "X-User-Role": "pharmacist"}
    with TestClient(app) as client:
        successful = client.post("/api/v1/forecaster/run", json=body, headers=headers)
        assert successful.status_code == 200
        monkeypatch.setattr(
            endpoint, "generate_forecast", lambda *_: (_ for _ in ()).throw(TimeoutError("forced"))
        )
        fallback = client.post("/api/v1/forecaster/run", json=body, headers=headers)
    assert fallback.status_code == 200
    payload = fallback.json()
    assert payload["fallback_used"] is True
    assert payload["fallback_source"] == "cache"
    assert payload["series"] == successful.json()["series"]
