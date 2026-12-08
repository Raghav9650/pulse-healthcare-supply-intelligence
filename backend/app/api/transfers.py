"""Transfers API routes with dual signoff and WhyNotLog."""

import json
from typing import List
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..api.deps import get_current_user_dep, get_db_session
from ..governance import AUTHORIZED, require_role

router = APIRouter(tags=["transfers"])


@router.get("/transfers", response_model=List[schemas.TransferOut])
def list_transfers(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """List transfers in reverse chronological order."""
    return db.query(models.Transfer).order_by(models.Transfer.created_at.desc()).all()


@router.post("/transfers", response_model=schemas.TransferOut, status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: schemas.TransferCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Create a transfer after validating its route, batch, and optimizer provenance."""
    require_role(current_user, AUTHORIZED)
    if payload.from_facility_id == payload.to_facility_id:
        raise HTTPException(status_code=422, detail="Source and destination facilities must differ")
    for facility_id in (payload.from_facility_id, payload.to_facility_id):
        if db.get(models.Facility, facility_id) is None:
            raise HTTPException(status_code=404, detail=f"Facility {facility_id} not found")
    medicine = db.get(models.Medicine, payload.medicine_id)
    if medicine is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    if medicine.pack_size <= 0 or payload.quantity != payload.packs * medicine.pack_size:
        raise HTTPException(
            status_code=422, detail="Transfer quantity must equal packs multiplied by pack size"
        )
    if payload.batch_id:
        batch = db.query(models.Batch).filter_by(batch_id=payload.batch_id).first()
        if (
            batch is None
            or batch.facility_id != payload.from_facility_id
            or batch.medicine_id != payload.medicine_id
        ):
            raise HTTPException(
                status_code=422, detail="Batch must belong to the source facility and medicine"
            )
        available = batch.qty_units if batch.qty_units is not None else batch.quantity
        if batch.is_expired or batch.expiry_date <= models.utcnow() or available < payload.quantity:
            raise HTTPException(
                status_code=409, detail="Selected batch is expired or has insufficient quantity"
            )

    snapshot_id = None
    milp_run_id = None
    transfer_id = f"TR-{uuid4().hex[:12].upper()}"
    if payload.optimizer_run_id:
        optimizer_run = (
            db.query(models.OptimizerRun).filter_by(run_id=payload.optimizer_run_id).first()
        )
        if optimizer_run is None:
            raise HTTPException(status_code=404, detail="Optimizer run not found")
        plan = json.loads(optimizer_run.plan_json)
        proposal = next(
            (row for row in plan["transfers"] if row["transfer_id"] == payload.proposal_id),
            None,
        )
        if proposal is None or (
            proposal["from_id"] != payload.from_facility_id
            or proposal["to_id"] != payload.to_facility_id
            or proposal["medicine_id"] != payload.medicine_id
            or proposal["qty_units"] != payload.quantity
            or proposal["packs"] != payload.packs
            or proposal["batch_id"] != payload.batch_id
        ):
            raise HTTPException(
                status_code=409,
                detail="Transfer fields do not match the recorded optimizer proposal",
            )
        if db.query(models.Transfer.id).filter_by(transfer_id=payload.proposal_id).first():
            raise HTTPException(
                status_code=409,
                detail="Optimizer proposal has already been converted to a transfer",
            )
        transfer_id = payload.proposal_id
        snapshot_id = optimizer_run.snapshot_id
        milp_run_id = optimizer_run.run_id

    obj = models.Transfer(
        transfer_id=transfer_id,
        from_facility_id=payload.from_facility_id,
        to_facility_id=payload.to_facility_id,
        medicine_id=payload.medicine_id,
        quantity=payload.quantity,
        packs=payload.packs,
        batch_id=payload.batch_id,
        objective_score=payload.objective_score,
        reason=payload.reason,
        state=models.TransferState.pending,
        created_by=current_user["id"],
        snapshot_id=snapshot_id,
        milp_run_id=milp_run_id,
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
            snapshot_id=snapshot_id,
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
    """Return one transfer by its public transfer identifier."""
    obj = db.query(models.Transfer).filter(models.Transfer.transfer_id == transfer_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Transfer not found")
    return obj
