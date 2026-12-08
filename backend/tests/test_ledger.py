from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.api.ledger import StockEventIn, calculate_amc, ingest_event
from app.contracts import ForecastQuantile
from app.database import Base
from app.seed import seed_canonical_network


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    yield session
    session.close()
    engine.dispose()


def canonical_ids(db):
    seed_canonical_network(db)
    return db.query(models.Facility).filter_by(facility_code="A").one(), db.query(
        models.Medicine
    ).filter_by(code="X").one()


def make_event(facility_id, medicine_id, *, key, effective, timestamp, qty, zero=False):
    return StockEventIn(
        event_key=key,
        stockcard_id="A-X",
        facility_id=facility_id,
        medicine_id=medicine_id,
        event_timestamp=timestamp,
        effective_date=effective,
        event_type="dispense",
        qty_units=qty,
        is_zero_stock=zero,
    )


def test_duplicate_event_key_is_ignored(db):
    facility, medicine = canonical_ids(db)
    payload = make_event(
        facility.id,
        medicine.id,
        key="retry-1",
        effective=date.today(),
        timestamp=datetime.now(timezone.utc),
        qty=-7,
    )
    first, inserted_first = ingest_event(db, payload)
    second, inserted_second = ingest_event(db, payload)
    assert inserted_first is True
    assert inserted_second is False
    assert first.id == second.id
    assert db.query(models.StockEvent).filter_by(event_key="retry-1").count() == 1


def test_backdated_sync_replays_by_effective_date(db):
    facility, medicine = canonical_ids(db)
    now = datetime.now(timezone.utc)
    later = make_event(
        facility.id,
        medicine.id,
        key="arrived-first",
        effective=date.today() - timedelta(days=2),
        timestamp=now - timedelta(days=5),
        qty=-2,
    )
    backdated = make_event(
        facility.id,
        medicine.id,
        key="arrived-later",
        effective=date.today() - timedelta(days=9),
        timestamp=now,
        qty=3,
    )
    ingest_event(db, later)
    ingest_event(db, backdated)
    ordered = (
        db.query(models.StockEvent)
        .filter_by(facility_id=facility.id, medicine_id=medicine.id)
        .order_by(
            models.StockEvent.effective_date,
            models.StockEvent.event_timestamp,
            models.StockEvent.id,
        )
        .all()
    )
    keys = [event.event_key for event in ordered]
    assert keys.index("arrived-later") < keys.index("arrived-first")


def test_amc_excludes_zero_stock_days(db):
    facility, medicine = canonical_ids(db)
    db.query(models.StockEvent).delete()
    db.commit()
    today = date.today()
    day = today - timedelta(days=4)
    base = datetime.now(timezone.utc)
    ingest_event(
        db,
        make_event(
            facility.id,
            medicine.id,
            key="normal-consumption",
            effective=day,
            timestamp=base,
            qty=-30,
        ),
    )
    ingest_event(
        db,
        make_event(
            facility.id,
            medicine.id,
            key="zero-stock-consumption",
            effective=day + timedelta(days=1),
            timestamp=base,
            qty=-900,
            zero=True,
        ),
    )
    result = calculate_amc(db, facility.id, medicine.id, today)
    assert result == round(30 * 30 / 89, 2)


def test_failure_injection_seed_is_idempotent(db):
    canonical_ids(db)
    counts = (
        db.query(models.StockEvent).count(),
        db.query(models.PhysicalCount).count(),
        db.query(models.Surveillance).count(),
    )
    seed_canonical_network(db)
    assert counts == (
        db.query(models.StockEvent).count(),
        db.query(models.PhysicalCount).count(),
        db.query(models.Surveillance).count(),
    )
    assert (
        db.query(models.PhysicalCount)
        .filter(models.PhysicalCount.physical_qty < models.PhysicalCount.system_qty)
        .count()
        >= 1
    )
    assert db.query(models.StockEvent).filter_by(is_rationed=True).count() >= 1


def test_forecast_quantiles_must_be_ordered():
    ForecastQuantile(period=date.today(), p10=1, p50=2, p90=3, p99=4)
    with pytest.raises(ValueError):
        ForecastQuantile(period=date.today(), p10=4, p50=2, p90=3, p99=5)
