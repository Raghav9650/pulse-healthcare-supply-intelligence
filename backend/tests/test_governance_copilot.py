import json
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.api.copilot import router as copilot_router
from app.api.deps import get_db_session
from app.api.governance import router as governance_router
from app.database import Base
from app.governance import approve_transfer, override_policy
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


@pytest.fixture(autouse=True)
def demo_auth(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")


def blocked_transfer(db, code="cold_chain_route"):
    source = db.query(models.Facility).filter_by(facility_code="B").one()
    destination = db.query(models.Facility).filter_by(facility_code="C").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    transfer = models.Transfer(
        transfer_id="TR-BLOCKED-1",
        from_facility_id=source.id,
        to_facility_id=destination.id,
        medicine_id=medicine.id,
        quantity=12,
        packs=1,
        batch_id="BN-X-B-001",
        state=models.TransferState.blocked,
        reason=json.dumps({"reason_code": code}),
    )
    db.add(transfer)
    db.commit()
    return transfer


def test_single_user_override_is_blocked_then_two_distinct_officers_succeed(db):
    transfer = blocked_transfer(db)
    first = {"id": "officer-1", "role": "district_officer"}
    second = {"id": "admin-1", "role": "admin"}
    waiting = override_policy(db, transfer.transfer_id, "cold_chain_route", first)
    assert waiting == {
        "transfer_id": transfer.transfer_id,
        "status": "awaiting_second_approval",
        "approvals": 1,
    }
    with pytest.raises(HTTPException) as error:
        override_policy(db, transfer.transfer_id, "cold_chain_route", first)
    assert error.value.status_code == 403
    success = override_policy(db, transfer.transfer_id, "cold_chain_route", second)
    assert success["status"] == "approved" and success["approvals"] == 2
    assert (
        db.query(models.TransferApproval)
        .filter_by(transfer_id=transfer.id, action="override")
        .count()
        == 2
    )
    assert {
        row.user_id
        for row in db.query(models.TransferApproval).filter_by(transfer_id=transfer.id).all()
    } == {"officer-1", "admin-1"}
    assert (
        db.query(models.CreditLedger)
        .filter_by(entry_key=f"donor-credit:{transfer.transfer_id}")
        .one()
        .amount
        == 120
    )
    assert (
        db.query(models.AuditLog)
        .filter_by(transfer_id=transfer.id, event_type="policy_override_signoff")
        .count()
        == 2
    )
    donor_stock = (
        db.query(models.Stock)
        .filter_by(facility_id=transfer.from_facility_id, medicine_id=transfer.medicine_id)
        .one()
    )
    recipient_stock = (
        db.query(models.Stock)
        .filter_by(facility_id=transfer.to_facility_id, medicine_id=transfer.medicine_id)
        .one()
    )
    assert (donor_stock.on_hand, recipient_stock.on_hand) == (88, 32)
    assert (
        db.query(models.StockEvent)
        .filter(models.StockEvent.event_key.like(f"transfer:{transfer.transfer_id}:%"))
        .count()
        == 2
    )


def test_pharmacist_cannot_override_and_policy_reason_must_match(db):
    transfer = blocked_transfer(db, "controlled_license")
    with pytest.raises(HTTPException) as error:
        override_policy(
            db, transfer.transfer_id, "controlled_license", {"id": "pharm", "role": "pharmacist"}
        )
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as mismatch:
        override_policy(
            db, transfer.transfer_id, "cold_chain_route", {"id": "do", "role": "district_officer"}
        )
    assert mismatch.value.status_code == 422


def test_approved_transfer_creates_bounded_donor_credit(db):
    donor = db.query(models.Facility).filter_by(facility_code="B").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    transfer = models.Transfer(
        transfer_id="TR-APPROVE-1",
        from_facility_id=donor.id,
        to_facility_id=donor.id + 1,
        medicine_id=medicine.id,
        quantity=24,
        packs=2,
        batch_id="BN-X-B-001",
        state=models.TransferState.pending,
    )
    db.add(transfer)
    db.commit()
    result = approve_transfer(
        db, transfer.transfer_id, {"id": "pharm-1", "role": "pharmacist"}, "routine"
    )
    assert result["status"] == "approved" and result["donor_credit"] == 240
    assert (
        db.query(models.CreditLedger).filter_by(entry_key="donor-credit:TR-APPROVE-1").count() == 1
    )
    donor_stock = (
        db.query(models.Stock).filter_by(facility_id=donor.id, medicine_id=medicine.id).one()
    )
    recipient_stock = (
        db.query(models.Stock).filter_by(facility_id=donor.id + 1, medicine_id=medicine.id).one()
    )
    assert (donor_stock.on_hand, recipient_stock.on_hand) == (76, 44)
    source_batch = db.query(models.Batch).filter_by(batch_id="BN-X-B-001").one()
    received_batch = db.query(models.Batch).filter_by(batch_id="XFER-TR-APPROVE-1").one()
    assert (source_batch.qty_units, received_batch.qty_units) == (36, 24)
    assert (
        db.query(models.StockEvent)
        .filter(models.StockEvent.event_key.like("transfer:TR-APPROVE-1:%"))
        .count()
        == 2
    )
    with pytest.raises(HTTPException) as repeat:
        approve_transfer(
            db, transfer.transfer_id, {"id": "pharm-1", "role": "pharmacist"}, "routine"
        )
    assert repeat.value.status_code == 409
    assert donor_stock.on_hand == 76
    assert (
        db.query(models.CreditLedger).filter_by(entry_key="donor-credit:TR-APPROVE-1").count() == 1
    )


def test_approval_rejects_insufficient_stock_without_partial_commit(db):
    donor = db.query(models.Facility).filter_by(facility_code="B").one()
    recipient = db.query(models.Facility).filter_by(facility_code="C").one()
    medicine = db.query(models.Medicine).filter_by(code="X").one()
    donor_stock = (
        db.query(models.Stock).filter_by(facility_id=donor.id, medicine_id=medicine.id).one()
    )
    donor_stock.on_hand = 6
    transfer = models.Transfer(
        transfer_id="TR-INSUFFICIENT-1",
        from_facility_id=donor.id,
        to_facility_id=recipient.id,
        medicine_id=medicine.id,
        quantity=12,
        packs=1,
        batch_id="BN-X-B-001",
        state=models.TransferState.pending,
    )
    db.add(transfer)
    db.commit()

    with pytest.raises(HTTPException) as error:
        approve_transfer(
            db, transfer.transfer_id, {"id": "pharm-1", "role": "pharmacist"}, "routine"
        )

    assert error.value.status_code == 409
    assert donor_stock.on_hand == 6
    assert transfer.state == models.TransferState.pending
    assert (
        db.query(models.CreditLedger)
        .filter_by(entry_key=f"donor-credit:{transfer.transfer_id}")
        .count()
        == 0
    )
    assert (
        db.query(models.StockEvent)
        .filter(models.StockEvent.event_key.like(f"transfer:{transfer.transfer_id}:%"))
        .count()
        == 0
    )


def test_copilot_requires_confirmation_and_rejects_unknown_actions(db):
    app = FastAPI()
    app.include_router(copilot_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: db
    run_timestamp = datetime.now(timezone.utc).isoformat()
    db.add(
        models.OptimizerRun(
            run_id="RUN-COPILOT-1",
            snapshot_id="SNAP-COPILOT",
            run_timestamp=run_timestamp,
            plan_json=json.dumps({"transfers": []}),
        )
    )
    db.commit()
    stamp = {"run_id": "RUN-COPILOT-1"}
    with TestClient(app) as client:
        unconfirmed = client.post(
            "/api/v1/copilot/query",
            json={
                **stamp,
                "query": "run scenario",
                "action": "what_if",
                "scenario": "monsoon",
                "confirmed": False,
            },
            headers={"X-User-Id": "pharm-1", "X-User-Role": "pharmacist"},
        )
        unknown = client.post(
            "/api/v1/copilot/query",
            json={**stamp, "query": "mutate", "action": "delete_stock", "confirmed": True},
            headers={"X-User-Id": "pharm-1", "X-User-Role": "pharmacist"},
        )
        confirmed = client.post(
            "/api/v1/copilot/query",
            json={
                **stamp,
                "query": "run scenario",
                "action": "what_if",
                "scenario": "monsoon",
                "confirmed": True,
            },
            headers={"X-User-Id": "pharm-1", "X-User-Role": "pharmacist"},
        )
        unknown_run = client.post(
            "/api/v1/copilot/query",
            json={"run_id": "RUN-UNKNOWN", "query": "read"},
            headers={"X-User-Id": "pharm-1", "X-User-Role": "pharmacist"},
        )
        forged_context = client.post(
            "/api/v1/copilot/query",
            json={
                **stamp,
                "query": "read",
                "snapshot_id": "SNAP-FORGED",
                "milp_run_timestamp": run_timestamp,
            },
            headers={"X-User-Id": "pharm-1", "X-User-Role": "pharmacist"},
        )
    assert unconfirmed.status_code == 400
    assert unknown.status_code == 422
    assert unknown_run.status_code == 404
    assert forged_context.status_code == 422
    assert confirmed.status_code == 200
    payload = confirmed.json()
    assert payload["confirmed"] is True and payload["snapshot_id"] == "SNAP-COPILOT"
    assert datetime.fromisoformat(
        payload["milp_run_timestamp"].replace("Z", "+00:00")
    ) == datetime.fromisoformat(run_timestamp)


def test_backstop_requires_audited_demand_over_p90(db):
    transfer = blocked_transfer(db)
    audit = models.AuditLog(
        event_type="post_transfer_demand",
        transfer_id=transfer.id,
        user_id="system",
        user_role="admin",
        detail=json.dumps({"observed_demand": 120, "forecast_p90": 100}),
    )
    db.add(audit)
    db.commit()
    app = FastAPI()
    app.include_router(governance_router, prefix="/api/v1")
    app.dependency_overrides[get_db_session] = lambda: db
    with TestClient(app) as client:
        response = client.post(
            f"/api/v1/transfers/{transfer.transfer_id}/backstop?audit_log_id={audit.id}",
            headers={"X-User-Id": "district-1", "X-User-Role": "district_officer"},
        )
    assert response.status_code == 200
    assert response.json()["quantity_units"] == 20
