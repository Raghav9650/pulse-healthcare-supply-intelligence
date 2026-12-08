"""Read models and shared forecast orchestration for streams and replay jobs."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from . import models
from .contracts import ForecasterRequest, ForecasterResponse


def latest_update(
    db: Session, *, audit_after: int = 0, stock_event_after: int = 0
) -> dict[str, Any]:
    """Build a small, serializable change envelope for the SSE endpoint."""
    audit_rows = (
        db.query(models.AuditLog)
        .filter(models.AuditLog.id > audit_after)
        .order_by(models.AuditLog.id)
        .limit(100)
        .all()
    )
    stock_rows = (
        db.query(models.StockEvent)
        .filter(models.StockEvent.id > stock_event_after)
        .order_by(models.StockEvent.id)
        .limit(100)
        .all()
    )
    latest_audit_id = (
        db.query(models.AuditLog.id).order_by(models.AuditLog.id.desc()).limit(1).scalar() or 0
    )
    latest_stock_id = (
        db.query(models.StockEvent.id).order_by(models.StockEvent.id.desc()).limit(1).scalar() or 0
    )
    latest_alert = (
        db.query(models.Alert)
        .order_by(models.Alert.created_at.desc(), models.Alert.id.desc())
        .first()
    )
    latest_transfer = (
        db.query(models.Transfer)
        .order_by(models.Transfer.updated_at.desc(), models.Transfer.id.desc())
        .first()
    )
    now = datetime.now(timezone.utc)
    snapshot_id = (
        next((row.snapshot_id for row in reversed(audit_rows) if row.snapshot_id), None)
        or (audit_rows[-1].snapshot_id if audit_rows else None)
        or f"SNAP-{now:%Y%m%dT%H%M%SZ}"
    )
    return {
        "type": "network_update",
        "generated_at": now.isoformat(),
        "snapshot_id": snapshot_id,
        "cursor": {"audit_id": latest_audit_id, "stock_event_id": latest_stock_id},
        "counts": {
            "facilities": db.query(models.Facility).count(),
            "stock_rows": db.query(models.Stock).count(),
            "open_alerts": db.query(models.Alert).filter(models.Alert.status == "open").count(),
            "pending_transfers": db.query(models.Transfer)
            .filter(
                models.Transfer.state.in_(
                    [
                        models.TransferState.pending,
                        models.TransferState.ready,
                        models.TransferState.needs_review,
                    ]
                )
            )
            .count(),
        },
        "latest_transfer": (
            {
                "transfer_id": latest_transfer.transfer_id,
                "status": latest_transfer.state.value,
                "updated_at": latest_transfer.updated_at.isoformat()
                if latest_transfer.updated_at
                else None,
            }
            if latest_transfer
            else None
        ),
        "latest_alert": (
            {
                "id": latest_alert.id,
                "tier": latest_alert.tier,
                "status": latest_alert.status,
                "message": latest_alert.message,
            }
            if latest_alert
            else None
        ),
        "audit_events": [
            {
                "id": row.id,
                "event_type": row.event_type,
                "created_at": row.created_at.isoformat(),
                "snapshot_id": row.snapshot_id,
            }
            for row in audit_rows
        ],
        "stock_events": [
            {
                "id": row.id,
                "event_key": row.event_key,
                "effective_date": row.effective_date.isoformat(),
                "event_type": row.event_type,
            }
            for row in stock_rows
        ],
    }


def run_network_forecasts(
    db: Session, *, current_date: date | None = None, timeout_seconds: float = 2.0
) -> list[ForecasterResponse]:
    """Run forecasts through the same handler used by POST /api/v1/forecaster/run."""
    from .api.forecaster import run_forecaster

    today = current_date or date.today()
    facilities = db.query(models.Facility.id).order_by(models.Facility.id).all()
    medicines = db.query(models.Medicine.id).order_by(models.Medicine.id).all()
    results: list[ForecasterResponse] = []
    for (facility_id,) in facilities:
        for (medicine_id,) in medicines:
            results.append(
                run_forecaster(
                    ForecasterRequest(
                        facility_id=facility_id,
                        medicine_id=medicine_id,
                        horizon_days=14,
                        current_date=today,
                        timeout_seconds=timeout_seconds,
                    ),
                    db,
                )
            )
    return results
