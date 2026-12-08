"""HTTP surface for reproducible, side-effect-contained chaos replay runs."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import ChaosReplayRequest, ChaosReplayResponse
from ..governance import require_role
from ..shadow_eval import _metrics_markdown, run_chaos_replay

router = APIRouter(tags=["simulation"])


@router.post("/simulation/chaos-30d", response_model=ChaosReplayResponse)
def chaos_30d(
    payload: ChaosReplayRequest,
    db: Session = Depends(get_db_session),
    user: dict = Depends(get_current_user_dep),
) -> ChaosReplayResponse:
    """Run the seeded policy-versus-baseline replay without dispatching stock."""
    require_role(user, {"district_officer", "admin"})
    report = run_chaos_replay(
        db,
        seed=payload.seed,
        start_date=payload.start_date,
        scenario=payload.scenario,
        route_capacity_reduction=payload.route_capacity_reduction,
        demand_surge_percent=payload.demand_surge_percent,
    )
    db.add(
        models.AuditLog(
            event_type="chaos_replay_completed",
            user_id=user["id"],
            user_role=user["role"],
            detail=json.dumps(
                {
                    "run_id": report["run_id"],
                    "seed": report["seed"],
                    "policy_breaches": report["policy_breaches"],
                },
                sort_keys=True,
            ),
            snapshot_id=f"SNAP-CHAOS-{report['run_id'][:12]}",
        )
    )
    db.commit()
    report["markdown_report"] = _metrics_markdown(report)
    return ChaosReplayResponse.model_validate_json(json.dumps(report))
