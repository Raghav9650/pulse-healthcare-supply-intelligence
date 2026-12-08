"""Forecast routes (LightGBM / SciPy placeholder)."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..schemas import ForecastPoint, ForecastRequest, ForecastResponse

router = APIRouter(tags=["forecast"])


@router.post("/forecast/run", response_model=ForecastResponse)
def run_forecast(
    payload: ForecastRequest,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user_dep),
):
    """Generate demand forecast points.

    LightGBM/SciPy integration point. For Part 0 this returns a
    deterministic placeholder curve based on historical daily_use.
    """
    medicine = None
    if payload.medicine_code:
        medicine = (
            db.query(models.Medicine).filter(models.Medicine.code == payload.medicine_code).first()
        )
        if not medicine:
            raise HTTPException(status_code=404, detail="Medicine not found")

    facility = None
    if payload.facility_code:
        facility = (
            db.query(models.Facility)
            .filter(models.Facility.facility_code == payload.facility_code)
            .first()
        )
        if not facility:
            raise HTTPException(status_code=404, detail="Facility not found")

    # Determine baseline daily use
    daily_use = 10.0
    if medicine:
        stocks = db.query(models.Stock).filter(models.Stock.medicine_id == medicine.id).all()
        if facility:
            stocks = [s for s in stocks if s.facility_id == facility.id]
        if stocks:
            daily_use = sum(s.daily_use for s in stocks) / len(stocks)

    points: List[ForecastPoint] = []
    for d in range(1, payload.horizon_days + 1):
        # Simple trend: slight decay with noise-free deterministic curve
        demand = daily_use * (1.0 - 0.002 * d)
        lower = demand * 0.7
        upper = demand * 1.3
        points.append(
            ForecastPoint(
                day=f"D{d:02d}",
                demand=round(demand, 2),
                lower=round(lower, 2),
                upper=round(upper, 2),
            )
        )

    return ForecastResponse(
        medicine=payload.medicine_code or "all",
        facility=payload.facility_code,
        horizon_days=payload.horizon_days,
        points=points,
    )
