from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.api.deps import get_db_session
from app.api.milp import _heuristic_milp
from app.api.optimizer import router
from app.database import Base
from app.optimizer import solve_optimizer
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


def test_legacy_milp_caps_whole_pack_transfer_to_destination_need(db):
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    facility_a = db.query(models.Facility).filter_by(facility_code="A").one()
    facility_b = db.query(models.Facility).filter_by(facility_code="B").one()

    for stock in db.query(models.Stock).all():
        stock.on_hand = 0
        stock.daily_use = 0
        stock.cover_days = 0
    donor = (
        db.query(models.Stock).filter_by(facility_id=facility_a.id, medicine_id=medicine.id).one()
    )
    recipient = (
        db.query(models.Stock).filter_by(facility_id=facility_b.id, medicine_id=medicine.id).one()
    )
    donor.on_hand = 100
    donor.daily_use = 1
    donor.cover_days = 100
    recipient.daily_use = 1
    recipient.cover_days = 0
    db.commit()

    proposals = _heuristic_milp(db, medicine_code=medicine.code, snapshot_id="SNAP-TEST")
    transfer = next(
        proposal
        for proposal in proposals
        if proposal.from_facility == "A" and proposal.to_facility == "B"
    )
    assert transfer.packs == 1
    assert transfer.quantity == medicine.pack_size


def test_canonical_plan_is_whole_pack_and_covers_expected_routes(db):
    plan = solve_optimizer(db, current_date=date.today(), snapshot_id="SNAP-TEST")
    transfers = plan["transfers"]
    pairs = {(item["medicine_code"], item["from_code"], item["to_code"]) for item in transfers}
    assert ("X", "B", "A") in pairs
    assert ("Y", "A", "B") in pairs
    assert ("Y", "A", "C") in pairs
    assert ("Z", "C", "B") in pairs
    for item in transfers:
        pack_size = db.query(models.Medicine).filter_by(code=item["medicine_code"]).one().pack_size
        assert item["qty_units"] == item["packs"] * pack_size
        assert item["qty_units"] % pack_size == 0
    assert plan["snapshot_id"] == "SNAP-TEST"
    assert plan["horizon_days"] == 14


def test_policy_and_batch_rejections_have_structured_why_not(db):
    facility_b = db.query(models.Facility).filter_by(facility_code="B").one()
    medicine_x = db.query(models.Medicine).filter_by(code="X").one()
    # Batch received yesterday: candidate B→A is rejected before optimization.
    db.add(
        models.Batch(
            facility_id=facility_b.id,
            medicine_id=medicine_x.id,
            batch_number="TOO-NEW",
            batch_id="TOO-NEW",
            receipt_date=date.today() - timedelta(days=1),
            qty_units=24,
            quantity=24,
            expiry_date=datetime.combine(date.today() + timedelta(days=40), datetime.min.time()),
        )
    )
    db.commit()
    plan = solve_optimizer(db, current_date=date.today(), snapshot_id="SNAP-WHY")
    item = next(row for row in plan["why_not_log"] if row["candidate_id"].endswith(":TOO-NEW"))
    assert item["reason_code"] == item["constraint"] == "post_receipt_cooldown"
    assert item["snapshot_id"] == "SNAP-WHY"
    assert item["explanation"]


def test_near_expiry_transfer_is_blocked_by_unconsumable_recipient_batch(db):
    facility_a = db.query(models.Facility).filter_by(facility_code="A").one()
    medicine_x = db.query(models.Medicine).filter_by(code="X").one()
    db.add(
        models.Batch(
            facility_id=facility_a.id,
            medicine_id=medicine_x.id,
            batch_number="RECIPIENT-EXPIRY",
            batch_id="RECIPIENT-EXPIRY",
            receipt_date=date.today() - timedelta(days=20),
            qty_units=100,
            quantity=100,
            expiry_date=datetime.combine(date.today() + timedelta(days=10), datetime.min.time()),
        )
    )
    db.commit()
    plan = solve_optimizer(db, current_date=date.today())
    rejected = [row for row in plan["why_not_log"] if row["reason_code"] == "anti_cannibalization"]
    assert any(
        row["from_id"] == db.query(models.Facility).filter_by(facility_code="B").one().id
        and row["to_id"] == facility_a.id
        for row in rejected
    )


def test_cold_chain_license_and_route_caps_are_hard_constraints(db):
    medicine_y = db.query(models.Medicine).filter_by(code="Y").one()
    medicine_y.cold_chain_required = True
    medicine_y.unit_volume = 0.4
    # Cap A→B below one pack's volume; no Y transfer can use this route.
    route_ab = db.query(models.Route).filter_by(from_id=1, to_id=2).one()
    route_ab.max_volume = 0.1
    route_ac = db.query(models.Route).filter_by(from_id=1, to_id=3).one()
    route_ac.cold_chain_ok = True
    # Isolate recipient capability from the route gate for this rejection assertion.
    facility_c = db.query(models.Facility).filter_by(facility_code="C").one()
    facility_c.cold_chain_capable = False
    medicine_z = db.query(models.Medicine).filter_by(code="Z").one()
    medicine_z.is_controlled = True
    db.commit()
    plan = solve_optimizer(db, current_date=date.today())
    reasons = {row["reason_code"] for row in plan["why_not_log"]}
    assert "cold_chain_route" in reasons
    assert "recipient_cold_chain" in reasons
    assert "route_volume_cap" in reasons
    assert "controlled_license" in reasons


def test_optimizer_http_endpoint_returns_structured_plan(db, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.delenv("VERCEL", raising=False)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: db
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/optimizer/solve",
            json={"current_date": date.today().isoformat()},
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["snapshot_id"].startswith("SNAP-OPT-")
    assert payload["run_id"].startswith("RUN-")
    assert payload["solver"] == "PuLP/HiGHS"
    assert isinstance(payload["why_not_log"], list)
    persisted = db.query(models.OptimizerRun).filter_by(run_id=payload["run_id"]).one()
    assert persisted.snapshot_id == payload["snapshot_id"]
