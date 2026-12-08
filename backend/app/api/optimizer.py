"""Constrained 14-day redistribution and procurement endpoint."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import OptimizerResponse
from ..governance import AUTHORIZED, require_role
from ..optimizer import solve_optimizer

router = APIRouter(tags=["optimizer"])


class OptimizerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_date: date | None = None


@router.post("/optimizer/solve", response_model=OptimizerResponse)
def solve(
    payload: OptimizerRequest,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Return the canonical optimizer plan for the current network snapshot."""
    require_role(current_user, AUTHORIZED)
    try:
        result = solve_optimizer(db, current_date=payload.current_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    response = OptimizerResponse.model_validate(result)
    db.add(
        models.OptimizerRun(
            run_id=response.run_id,
            snapshot_id=response.snapshot_id,
            run_timestamp=response.milp_run_timestamp.isoformat(),
            plan_json=response.model_dump_json(),
        )
    )
    db.commit()
    return response
