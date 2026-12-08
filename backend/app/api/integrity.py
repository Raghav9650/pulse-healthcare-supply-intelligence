"""Inventory integrity endpoint."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import IntegrityRunResponse
from ..governance import require_role
from ..integrity import run_integrity

router = APIRouter(tags=["integrity"], dependencies=[Depends(get_current_user_dep)])


@router.post("/integrity/run", response_model=IntegrityRunResponse)
def run(
    today: date | None = None,
    db: Session = Depends(get_db_session),
    user: dict = Depends(get_current_user_dep),
):
    """Run the integrity checks and return prioritized cycle-count lanes."""
    require_role(user, {"district_officer", "admin"})
    return run_integrity(db, today=today)
