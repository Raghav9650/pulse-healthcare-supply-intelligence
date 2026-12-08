"""Inventory / stock API routes."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..api.deps import get_current_user_dep, get_db_session
from ..governance import AUTHORIZED, require_role

router = APIRouter(tags=["inventory"])


def _stock_status(cover_days: float) -> str:
    return "Critical" if cover_days < 3 else "Watch" if cover_days < 14 else "Healthy"


@router.get("/medicines", response_model=List[schemas.MedicineOut])
def list_medicines(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """List medicines in the canonical network."""
    return (
        db.query(models.Medicine)
        .filter(models.Medicine.is_active.is_(True))
        .order_by(models.Medicine.id)
        .all()
    )


@router.get("/stock", response_model=List[schemas.StockOut])
def list_stock(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """List stockcards across all facilities."""
    return db.query(models.Stock).all()


@router.post("/stock", response_model=schemas.StockOut, status_code=status.HTTP_201_CREATED)
def create_stock(
    payload: schemas.StockCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Create a stockcard after validating its facility and medicine."""
    require_role(current_user, AUTHORIZED)
    if db.get(models.Facility, payload.facility_id) is None:
        raise HTTPException(status_code=404, detail="Facility not found")
    if db.get(models.Medicine, payload.medicine_id) is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    exists = (
        db.query(models.Stock.id)
        .filter_by(
            facility_id=payload.facility_id,
            medicine_id=payload.medicine_id,
        )
        .first()
    )
    if exists:
        raise HTTPException(
            status_code=409, detail="Stockcard already exists for this facility and medicine"
        )

    cover_days = payload.on_hand / payload.daily_use if payload.daily_use > 0 else 0
    obj = models.Stock(
        facility_id=payload.facility_id,
        medicine_id=payload.medicine_id,
        on_hand=payload.on_hand,
        daily_use=payload.daily_use,
        cover_days=cover_days,
        status=_stock_status(cover_days),
    )
    db.add(obj)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Stockcard conflicts with an existing record"
        ) from exc
    db.refresh(obj)
    return obj


@router.get("/stock/{stock_id}", response_model=schemas.StockOut)
def get_stock(
    stock_id: int,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Return one stockcard by its database identifier."""
    obj = db.get(models.Stock, stock_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Stock not found")
    return obj


@router.get("/batches", response_model=List[schemas.BatchOut])
def list_batches(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """List batch records across all facilities."""
    return db.query(models.Batch).all()


@router.post("/batches", response_model=schemas.BatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: schemas.BatchCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Create a batch after validating its facility and medicine."""
    require_role(current_user, AUTHORIZED)
    if db.get(models.Facility, payload.facility_id) is None:
        raise HTTPException(status_code=404, detail="Facility not found")
    if db.get(models.Medicine, payload.medicine_id) is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    if payload.batch_id and db.query(models.Batch.id).filter_by(batch_id=payload.batch_id).first():
        raise HTTPException(status_code=409, detail="Batch identifier already exists")
    batch_data = payload.model_dump()
    batch_data["qty_units"] = payload.quantity if payload.qty_units is None else payload.qty_units
    obj = models.Batch(**batch_data)
    db.add(obj)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Batch identifier conflicts with an existing record"
        ) from exc
    db.refresh(obj)
    return obj
