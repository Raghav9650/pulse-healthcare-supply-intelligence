"""Inventory / stock API routes."""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..api.deps import get_db_session, get_current_user_dep

router = APIRouter(tags=["inventory"])


@router.get("/medicines", response_model=List[schemas.MedicineOut])
def list_medicines(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    return db.query(models.Medicine).filter(models.Medicine.is_active.is_(True)).order_by(models.Medicine.id).all()


@router.get("/stock", response_model=List[schemas.StockOut])
def list_stock(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    return db.query(models.Stock).all()


@router.post("/stock", response_model=schemas.StockOut, status_code=status.HTTP_201_CREATED)
def create_stock(
    payload: schemas.StockCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = models.Stock(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/stock/{stock_id}", response_model=schemas.StockOut)
def get_stock(
    stock_id: int,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = db.get(models.Stock, stock_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Stock not found")
    return obj


@router.get("/batches", response_model=List[schemas.BatchOut])
def list_batches(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    return db.query(models.Batch).all()


@router.post("/batches", response_model=schemas.BatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: schemas.BatchCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = models.Batch(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj
