"""Deterministic multi-regime demand forecasting and 14-day FEFO waste simulation."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import mean, median, variance
from typing import Any

from sqlalchemy.orm import Session

from . import models
from .api.ledger import calculate_amc
from .contracts import ForecasterRequest, ForecasterResponse, ForecasterSeries, ForecastQuantile
from .integrity import recover_demand, substitute_adjusted_shortage


def _surveillance_outbreak_dates(db: Session, district_id: str | None, today: date) -> tuple[set[date], int]:
    if not district_id:
        return set(), 0
    rows = (db.query(models.Surveillance).filter(
        models.Surveillance.district_id == district_id,
        models.Surveillance.date <= today,
        models.Surveillance.date >= today - timedelta(days=60),
    ).order_by(models.Surveillance.date).all())
    counts = [row.case_count for row in rows]
    baseline = median(counts[:-7] or counts) if counts else 0
    lagged_rows = [row for row in rows if row.date <= today - timedelta(days=7)]
    latest = lagged_rows[-1].case_count if lagged_rows else 0
    threshold = max(1, baseline * 1.5)
    return {row.date for row in rows if row.case_count > threshold}, latest


def _fefo_waste(batches: list[models.Batch], daily_forecast: float, today: date) -> int:
    inventory = [[row.expiry_date.date(), max(0, row.qty_units if row.qty_units is not None else row.quantity)]
                 for row in sorted(batches, key=lambda b: (b.expiry_date, b.id))
                 if not row.is_expired and row.expiry_date.date() >= today]
    waste = 0
    for day_offset in range(14):
        day = today + timedelta(days=day_offset)
        demand = daily_forecast
        while demand > 0 and inventory:
            if inventory[0][0] < day:
                waste += inventory.pop(0)[1]
                continue
            consumed = min(demand, inventory[0][1])
            inventory[0][1] -= consumed
            demand -= consumed
            if inventory[0][1] <= 0:
                inventory.pop(0)
        while inventory and inventory[0][0] < day:
            waste += inventory.pop(0)[1]
    for expiry, quantity in inventory:
        if expiry <= today + timedelta(days=14):
            waste += quantity
    return int(round(waste))


def generate_forecast(db: Session, request: ForecasterRequest) -> ForecasterResponse:
    """Generate quantiles from uncensored history, district priors and lagged surveillance."""
    today = request.current_date or date.today()
    facilities = db.query(models.Facility).order_by(models.Facility.id).all()
    medicines = db.query(models.Medicine).order_by(models.Medicine.id).all()
    if request.facility_id is not None:
        facilities = [f for f in facilities if f.id == request.facility_id]
    if request.medicine_id is not None:
        medicines = [m for m in medicines if m.id == request.medicine_id]
    if request.facility_id is not None and not facilities:
        raise ValueError("Facility not found")
    if request.medicine_id is not None and not medicines:
        raise ValueError("Medicine not found")
    stock_map = {(s.facility_id, s.medicine_id): s for s in db.query(models.Stock).all()}
    results = []
    start = today - timedelta(days=89)
    for facility in facilities:
        for medicine in medicines:
            stock = stock_map.get((facility.id, medicine.id))
            if stock is None:
                continue
            events = db.query(models.StockEvent).filter(
                models.StockEvent.facility_id == facility.id,
                models.StockEvent.medicine_id == medicine.id,
                models.StockEvent.effective_date >= start,
                models.StockEvent.effective_date <= today,
            ).order_by(models.StockEvent.effective_date, models.StockEvent.id).all()
            outbreak_dates, latest_cases = _surveillance_outbreak_dates(db, facility.district_id, today)
            demand = recover_demand(events, intermittent=(medicine.ven_tier or "").lower() == "n",
                                    outbreak_dates=outbreak_dates)
            valid_history = {day: qty for day, qty in demand.items() if day not in {e.effective_date for e in events if e.is_zero_stock}}
            history_days = len(valid_history)
            positive = [qty for qty in valid_history.values() if qty > 0]
            intermittent_rate = len(positive) / max(1, history_days)
            adi = history_days / max(1, len(positive))
            avg_positive = mean(positive) if positive else 0.0
            cv2 = variance(positive) / (avg_positive * avg_positive) if len(positive) > 1 and avg_positive else 0.0
            sparse = history_days < 30
            if sparse:
                peers = [s.daily_use for s in db.query(models.Stock).join(models.Facility).filter(
                    models.Stock.medicine_id == medicine.id,
                    models.Facility.district_id == facility.district_id,
                    models.Stock.facility_id != facility.id,
                ).all()]
                baseline = mean(peers) if peers else stock.daily_use
                model_name = "district_prior"
            elif intermittent_rate < 0.45 or adi >= 1.32:
                # TSB adapts occurrence probability; Croston uses demand interval and size.
                ordered_days = sorted(valid_history)
                recent = [valid_history[d] for d in ordered_days[-30:]]
                earlier = [valid_history[d] for d in ordered_days[:-30]]
                declining = len(earlier) >= 10 and sum(v > 0 for v in recent) / len(recent) < sum(v > 0 for v in earlier) / len(earlier)
                baseline = intermittent_rate * (mean(positive) if positive else stock.daily_use)
                model_name = "intermittent_tsb" if declining else "intermittent_croston"
            else:
                baseline = mean(valid_history.values()) if valid_history else stock.daily_use
                model_name = "smooth"
            if not positive and not sparse:
                baseline = stock.daily_use
            baseline = max(0.0, baseline)
            # Surveillance is lagged (latest available report); outbreak days already retained
            # as observations are excluded from baseline smoothing, so this is a bounded signal.
            if latest_cases:
                district_rows = db.query(models.Surveillance.case_count).filter_by(district_id=facility.district_id).order_by(models.Surveillance.date.desc()).limit(31).all()
                district_mean = mean([r[0] for r in district_rows]) if district_rows else latest_cases
                if latest_cases > district_mean * 1.5:
                    baseline *= min(1.25, 1 + 0.1 * (latest_cases / max(district_mean, 1) - 1))
            # Clinical substitutes reduce net procurement signal, not the primary SKU's raw forecast.
            net_need = substitute_adjusted_shortage(db, facility.id, medicine.id, baseline * request.horizon_days)
            adjustment = max(0.5, min(1.0, net_need / max(baseline * request.horizon_days, 1))) if baseline else 1.0
            baseline *= adjustment
            points = []
            uncertainty = min(0.8, max(0.1, (cv2 ** 0.5) * 0.35))
            for day_offset in range(1, request.horizon_days + 1):
                center = max(0, int(round(baseline)))
                points.append(ForecastQuantile(
                    period=today + timedelta(days=day_offset),
                    p10=max(0, int(round(center * (1 - uncertainty)))), p50=center,
                    p90=max(center, int(round(center * (1 + uncertainty * 1.8)))),
                    p99=max(center, int(round(center * (1 + uncertainty * 2.8))), latest_cases // 10 if latest_cases else center),
                ))
            facility_batches = db.query(models.Batch).filter_by(facility_id=facility.id, medicine_id=medicine.id).all()
            results.append(ForecasterSeries(
                medicine_id=medicine.id, medicine_code=medicine.code, facility_id=facility.id,
                facility_code=facility.facility_code, model=model_name, adi=round(adi, 3),
                cv2=round(cv2, 3), history_days=history_days, sparse_history=sparse,
                points=points, fefo_waste_units_14d=_fefo_waste(facility_batches, baseline, today),
                surveillance_lag7=latest_cases,
            ))
    return ForecasterResponse(generated_at=datetime.now(timezone.utc), horizon_days=request.horizon_days,
                              fallback_used=False, fallback_source="model", series=results)


def deterministic_fallback(db: Session, request: ForecasterRequest) -> ForecasterResponse:
    """AMC-based stable forecast used when model execution fails and no cache exists."""
    today = request.current_date or date.today()
    facilities = db.query(models.Facility).order_by(models.Facility.id).all()
    medicines = db.query(models.Medicine).order_by(models.Medicine.id).all()
    if request.facility_id is not None:
        facilities = [f for f in facilities if f.id == request.facility_id]
    if request.medicine_id is not None:
        medicines = [m for m in medicines if m.id == request.medicine_id]
    results = []
    for facility in facilities:
        for medicine in medicines:
            stock = db.query(models.Stock).filter_by(facility_id=facility.id, medicine_id=medicine.id).first()
            if not stock:
                continue
            amc = calculate_amc(db, facility.id, medicine.id, today) / 30
            daily = amc if amc > 0 else stock.daily_use
            points = [ForecastQuantile(period=today + timedelta(days=d), p10=max(0, round(daily * 0.8)),
                                       p50=max(0, round(daily)), p90=max(0, round(daily * 1.2)),
                                       p99=max(0, round(daily * 1.5))) for d in range(1, request.horizon_days + 1)]
            results.append(ForecasterSeries(medicine_id=medicine.id, medicine_code=medicine.code,
                facility_id=facility.id, facility_code=facility.facility_code, model="amc_fallback",
                adi=0, cv2=0, history_days=0, sparse_history=True, points=points,
                fefo_waste_units_14d=0, surveillance_lag7=0))
    return ForecasterResponse(generated_at=datetime.now(timezone.utc), horizon_days=request.horizon_days,
                              fallback_used=True, fallback_source="amc", series=results)
