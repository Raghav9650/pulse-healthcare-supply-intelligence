"""Inventory integrity endpoint."""
from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..api.deps import get_db_session
from ..contracts import IntegrityRunResponse
from ..integrity import run_integrity

router = APIRouter(tags=["integrity"])


@router.post("/integrity/run", response_model=IntegrityRunResponse)
def run(today: date | None = None, db: Session = Depends(get_db_session)):
    return run_integrity(db, today=today)
