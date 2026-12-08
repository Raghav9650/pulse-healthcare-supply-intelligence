"""RBAC, append-only approval evidence, bounded credits, alerts and backstop gates."""

from __future__ import annotations

import json
from math import ceil
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import models

AUTHORIZED = {"pharmacist", "district_officer", "admin"}
OVERRIDE_ROLES = {"district_officer", "admin"}
POLICY_BLOCKS = {"cold_chain_route", "recipient_cold_chain", "controlled_license"}
CREDIT_BUDGET = 1_000_000.0
CENTRAL_DEPOT_CREDIT_CAP = 300_000.0
CREDIT_PER_UNIT = 10.0


def require_role(user: dict[str, str], allowed: set[str]) -> None:
    """Reject missing or unauthorized identities with an HTTP authorization error."""
    if user.get("role") not in AUTHORIZED:
        raise HTTPException(status_code=403, detail="Unknown or unauthorized role")
    if user["role"] not in allowed:
        raise HTTPException(status_code=403, detail="Role is not permitted to perform this action")
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="User identity is required")


def _audit(
    db: Session,
    *,
    event_type: str,
    user: dict[str, str],
    transfer: models.Transfer | None,
    reason_code: str,
    detail: dict[str, Any],
    snapshot_id: str | None = None,
) -> None:
    db.add(
        models.AuditLog(
            event_type=event_type,
            user_id=user["id"],
            user_role=user["role"],
            transfer_id=transfer.id if transfer else None,
            detail=json.dumps({"reason_code": reason_code, **detail}, sort_keys=True),
            snapshot_id=snapshot_id or (transfer.snapshot_id if transfer else None),
        )
    )


def _policy_reason(transfer: models.Transfer) -> str | None:
    try:
        payload = json.loads(transfer.reason or "")
        code = payload.get("reason_code")
    except (json.JSONDecodeError, AttributeError):
        code = transfer.reason
    return code if code in POLICY_BLOCKS else None


def _grant_donor_credit(db: Session, transfer: models.Transfer) -> models.CreditLedger:
    key = f"donor-credit:{transfer.transfer_id}"
    existing = db.query(models.CreditLedger).filter_by(entry_key=key).first()
    if existing:
        return existing
    donor = db.get(models.Facility, transfer.from_facility_id)
    if not donor:
        raise HTTPException(status_code=409, detail="Transfer donor no longer exists")
    amount = transfer.quantity * CREDIT_PER_UNIT
    total_credit = (
        db.query(func.coalesce(func.sum(models.CreditLedger.amount), 0.0)).scalar() or 0.0
    )
    if total_credit + amount > CREDIT_BUDGET:
        raise HTTPException(
            status_code=409, detail="Replenishment credit budget cap would be exceeded"
        )
    if donor.tier.lower() == "central depot" or donor.facility_code == "A":
        central_total = (
            db.query(func.coalesce(func.sum(models.CreditLedger.amount), 0.0))
            .join(models.Facility, models.CreditLedger.facility_id == models.Facility.id)
            .filter(models.Facility.tier == "Central Depot")
            .scalar()
            or 0.0
        )
        if central_total + amount > CENTRAL_DEPOT_CREDIT_CAP:
            raise HTTPException(
                status_code=409, detail="Central-depot replenishment cap would be exceeded"
            )
    balance_before = (
        db.query(func.coalesce(func.sum(models.CreditLedger.amount), 0.0))
        .filter(models.CreditLedger.facility_id == donor.id)
        .scalar()
        or 0.0
    )
    entry = models.CreditLedger(
        entry_key=key,
        facility_id=donor.id,
        entry_type="priority_replenishment_credit",
        amount=amount,
        balance_after=balance_before + amount,
        reason=f"Priority replenishment credit for export {transfer.transfer_id}",
        ref_id=transfer.transfer_id,
        currency="INR",
        description=f"Priority replenishment credit for export {transfer.transfer_id}",
    )
    db.add(entry)
    return entry


def _refresh_stock_metrics(stock: models.Stock) -> None:
    stock.cover_days = stock.on_hand / stock.daily_use if stock.daily_use > 0 else 0
    stock.status = (
        "Critical" if stock.cover_days < 3 else "Watch" if stock.cover_days < 14 else "Healthy"
    )


def _commit_transfer_inventory(db: Session, transfer: models.Transfer) -> str:
    if transfer.from_facility_id == transfer.to_facility_id:
        raise HTTPException(status_code=409, detail="Source and destination facilities must differ")

    medicine = db.get(models.Medicine, transfer.medicine_id)
    if medicine is None:
        raise HTTPException(status_code=409, detail="Transfer medicine no longer exists")
    if medicine.pack_size <= 0 or transfer.quantity != transfer.packs * medicine.pack_size:
        raise HTTPException(
            status_code=409, detail="Transfer quantity no longer matches its whole-pack quantity"
        )

    stocks = (
        db.query(models.Stock)
        .filter(
            models.Stock.facility_id.in_([transfer.from_facility_id, transfer.to_facility_id]),
            models.Stock.medicine_id == transfer.medicine_id,
        )
        .order_by(models.Stock.facility_id)
        .with_for_update()
        .all()
    )
    stock_by_facility = {stock.facility_id: stock for stock in stocks}
    donor_stock = stock_by_facility.get(transfer.from_facility_id)
    recipient_stock = stock_by_facility.get(transfer.to_facility_id)
    if donor_stock is None or recipient_stock is None:
        raise HTTPException(
            status_code=409, detail="Both facilities need a stockcard for this medicine"
        )
    if donor_stock.on_hand < transfer.quantity:
        raise HTTPException(status_code=409, detail="Donor stock is insufficient for this transfer")

    now = models.utcnow()
    batches_query = db.query(models.Batch).filter(
        models.Batch.facility_id == transfer.from_facility_id,
        models.Batch.medicine_id == transfer.medicine_id,
        models.Batch.is_expired.is_(False),
        models.Batch.expiry_date > now,
    )
    if transfer.batch_id:
        batches_query = batches_query.filter(
            (models.Batch.batch_id == transfer.batch_id)
            | (models.Batch.batch_number == transfer.batch_id)
        )
    batches = (
        batches_query.order_by(models.Batch.expiry_date, models.Batch.id).with_for_update().all()
    )
    source_batch = next(
        (
            batch
            for batch in batches
            if (batch.qty_units if batch.qty_units is not None else batch.quantity)
            >= transfer.quantity
        ),
        None,
    )
    if source_batch is None:
        raise HTTPException(
            status_code=409, detail="No eligible donor batch can cover this transfer"
        )

    source_quantity = (
        source_batch.qty_units if source_batch.qty_units is not None else source_batch.quantity
    )
    source_batch.qty_units = source_quantity - transfer.quantity
    source_batch.quantity = source_quantity - transfer.quantity
    source_batch_id = source_batch.batch_id or source_batch.batch_number
    transfer.batch_id = source_batch_id

    destination_batch_id = f"XFER-{transfer.transfer_id}"
    db.add(
        models.Batch(
            facility_id=transfer.to_facility_id,
            medicine_id=transfer.medicine_id,
            batch_number=source_batch.batch_number,
            batch_id=destination_batch_id,
            receipt_date=now.date(),
            qty_units=transfer.quantity,
            quantity=transfer.quantity,
            expiry_date=source_batch.expiry_date,
            is_expired=False,
        )
    )

    donor_stock.on_hand -= transfer.quantity
    recipient_stock.on_hand += transfer.quantity
    _refresh_stock_metrics(donor_stock)
    _refresh_stock_metrics(recipient_stock)

    event_timestamp = now
    effective_date = now.date()
    db.add_all(
        [
            models.StockEvent(
                event_key=f"transfer:{transfer.transfer_id}:out",
                stockcard_id=f"{transfer.from_facility_id}-{transfer.medicine_id}",
                facility_id=transfer.from_facility_id,
                medicine_id=transfer.medicine_id,
                batch_id=source_batch.batch_id,
                event_timestamp=event_timestamp,
                effective_date=effective_date,
                event_type="transfer_out",
                qty_units=-transfer.quantity,
            ),
            models.StockEvent(
                event_key=f"transfer:{transfer.transfer_id}:in",
                stockcard_id=f"{transfer.to_facility_id}-{transfer.medicine_id}",
                facility_id=transfer.to_facility_id,
                medicine_id=transfer.medicine_id,
                batch_id=destination_batch_id,
                event_timestamp=event_timestamp,
                effective_date=effective_date,
                event_type="transfer_in",
                qty_units=transfer.quantity,
            ),
        ]
    )
    db.flush()
    return destination_batch_id


def _complete_approval(db: Session, transfer: models.Transfer) -> str:
    destination_batch_id = _commit_transfer_inventory(db, transfer)
    transfer.state = models.TransferState.approved
    _grant_donor_credit(db, transfer)
    return destination_batch_id


def approve_transfer(
    db: Session, transfer_id: str, user: dict[str, str], reason_code: str = "routine_approval"
) -> dict[str, Any]:
    """Approve an eligible transfer and persist its audit and donor-credit records."""
    require_role(user, AUTHORIZED)
    transfer = (
        db.query(models.Transfer).filter_by(transfer_id=transfer_id).with_for_update().first()
    )
    if transfer is None:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.state == models.TransferState.blocked:
        raise HTTPException(
            status_code=409, detail="Policy-blocked transfer requires dual policy override"
        )
    if transfer.state not in {
        models.TransferState.pending,
        models.TransferState.ready,
        models.TransferState.needs_review,
    }:
        raise HTTPException(
            status_code=409, detail=f"Transfer cannot be approved from state {transfer.state.value}"
        )
    approval = models.TransferApproval(
        transfer_id=transfer.id,
        user_id=user["id"],
        user_role=user["role"],
        action="approve",
        reason_code=reason_code,
    )
    db.add(approval)
    destination_batch_id = _complete_approval(db, transfer)
    _audit(
        db,
        event_type="transfer_approved",
        user=user,
        transfer=transfer,
        reason_code=reason_code,
        detail={
            "approval": "single_authorized_approval",
            "destination_batch_id": destination_batch_id,
        },
    )
    db.commit()
    db.refresh(transfer)
    return {
        "transfer_id": transfer.transfer_id,
        "status": transfer.state.value,
        "donor_credit": transfer.quantity * CREDIT_PER_UNIT,
    }


def override_policy(
    db: Session, transfer_id: str, reason_code: str, user: dict[str, str]
) -> dict[str, Any]:
    """Record a distinct policy override approval and complete it after dual sign-off."""
    require_role(user, OVERRIDE_ROLES)
    transfer = (
        db.query(models.Transfer).filter_by(transfer_id=transfer_id).with_for_update().first()
    )
    if transfer is None:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.state != models.TransferState.blocked or _policy_reason(transfer) is None:
        raise HTTPException(
            status_code=409,
            detail="Transfer has no eligible cold-chain or controlled-drug policy block",
        )
    if reason_code != _policy_reason(transfer):
        raise HTTPException(
            status_code=422, detail="Override reason code must match the recorded policy block"
        )
    prior = (
        db.query(models.TransferApproval)
        .filter_by(transfer_id=transfer.id, action="override")
        .all()
    )
    if any(row.user_id == user["id"] for row in prior):
        raise HTTPException(
            status_code=403, detail="Dual sign-off requires two distinct authorized users"
        )
    approval = models.TransferApproval(
        transfer_id=transfer.id,
        user_id=user["id"],
        user_role=user["role"],
        action="override",
        reason_code=reason_code,
    )
    db.add(approval)
    _audit(
        db,
        event_type="policy_override_signoff",
        user=user,
        transfer=transfer,
        reason_code=reason_code,
        detail={"approval_number": len(prior) + 1},
    )
    if len(prior) == 0:
        db.commit()
        return {
            "transfer_id": transfer.transfer_id,
            "status": "awaiting_second_approval",
            "approvals": 1,
        }
    destination_batch_id = _complete_approval(db, transfer)
    _audit(
        db,
        event_type="policy_override_approved",
        user=user,
        transfer=transfer,
        reason_code=reason_code,
        detail={
            "approvals": [row.user_id for row in prior] + [user["id"]],
            "destination_batch_id": destination_batch_id,
        },
    )
    db.commit()
    return {"transfer_id": transfer.transfer_id, "status": transfer.state.value, "approvals": 2}


def evaluate_backstop(
    db: Session, transfer_id: str, audit_log_id: int, user: dict[str, str]
) -> dict[str, Any]:
    """Apply the audited emergency backstop when observed demand exceeds forecast P90."""
    require_role(user, OVERRIDE_ROLES)
    transfer = db.query(models.Transfer).filter_by(transfer_id=transfer_id).first()
    if transfer is None:
        raise HTTPException(status_code=404, detail="Transfer not found")
    audit = db.get(models.AuditLog, audit_log_id)
    if not audit or audit.transfer_id != transfer.id or audit.event_type != "post_transfer_demand":
        raise HTTPException(
            status_code=409,
            detail="Backstop requires an associated audited post-transfer demand record",
        )
    try:
        evidence = json.loads(audit.detail or "")
        observed = float(evidence["observed_demand"])
        p90 = float(evidence["forecast_p90"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=422,
            detail="Demand audit record must include numeric observed_demand and forecast_p90",
        )
    if observed <= p90:
        raise HTTPException(
            status_code=409,
            detail="Emergency backstop is not permitted unless audited demand exceeds P90",
        )
    existing = db.query(models.BackstopShipment).filter_by(transfer_id=transfer.id).first()
    if existing:
        return {
            "shipment_id": existing.id,
            "quantity_units": existing.quantity_units,
            "created": False,
        }
    shipment = models.BackstopShipment(
        transfer_id=transfer.id,
        observed_demand=observed,
        forecast_p90=p90,
        quantity_units=ceil(observed - p90),
    )
    db.add(shipment)
    _audit(
        db,
        event_type="emergency_backstop_triggered",
        user=user,
        transfer=transfer,
        reason_code="audited_demand_exceeded_p90",
        detail={"observed_demand": observed, "forecast_p90": p90},
    )
    db.commit()
    db.refresh(shipment)
    return {"shipment_id": shipment.id, "quantity_units": shipment.quantity_units, "created": True}


def sync_tiered_alerts(db: Session) -> list[dict[str, Any]]:
    """Reconcile open stock-risk alerts with the current network stockcards."""
    stocks = db.query(models.Stock).all()
    if not stocks:
        return []
    # Batch-load reference data once instead of querying per stockcard.
    medicine_ids = {stock.medicine_id for stock in stocks}
    medicines = {
        m.id: m
        for m in db.query(models.Medicine).filter(models.Medicine.id.in_(medicine_ids)).all()
    }
    facility_ids = {stock.facility_id for stock in stocks}
    alert_types = ("vital_stockout", "replenishment_watch")
    existing_alerts = {
        (alert.facility_id, alert.medicine_id, alert.alert_type): alert
        for alert in db.query(models.Alert)
        .filter(
            models.Alert.facility_id.in_(facility_ids),
            models.Alert.medicine_id.in_(medicine_ids),
            models.Alert.alert_type.in_(alert_types),
        )
        .all()
    }
    results = []
    for stock in stocks:
        medicine = medicines.get(stock.medicine_id)
        if not medicine:
            continue
        if stock.cover_days < 3 and (medicine.ven_tier or "").strip().lower() in {"v", "vital"}:
            alert_type, tier, severity = "vital_stockout", "interruptive", "critical"
            message = f"Vital stock has {stock.cover_days:.1f} days of cover."
        elif stock.cover_days < 14:
            alert_type, tier, severity = "replenishment_watch", "morning_digest", "warning"
            message = f"Stock cover is {stock.cover_days:.1f} days; review replenishment."
        else:
            continue
        alert = existing_alerts.get((stock.facility_id, stock.medicine_id, alert_type))
        if alert is None:
            alert = models.Alert(
                facility_id=stock.facility_id,
                medicine_id=stock.medicine_id,
                alert_type=alert_type,
                tier=tier,
                severity=severity,
                message=message,
                status="open",
                disposition_status="open",
            )
            db.add(alert)
            db.flush()
            existing_alerts[(stock.facility_id, stock.medicine_id, alert_type)] = alert
        results.append(
            {
                "id": alert.id,
                "facility_id": stock.facility_id,
                "medicine_id": stock.medicine_id,
                "tier": alert.tier,
                "severity": alert.severity,
                "status": alert.status,
                "disposition": alert.disposition,
                "message": alert.message,
            }
        )
    db.commit()
    return results
