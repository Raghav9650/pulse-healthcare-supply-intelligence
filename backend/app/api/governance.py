"""Governance APIs: tiered alerts, approvals, policy overrides and backstops."""

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import (
    AlertDispositionRequest,
    AlertRecord,
    AuditLogRecord,
    CreditLedgerRecord,
    OverridePolicyRequest,
    PolicyOverrideResponse,
    TransferApprovalRequest,
    TransferApprovalResponse,
)
from ..governance import approve_transfer, evaluate_backstop, override_policy, sync_tiered_alerts

router = APIRouter(tags=["governance"])


@router.post("/transfers/{transfer_id}/approve", response_model=TransferApprovalResponse)
def approve(
    transfer_id: str,
    payload: TransferApprovalRequest,
    db: Session = Depends(get_db_session),
    user: dict = Depends(get_current_user_dep),
):
    """Approve a transfer after validating its authorized reason code."""
    return approve_transfer(db, transfer_id, user, payload.reason_code)


@router.post("/transfers/override-policy", response_model=PolicyOverrideResponse)
def policy_override(
    payload: OverridePolicyRequest,
    db: Session = Depends(get_db_session),
    user: dict = Depends(get_current_user_dep),
):
    """Record one distinct sign-off for an eligible policy override."""
    return override_policy(db, payload.transfer_id, payload.reason_code, user)


@router.post("/transfers/{transfer_id}/backstop")
def backstop(
    transfer_id: str,
    audit_log_id: int,
    db: Session = Depends(get_db_session),
    user: dict = Depends(get_current_user_dep),
):
    """Evaluate an emergency backstop against its audited demand record."""
    return evaluate_backstop(db, transfer_id, audit_log_id, user)


@router.get("/alerts", response_model=list[AlertRecord])
def alerts(db: Session = Depends(get_db_session), user: dict = Depends(get_current_user_dep)):
    """Return current tiered alerts with their persisted dispositions."""
    generated = sync_tiered_alerts(db)
    persisted = db.query(models.Alert).order_by(models.Alert.created_at.desc()).all()
    by_id = {row["id"]: row for row in generated}
    for row in persisted:
        by_id.setdefault(
            row.id,
            {
                "id": row.id,
                "facility_id": row.facility_id,
                "medicine_id": row.medicine_id,
                "tier": row.tier,
                "severity": row.severity,
                "status": row.status,
                "disposition_status": row.disposition_status,
                "acknowledged_by": row.acknowledged_by,
                "disposition": row.disposition,
                "created_at": row.created_at,
                "message": row.message,
            },
        )
    for alert in by_id.values():
        alert.setdefault("disposition_status", alert.get("status", "open"))
        alert.setdefault("acknowledged_by", None)
        alert.setdefault("created_at", db.get(models.Alert, alert["id"]).created_at)
    return list(by_id.values())


@router.get("/audit/logs", response_model=list[AuditLogRecord])
def audit_logs(db: Session = Depends(get_db_session), user: dict = Depends(get_current_user_dep)):
    """Return the most recent append-only audit records."""
    rows = (
        db.query(models.AuditLog)
        .order_by(models.AuditLog.created_at.desc(), models.AuditLog.id.desc())
        .limit(500)
        .all()
    )
    return [
        {
            "id": row.id,
            "actor_id": row.actor_id or row.user_id or "system",
            "actor_role": row.actor_role or row.user_role or "system",
            "action": row.action or row.event_type,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "reason_code": row.reason_code,
            "payload_json": row.payload_json or row.detail or "{}",
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.get("/credits", response_model=list[CreditLedgerRecord])
def credit_ledger(
    db: Session = Depends(get_db_session), user: dict = Depends(get_current_user_dep)
):
    """Return recent replenishment credit ledger entries."""
    rows = (
        db.query(models.CreditLedger)
        .order_by(models.CreditLedger.created_at.desc(), models.CreditLedger.id.desc())
        .limit(500)
        .all()
    )
    return [
        {
            "id": row.id,
            "facility_id": row.facility_id,
            "entry_type": row.entry_type,
            "amount": row.amount,
            "balance_after": row.balance_after,
            "reason": row.reason or row.description,
            "ref_id": row.ref_id,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.patch("/alerts/{alert_id}/disposition")
def update_disposition(
    alert_id: int,
    payload: AlertDispositionRequest,
    db: Session = Depends(get_db_session),
    user: dict = Depends(get_current_user_dep),
):
    """Persist an authorized disposition and audit event for an alert."""
    if user.get("role") not in {"pharmacist", "district_officer", "admin"}:
        raise HTTPException(
            status_code=403, detail="Role is not permitted to update alert disposition"
        )
    alert = db.get(models.Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = payload.status
    alert.disposition_status = payload.status
    if payload.status == "acknowledged":
        alert.acknowledged_by = user["id"]
    alert.disposition = json.dumps(
        {"note": payload.disposition, "user_id": user["id"], "user_role": user["role"]}
    )
    db.add(
        models.AuditLog(
            event_type="alert_disposition",
            user_id=user["id"],
            user_role=user["role"],
            facility_id=alert.facility_id,
            detail=json.dumps(
                {
                    "alert_id": alert.id,
                    "status": payload.status,
                    "disposition": payload.disposition,
                },
                sort_keys=True,
            ),
        )
    )
    db.commit()
    return {
        "id": alert.id,
        "facility_id": alert.facility_id,
        "medicine_id": alert.medicine_id,
        "tier": alert.tier,
        "severity": alert.severity,
        "message": alert.message,
        "status": alert.status,
        "disposition_status": alert.disposition_status,
        "acknowledged_by": alert.acknowledged_by,
        "disposition": alert.disposition,
        "created_at": alert.created_at,
    }
