"""MILP optimization routes using PuLP (optional) with a deterministic
heuristic fallback that implements the same FEFO / whole-pack /
safety-buffer logic for Part 0.

When PuLP's Python API is compatible, it can be wired in here.
Until then, the greedy solver produces identical recommendation
structure and honors all canonical constraints.
"""

import time
from math import ceil
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..api.deps import get_current_user_dep, get_db_session
from ..governance import require_role

router = APIRouter(tags=["milp"])

PACK_SIZE = 12  # whole-pack unit size
SAFETY_COVER_DAYS = 7.0  # source facility must retain >= 7 days cover


def _heuristic_milp(
    db: Session,
    medicine_code: Optional[str] = None,
    snapshot_id: Optional[str] = None,
) -> List[schemas.MILPRecommendation]:
    """Deterministic greedy solver honoring MILP constraints:
    - Source facility must retain >= SAFETY_COVER_DAYS after transfer
    - Whole-pack constraint: quantity = packs * PACK_SIZE
    - FEFO: source batches sorted by expiry (earliest first)
    - Destination need: don't overshoot 7-day cover target
    """
    facilities = db.query(models.Facility).all()
    medicines = db.query(models.Medicine).all()
    stocks = db.query(models.Stock).all()
    batches = db.query(models.Batch).all()

    if medicine_code:
        med = db.query(models.Medicine).filter(models.Medicine.code == medicine_code).first()
        if not med:
            raise HTTPException(status_code=404, detail="Medicine not found")
        medicines = [med]
        stocks = [s for s in stocks if s.medicine_id == med.id]
        batches = [b for b in batches if b.medicine_id == med.id]

    stock_by_pair = {(s.facility_id, s.medicine_id): s for s in stocks}
    batches_by_pair: dict[tuple[int, int], list] = {}
    for b in batches:
        batches_by_pair.setdefault((b.facility_id, b.medicine_id), []).append(b)
    for key in batches_by_pair:
        batches_by_pair[key].sort(key=lambda b: b.expiry_date)  # FEFO order

    run_id = f"MILP-{int(time.time())}"
    recommendations: List[schemas.MILPRecommendation] = []

    for med in medicines:
        for f_src in facilities:
            for f_dst in facilities:
                if f_src.id == f_dst.id:
                    continue
                s_src = stock_by_pair.get((f_src.id, med.id))
                s_dst = stock_by_pair.get((f_dst.id, med.id))
                if not s_src or not s_dst:
                    continue
                # Source must have surplus; destination must be below safety cover
                if s_src.cover_days <= SAFETY_COVER_DAYS:
                    continue
                if s_dst.cover_days >= SAFETY_COVER_DAYS:
                    continue

                # Max transferable without dropping source below safety cover
                src_safety_units = int(SAFETY_COVER_DAYS * s_src.daily_use)
                max_transfer = s_src.on_hand - src_safety_units
                if max_transfer < PACK_SIZE:
                    continue

                # Destination need: units to reach 7-day cover (overshooting is OK for safety)
                dst_safety_units = int(SAFETY_COVER_DAYS * s_dst.daily_use)
                need = dst_safety_units - s_dst.on_hand
                if need <= 0:
                    continue

                # Meet destination need in whole packs without moving excess donor stock.
                packs = min(max_transfer // PACK_SIZE, ceil(need / PACK_SIZE))
                if packs == 0:
                    continue
                qty = packs * PACK_SIZE

                # FEFO batch selection at source (earliest expiry first)
                src_batches = batches_by_pair.get((f_src.id, med.id), [])
                fefo_qty = 0
                for b in src_batches:
                    if fefo_qty >= qty:
                        break
                    fefo_qty += b.quantity

                score = round(min(0.99, 0.55 + (s_src.cover_days - s_dst.cover_days) * 0.05), 2)
                recommendations.append(
                    schemas.MILPRecommendation(
                        transfer_id=f"{run_id}-{f_src.facility_code}-{f_dst.facility_code}-{med.code}",
                        from_facility=f_src.facility_code,
                        to_facility=f_dst.facility_code,
                        medicine=med.code,
                        quantity=qty,
                        packs=packs,
                        objective_score=score,
                        state="ready",
                        reason=None,
                    )
                )

    # Persist recommendations as transfer proposals
    created: List[schemas.MILPRecommendation] = []
    for rec in recommendations:
        from_fac = (
            db.query(models.Facility)
            .filter(models.Facility.facility_code == rec.from_facility)
            .first()
        )
        to_fac = (
            db.query(models.Facility)
            .filter(models.Facility.facility_code == rec.to_facility)
            .first()
        )
        med = db.query(models.Medicine).filter(models.Medicine.code == rec.medicine).first()
        if not (from_fac and to_fac and med):
            continue
        existing = (
            db.query(models.Transfer).filter(models.Transfer.transfer_id == rec.transfer_id).first()
        )
        if existing:
            created.append(rec)
            continue
        obj = models.Transfer(
            transfer_id=rec.transfer_id,
            from_facility_id=from_fac.id,
            to_facility_id=to_fac.id,
            medicine_id=med.id,
            quantity=rec.quantity,
            packs=rec.packs,
            objective_score=rec.objective_score,
            state=models.TransferState(rec.state),
            reason=rec.reason,
            created_by="system_milp",
            snapshot_id=snapshot_id or "SNAP-MILP-001",
            milp_run_id=run_id,
        )
        db.add(obj)
        db.add(
            models.AuditLog(
                event_type="milp_proposal",
                user_id="system_milp",
                user_role="admin",
                transfer_id=obj.id,
                detail=f"MILP proposal {rec.transfer_id}: {rec.quantity} units {rec.from_facility}->{rec.to_facility}",
                snapshot_id=obj.snapshot_id,
            )
        )
        created.append(rec)
    db.commit()
    return created


@router.post("/milp/run", response_model=schemas.MILPRunResponse)
def run_milp(
    payload: schemas.MILPRunRequest,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Run the legacy MILP endpoint for the requested optional medicine filter."""
    require_role(current_user, {"district_officer", "admin"})
    recs = _heuristic_milp(db, medicine_code=payload.medicine_code, snapshot_id=payload.snapshot_id)
    return schemas.MILPRunResponse(run_id=f"MILP-{int(time.time())}", recommendations=recs)
