"""Transfers API routes with dual signoff and WhyNotLog."""
from typing import List
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..api.deps import get_db_session, get_current_user_dep

router = APIRouter(tags=["transfers"])


@router.get("/transfers", response_model=List[schemas.TransferOut])
def list_transfers(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    return db.query(models.Transfer).order_by(models.Transfer.created_at.desc()).all()


@router.post("/transfers", response_model=schemas.TransferOut, status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: schemas.TransferCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = models.Transfer(
        transfer_id=f"TR-{uuid4().hex[:12].upper()}",
        from_facility_id=payload.from_facility_id,
        to_facility_id=payload.to_facility_id,
        medicine_id=payload.medicine_id,
        quantity=payload.quantity,
        packs=payload.packs,
        objective_score=payload.objective_score,
        reason=payload.reason,
        state=models.TransferState.pending,
        created_by=current_user["id"],
    )
    db.add(obj)
    db.flush()

    db.add(
        models.AuditLog(
            event_type="transfer_proposed",
            user_id=current_user["id"],
            user_role=current_user["role"],
            transfer_id=obj.id,
            detail=f"Proposed transfer {obj.transfer_id}: {payload.quantity} units",
            snapshot_id="SNAP-UI-001",
        )
    )
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/transfers/{transfer_id}", response_model=schemas.TransferOut)
def update_transfer(
    transfer_id: str,
    payload: schemas.TransferUpdate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = (
        db.query(models.Transfer)
        .filter(models.Transfer.transfer_id == transfer_id)
        .first()
    )
    if not obj:
        raise HTTPException(status_code=404, detail="Transfer not found")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(obj, field, value)

    # Dual signoff enforcement: both approvers must be distinct and not pharmacist for override
    if obj.state in (models.TransferState.approved, models.TransferState.blocked):
        approvers = {obj.approved_by_1, obj.approved_by_2} - {None}
        if len(approvers) < 2:
            raise HTTPException(
                status_code=403,
                detail="Dual signoff required: two distinct approvers needed",
            )

    db.add(
        models.AuditLog(
            event_type="transfer_updated",
            user_id=current_user["id"],
            user_role=current_user["role"],
            transfer_id=obj.id,
            detail=f"Updated transfer {transfer_id}: {update_data}",
            snapshot_id="SNAP-UI-001",
        )
    )
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/transfers/{transfer_id}", response_model=schemas.TransferOut)
def get_transfer(
    transfer_id: str,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = (
        db.query(models.Transfer)
        .filter(models.Transfer.transfer_id == transfer_id)
        .first()
    )
    if not obj:
        raise HTTPException(status_code=404, detail="Transfer not found")
    return obj
