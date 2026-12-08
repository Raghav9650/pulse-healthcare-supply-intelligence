"""Idempotent stock event ingestion and effective-date ledger snapshots."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import EventIngestResponse, LedgerSnapshot, StockEventIn
from ..governance import AUTHORIZED, require_role

router = APIRouter(tags=["ledger"], dependencies=[Depends(get_current_user_dep)])


def ingest_event(db: Session, event: StockEventIn) -> tuple[models.StockEvent, bool]:
    """Insert an event once and return the persisted row and insertion status."""
    existing = db.query(models.StockEvent).filter_by(event_key=event.event_key).one_or_none()
    if existing:
        return existing, False
    row = models.StockEvent(**event.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # Concurrent retries can race after the preflight lookup; uniqueness is authoritative.
        db.rollback()
        existing = db.query(models.StockEvent).filter_by(event_key=event.event_key).one_or_none()
        if existing:
            return existing, False
        raise
    db.refresh(row)
    return row, True


def calculate_amc(db: Session, facility_id: int, medicine_id: int, as_of: date) -> float:
    """90-day monthlyized consumption, excluding days explicitly marked zero-stock."""
    start = as_of - timedelta(days=89)
    rows = (
        db.query(models.StockEvent)
        .filter(
            models.StockEvent.facility_id == facility_id,
            models.StockEvent.medicine_id == medicine_id,
            models.StockEvent.effective_date >= start,
            models.StockEvent.effective_date <= as_of,
        )
        .order_by(
            models.StockEvent.effective_date,
            models.StockEvent.event_timestamp,
            models.StockEvent.id,
        )
        .all()
    )
    zero_days = {row.effective_date for row in rows if row.is_zero_stock}
    daily: dict[date, int] = {}
    for row in rows:
        if row.event_type in {"dispense", "consumption"} and not row.is_zero_stock:
            daily[row.effective_date] = daily.get(row.effective_date, 0) + abs(row.qty_units)
    eligible_days = 90 - len(zero_days)
    if eligible_days <= 0:
        return 0.0
    return round(
        sum(qty for day, qty in daily.items() if day not in zero_days) * 30 / eligible_days, 2
    )


@router.post("/events/ingest", status_code=202, response_model=EventIngestResponse)
def ingest(
    payload: StockEventIn,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Ingest an idempotent stock event and reconcile its stockcard."""
    require_role(current_user, AUTHORIZED)
    for model, key, value, label in (
        (models.Facility, "id", payload.facility_id, "Facility"),
        (models.Medicine, "id", payload.medicine_id, "Medicine"),
    ):
        if db.query(model).filter(getattr(model, key) == value).first() is None:
            raise HTTPException(status_code=404, detail=f"{label} not found")
    if (
        payload.batch_id
        and db.query(models.Batch).filter_by(batch_id=payload.batch_id).first() is None
    ):
        raise HTTPException(status_code=404, detail="Batch not found")
    row, inserted = ingest_event(db, payload)
    return {"event_key": row.event_key, "inserted": inserted, "ledger_id": row.id}


@router.get("/ledger/snapshot", response_model=LedgerSnapshot)
def ledger_snapshot(
    facility_id: int,
    medicine_id: int,
    as_of: date | None = None,
    db: Session = Depends(get_db_session),
):
    """Return a stockcard snapshot and its ordered source events."""
    effective_through = as_of or date.today()
    facility = db.get(models.Facility, facility_id)
    medicine = db.get(models.Medicine, medicine_id)
    if not facility or not medicine:
        raise HTTPException(status_code=404, detail="Facility or medicine not found")
    events = (
        db.query(models.StockEvent)
        .filter(
            models.StockEvent.facility_id == facility_id,
            models.StockEvent.medicine_id == medicine_id,
            models.StockEvent.effective_date <= effective_through,
        )
        .order_by(
            models.StockEvent.effective_date,
            models.StockEvent.event_timestamp,
            models.StockEvent.id,
        )
        .all()
    )
    on_hand = sum(event.qty_units for event in events)
    return {
        "snapshot_id": f"SNAP-{uuid4().hex[:12].upper()}",
        "generated_at": datetime.now(timezone.utc),
        "facility_id": facility_id,
        "medicine_id": medicine_id,
        "effective_through": effective_through,
        "on_hand_units": on_hand,
        "amc_units_per_month": calculate_amc(db, facility_id, medicine_id, effective_through),
        "ledger_event_count": len(events),
        "events": [
            {
                "event_key": event.event_key,
                "effective_date": event.effective_date,
                "event_timestamp": event.event_timestamp,
                "event_type": event.event_type,
                "qty_units": event.qty_units,
                "is_zero_stock": event.is_zero_stock,
                "is_rationed": event.is_rationed,
            }
            for event in events
        ],
    }
