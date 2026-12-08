"""Canonical multi-regime forecaster API with persisted cache fallback."""

from datetime import date
from time import monotonic

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models
from ..api.deps import get_current_user_dep, get_db_session
from ..contracts import ForecasterRequest, ForecasterResponse
from ..forecaster import deterministic_fallback, generate_forecast

router = APIRouter(tags=["forecaster"], dependencies=[Depends(get_current_user_dep)])


def _key(request: ForecasterRequest) -> str:
    day = (request.current_date or date.today()).isoformat()
    return f"v1:{request.facility_id or 'all'}:{request.medicine_id or 'all'}:{request.horizon_days}:{day}"


@router.post("/forecaster/run", response_model=ForecasterResponse)
def run_forecaster(payload: ForecasterRequest, db: Session = Depends(get_db_session)):
    """Run the canonical forecast and use cache or deterministic fallback on failure."""
    cache_key = _key(payload)
    try:
        started = monotonic()
        result = generate_forecast(db, payload)
        if monotonic() - started > payload.timeout_seconds:
            raise TimeoutError("Forecast execution exceeded its configured deadline")
        db.add(models.ForecastCache(cache_key=cache_key, result_json=result.model_dump_json()))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # Concurrent successful runs can race to populate an immutable cache key.
        return result
    except Exception:
        db.rollback()
        cached = db.query(models.ForecastCache).filter_by(cache_key=cache_key).first()
        if cached:
            prior = ForecasterResponse.model_validate_json(cached.result_json)
            return prior.model_copy(update={"fallback_used": True, "fallback_source": "cache"})
        return deterministic_fallback(db, payload)
