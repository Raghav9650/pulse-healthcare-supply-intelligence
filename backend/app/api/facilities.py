"""Facilities API routes."""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..api.deps import get_db_session, get_current_user_dep
from ..governance import require_role

router = APIRouter(tags=["facilities"])


@router.get("/facilities", response_model=List[schemas.FacilityOut])
def list_facilities(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    return db.query(models.Facility).all()


@router.post("/facilities", response_model=schemas.FacilityOut, status_code=status.HTTP_201_CREATED)
def create_facility(
    payload: schemas.FacilityCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    require_role(current_user, {"admin"})
    existing = (
        db.query(models.Facility)
        .filter(models.Facility.facility_code == payload.facility_code)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Facility code already exists")
    obj = models.Facility(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/facilities/{facility_id}", response_model=schemas.FacilityOut)
def get_facility(
    facility_id: int,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    obj = db.get(models.Facility, facility_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Facility not found")
    return obj
