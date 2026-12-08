"""Deterministic multi-regime demand forecasting and 14-day FEFO waste simulation."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from math import floor
from statistics import mean, median, variance

from sqlalchemy.orm import Session

from . import models
from .api.ledger import calculate_amc
from .contracts import ForecasterRequest, ForecasterResponse, ForecasterSeries, ForecastQuantile
from .integrity import recover_demand, substitute_adjusted_shortage


def _surveillance_outbreak_dates(
    rows: list[models.Surveillance], today: date
) -> tuple[set[date], int]:
    rows = [row for row in rows if today - timedelta(days=60) <= row.date <= today]
    counts = [row.case_count for row in rows]
    baseline = median(counts[:-7] or counts) if counts else 0
    lagged_rows = [row for row in rows if row.date <= today - timedelta(days=7)]
    latest = lagged_rows[-1].case_count if lagged_rows else 0
    threshold = max(1, baseline * 1.5)
    return {row.date for row in rows if row.case_count > threshold}, latest


def _empirical_quantile(values: list[float], probability: float) -> int:
    if not values:
        return 0
    ordered = sorted(max(0.0, value) for value in values)
    position = (len(ordered) - 1) * probability
    lower = floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    estimate = ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
    return max(0, int(round(estimate)))


def _croston_rate(observations: list[tuple[date, float]]) -> float:
    positive = [(index, value) for index, (_, value) in enumerate(observations) if value > 0]
    if not positive:
        return 0.0
    intervals = [positive[0][0] + 1]
    intervals.extend(current[0] - previous[0] for previous, current in zip(positive, positive[1:]))
    return mean(value for _, value in positive) / mean(intervals)


def _tsb_rate(daily_values: list[float]) -> float:
    occurrence_probability = 0.0
    demand_size = 0.0
    for value in daily_values:
        occurrence = 1.0 if value > 0 else 0.0
        occurrence_probability = 0.1 * occurrence + 0.9 * occurrence_probability
        if occurrence:
            demand_size = 0.1 * value + 0.9 * demand_size
    return occurrence_probability * demand_size


def _fefo_waste(batches: list[models.Batch], daily_forecast: float, today: date) -> int:
    inventory = [
        [
            row.expiry_date.date(),
            max(0, row.qty_units if row.qty_units is not None else row.quantity),
        ]
        for row in sorted(batches, key=lambda b: (b.expiry_date, b.id))
        if not row.is_expired and row.expiry_date.date() >= today
    ]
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
    all_facilities = db.query(models.Facility).order_by(models.Facility.id).all()
    all_medicines = db.query(models.Medicine).order_by(models.Medicine.id).all()
    facilities = all_facilities
    medicines = all_medicines
    if request.facility_id is not None:
        facilities = [f for f in facilities if f.id == request.facility_id]
    if request.medicine_id is not None:
        medicines = [m for m in medicines if m.id == request.medicine_id]
    if request.facility_id is not None and not facilities:
        raise ValueError("Facility not found")
    if request.medicine_id is not None and not medicines:
        raise ValueError("Medicine not found")

    start = today - timedelta(days=89)
    facility_ids = [facility.id for facility in facilities]
    medicine_ids = [medicine.id for medicine in medicines]
    stock_rows = db.query(models.Stock).all()
    stock_map = {(stock.facility_id, stock.medicine_id): stock for stock in stock_rows}
    events_by_pair: dict[tuple[int, int], list[models.StockEvent]] = defaultdict(list)
    events = (
        db.query(models.StockEvent)
        .filter(
            models.StockEvent.facility_id.in_(facility_ids),
            models.StockEvent.medicine_id.in_(medicine_ids),
            models.StockEvent.effective_date >= start,
            models.StockEvent.effective_date <= today,
        )
        .order_by(models.StockEvent.effective_date, models.StockEvent.id)
        .all()
    )
    for event in events:
        events_by_pair[(event.facility_id, event.medicine_id)].append(event)

    batches_by_pair: dict[tuple[int, int], list[models.Batch]] = defaultdict(list)
    for batch in db.query(models.Batch).all():
        batches_by_pair[(batch.facility_id, batch.medicine_id)].append(batch)

    district_ids = {facility.district_id for facility in facilities if facility.district_id}
    surveillance_by_district: dict[str, list[models.Surveillance]] = defaultdict(list)
    surveillance_rows = (
        (
            db.query(models.Surveillance)
            .filter(models.Surveillance.district_id.in_(district_ids))
            .order_by(models.Surveillance.date)
            .all()
        )
        if district_ids
        else []
    )
    for row in surveillance_rows:
        surveillance_by_district[row.district_id].append(row)

    facility_district = {facility.id: facility.district_id for facility in all_facilities}
    peer_daily_use: dict[tuple[str | None, int], list[tuple[int, float]]] = defaultdict(list)
    for stock in stock_rows:
        peer_daily_use[(facility_district.get(stock.facility_id), stock.medicine_id)].append(
            (stock.facility_id, stock.daily_use)
        )

    medicine_by_id = {medicine.id: medicine for medicine in all_medicines}
    substitutes_by_medicine: dict[int, list[models.ATCSubstitute]] = defaultdict(list)
    substitutes = (
        (
            db.query(models.ATCSubstitute)
            .filter(models.ATCSubstitute.medicine_id.in_(medicine_ids))
            .all()
        )
        if medicine_ids
        else []
    )
    for link in substitutes:
        substitutes_by_medicine[link.medicine_id].append(link)

    outbreak_by_district = {
        district_id: _surveillance_outbreak_dates(rows, today)
        for district_id, rows in surveillance_by_district.items()
    }

    results = []
    for facility in facilities:
        for medicine in medicines:
            stock = stock_map.get((facility.id, medicine.id))
            if stock is None:
                continue
            pair_events = events_by_pair.get((facility.id, medicine.id), [])
            outbreak_dates, latest_cases = outbreak_by_district.get(
                facility.district_id or "", (set(), 0)
            )
            demand = recover_demand(
                pair_events,
                intermittent=(medicine.ven_tier or "").lower() == "n",
                outbreak_dates=outbreak_dates,
            )
            zero_stock_days = {event.effective_date for event in pair_events if event.is_zero_stock}
            daily_history = [
                (start + timedelta(days=offset), demand.get(start + timedelta(days=offset), 0.0))
                for offset in range(90)
                if start + timedelta(days=offset) not in zero_stock_days
            ]
            observed_days = {event.effective_date for event in pair_events} - zero_stock_days
            history_days = len(observed_days)
            positive = [qty for _, qty in daily_history if qty > 0]
            intermittent_rate = len(positive) / max(1, len(daily_history))
            adi = len(daily_history) / max(1, len(positive))
            avg_positive = mean(positive) if positive else 0.0
            cv2 = (
                variance(positive) / (avg_positive * avg_positive)
                if len(positive) > 1 and avg_positive
                else 0.0
            )
            sparse = history_days < 30
            peers = [
                daily_use
                for peer_facility_id, daily_use in peer_daily_use.get(
                    (facility.district_id, medicine.id), []
                )
                if peer_facility_id != facility.id
            ]
            if sparse:
                baseline = mean(peers) if peers else stock.daily_use
                model_name = "district_prior"
            elif intermittent_rate < 0.45 or adi >= 1.32:
                recent = [value for day, value in daily_history if day > today - timedelta(days=30)]
                earlier = [
                    value for day, value in daily_history if day <= today - timedelta(days=30)
                ]
                recent_rate = sum(value > 0 for value in recent) / max(1, len(recent))
                earlier_rate = sum(value > 0 for value in earlier) / max(1, len(earlier))
                declining = len(earlier) >= 10 and recent_rate < earlier_rate
                baseline = (
                    _tsb_rate([value for _, value in daily_history])
                    if declining
                    else _croston_rate(daily_history)
                )
                model_name = "intermittent_tsb" if declining else "intermittent_croston"
            else:
                baseline = (
                    mean(value for _, value in daily_history) if daily_history else stock.daily_use
                )
                model_name = "smooth"
            if not positive and not sparse:
                baseline = stock.daily_use
            baseline = max(0.0, baseline)
            unadjusted_baseline = baseline
            if latest_cases:
                district_rows = surveillance_by_district.get(facility.district_id or "", [])
                district_mean = (
                    mean([row.case_count for row in district_rows[-31:]])
                    if district_rows
                    else latest_cases
                )
                if latest_cases > district_mean * 1.5:
                    baseline *= min(1.25, 1 + 0.1 * (latest_cases / max(district_mean, 1) - 1))
            forecast_distribution_scale = (
                baseline / unadjusted_baseline if unadjusted_baseline else 1.0
            )
            net_need = substitute_adjusted_shortage(
                db,
                facility.id,
                medicine.id,
                baseline * request.horizon_days,
                stock_map=stock_map,
                substitutes_by_medicine=substitutes_by_medicine,
                medicine_by_id=medicine_by_id,
            )
            adjustment = (
                max(0.5, min(1.0, net_need / max(baseline * request.horizon_days, 1)))
                if baseline
                else 1.0
            )
            baseline *= adjustment
            samples = (
                [peer_use for peer_use in peers]
                if sparse and peers
                else [value * forecast_distribution_scale for _, value in daily_history]
            )
            if sparse and not peers:
                samples = [baseline]
            if not samples:
                samples = [baseline]
            points = []
            for day_offset in range(1, request.horizon_days + 1):
                points.append(
                    ForecastQuantile(
                        period=today + timedelta(days=day_offset),
                        p10=_empirical_quantile(samples, 0.10),
                        p50=_empirical_quantile(samples, 0.50),
                        p90=_empirical_quantile(samples, 0.90),
                        p99=_empirical_quantile(samples, 0.99),
                    )
                )
            facility_batches = batches_by_pair.get((facility.id, medicine.id), [])
            results.append(
                ForecasterSeries(
                    medicine_id=medicine.id,
                    medicine_code=medicine.code,
                    facility_id=facility.id,
                    facility_code=facility.facility_code,
                    model=model_name,
                    adi=round(adi, 3),
                    cv2=round(cv2, 3),
                    history_days=history_days,
                    sparse_history=sparse,
                    points=points,
                    fefo_waste_units_14d=_fefo_waste(facility_batches, baseline, today),
                    surveillance_lag7=latest_cases,
                )
            )
    return ForecasterResponse(
        generated_at=datetime.now(timezone.utc),
        horizon_days=request.horizon_days,
        fallback_used=False,
        fallback_source="model",
        series=results,
    )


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
            stock = (
                db.query(models.Stock)
                .filter_by(facility_id=facility.id, medicine_id=medicine.id)
                .first()
            )
            if not stock:
                continue
            amc = calculate_amc(db, facility.id, medicine.id, today) / 30
            daily = amc if amc > 0 else stock.daily_use
            points = [
                ForecastQuantile(
                    period=today + timedelta(days=d),
                    p10=max(0, round(daily * 0.8)),
                    p50=max(0, round(daily)),
                    p90=max(0, round(daily * 1.2)),
                    p99=max(0, round(daily * 1.5)),
                )
                for d in range(1, request.horizon_days + 1)
            ]
            results.append(
                ForecasterSeries(
                    medicine_id=medicine.id,
                    medicine_code=medicine.code,
                    facility_id=facility.id,
                    facility_code=facility.facility_code,
                    model="amc_fallback",
                    adi=0,
                    cv2=0,
                    history_days=0,
                    sparse_history=True,
                    points=points,
                    fefo_waste_units_14d=0,
                    surveillance_lag7=0,
                )
            )
    return ForecasterResponse(
        generated_at=datetime.now(timezone.utc),
        horizon_days=request.horizon_days,
        fallback_used=True,
        fallback_source="amc",
        series=results,
    )
