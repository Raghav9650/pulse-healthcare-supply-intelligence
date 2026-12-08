"""Constrained 14-day redistribution and procurement endpoint."""
from datetime import date
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..api.deps import get_current_user_dep, get_db_session
from ..optimizer import solve_optimizer
from ..contracts import OptimizerResponse

router = APIRouter(tags=["optimizer"])


class OptimizerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_date: date | None = None
    snapshot_id: str | None = Field(default=None, min_length=1, max_length=100)


@router.post("/optimizer/solve", response_model=OptimizerResponse)
def solve(payload: OptimizerRequest, db: Session = Depends(get_db_session),
          current_user: dict = Depends(get_current_user_dep)):
    return solve_optimizer(db, current_date=payload.current_date, snapshot_id=payload.snapshot_id)
