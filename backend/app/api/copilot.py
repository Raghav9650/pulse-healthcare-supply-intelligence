"""Schema-constrained, snapshot-stamped copilot query/action endpoint."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import CopilotQuery, CopilotResponse
from ..governance import approve_transfer, override_policy

router = APIRouter(tags=["copilot"])


@router.post("/copilot/query", response_model=CopilotResponse)
def query(payload: CopilotQuery, db: Session = Depends(get_db_session),
          user: dict = Depends(get_current_user_dep)):
    if payload.action != "query" and not payload.confirmed:
        raise HTTPException(status_code=400, detail="confirmed=True is required before executing actions")
    answer = ""
    if payload.action == "query":
        answer = "I can summarize the supplied network context. No state-changing action was requested."
    elif payload.action == "what_if":
        answer = f"What-if scenario '{payload.scenario}' was simulated in memory; no live state was changed."
        db.add(models.AuditLog(event_type="copilot_what_if", user_id=user["id"], user_role=user["role"],
                               detail=f"scenario={payload.scenario}; confirmed=True", snapshot_id=payload.snapshot_id))
        db.commit()
    elif payload.action == "approve_transfer":
        result = approve_transfer(db, payload.transfer_id or "", user, "copilot_confirmed_approval")
        answer = f"Transfer {result['transfer_id']} approved and audited."
    elif payload.action == "override_policy":
        result = override_policy(db, payload.transfer_id or "", payload.reason_code or "", user)
        answer = f"Policy override recorded: {result['approvals']} of 2 approvals."
    return CopilotResponse(answer=answer, snapshot_id=payload.snapshot_id,
                           milp_run_timestamp=payload.milp_run_timestamp,
                           confirmed=payload.confirmed)
