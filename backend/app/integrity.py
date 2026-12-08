"""Inventory record integrity, explainable cycle-count routing and demand recovery."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from math import erfc, exp, pi, sqrt
from statistics import variance
from typing import Any

from sqlalchemy.orm import Session

from . import models


def _count_risk(
    db: Session, count: models.PhysicalCount, today: date
) -> tuple[float, dict[str, float]]:
    prior = (
        db.query(models.PhysicalCount)
        .filter(
            models.PhysicalCount.facility_id == count.facility_id,
            models.PhysicalCount.medicine_id == count.medicine_id,
            models.PhysicalCount.count_date < count.count_date,
        )
        .order_by(models.PhysicalCount.count_date.desc())
        .first()
    )
    days_since = min(365, (count.count_date - prior.count_date).days if prior else 90)
    window_start = today - timedelta(days=30)
    events = (
        db.query(models.StockEvent)
        .filter(
            models.StockEvent.facility_id == count.facility_id,
            models.StockEvent.medicine_id == count.medicine_id,
            models.StockEvent.effective_date >= window_start,
            models.StockEvent.effective_date <= today,
        )
        .all()
    )
    tx_volume = len(events)
    emergency = sum(1 for row in events if row.event_type in {"emergency_dispense", "emergency"})
    # Additive, normalized feature contributions provide a transparent SHAP-style local explanation.
    contributions = {
        "days_since_last_count": min(0.35, days_since / 180 * 0.35),
        "transaction_volume": min(0.30, tx_volume / 100 * 0.30),
        "emergency_dispensing_rate": min(0.35, (emergency / max(tx_volume, 1)) * 0.35),
    }
    return round(min(1.0, sum(contributions.values())), 4), contributions


def run_integrity(db: Session, *, today: date | None = None) -> dict[str, Any]:
    """Score physical-count discrepancies and return prioritized count lanes."""
    today = today or date.today()
    counts = (
        db.query(models.PhysicalCount)
        .order_by(models.PhysicalCount.count_date, models.PhysicalCount.id)
        .all()
    )
    issues = []
    for count in counts:
        iri = count.physical_qty - count.system_qty
        risk, explanation = _count_risk(db, count, today)
        medicine = db.get(models.Medicine, count.medicine_id)
        if (
            medicine
            and (medicine.ven_tier or "").strip().lower() in {"v", "vital"}
            or abs(iri) > 5
            or risk >= 0.7
        ):
            lane = "count_now"
        elif abs(iri) <= 1:
            lane = "auto_adjust"
        elif 1 < abs(iri) <= 5:
            lane = "quick_verify"
        else:
            lane = "count_now"

        adjustment_key = f"iri-count-{count.id}"
        adjusted = db.query(models.StockEvent).filter_by(event_key=adjustment_key).first()
        if lane == "auto_adjust" and iri and not adjusted:
            stock = (
                db.query(models.Stock)
                .filter_by(facility_id=count.facility_id, medicine_id=count.medicine_id)
                .first()
            )
            if stock:
                db.add(
                    models.StockEvent(
                        event_key=adjustment_key,
                        stockcard_id=f"{count.facility_id}-{count.medicine_id}",
                        facility_id=count.facility_id,
                        medicine_id=count.medicine_id,
                        event_timestamp=datetime.now(timezone.utc),
                        effective_date=count.count_date,
                        event_type="cycle_count_adjustment",
                        qty_units=iri,
                    )
                )
                stock.on_hand = count.physical_qty
                stock.cover_days = (
                    count.physical_qty / stock.daily_use if stock.daily_use > 0 else 0
                )
                stock.status = (
                    "Critical"
                    if stock.cover_days < 3
                    else "Watch"
                    if stock.cover_days < 14
                    else "Healthy"
                )
                adjusted = True
        issues.append(
            {
                "id": count.id,
                "facility_id": count.facility_id,
                "medicine_id": count.medicine_id,
                "iri": iri,
                "lane": lane,
                "risk_score": risk,
                "feature_explanations": explanation,
                "adjustment_written": bool(adjusted),
            }
        )
    db.commit()
    return {
        "as_of": today,
        "count_now": [i for i in issues if i["lane"] == "count_now"],
        "quick_verify": [i for i in issues if i["lane"] == "quick_verify"],
        "auto_adjust": [i for i in issues if i["lane"] == "auto_adjust"],
        "issues": issues,
    }


def _poisson_tail_mean(lam: float, lower_bound: int) -> float:
    """E[X | X >= lower_bound] with stable recurrence and finite tail."""
    if lower_bound <= 0:
        return lam
    lam = max(lam, 1e-8)
    probs = [exp(-lam)]
    upper = max(lower_bound + 30, int(lam + 12 * lam**0.5 + 20))
    for k in range(1, upper + 1):
        probs.append(probs[-1] * lam / k)
    tail = sum(probs[lower_bound:])
    if tail <= 1e-14:
        return float(lower_bound)
    return sum(k * probs[k] for k in range(lower_bound, upper + 1)) / tail


def recover_demand(
    events: list[models.StockEvent], *, intermittent: bool, outbreak_dates: set[date] | None = None
) -> dict[date, float]:
    """Recover lost demand on censored/rationed dates while preserving outbreak observations."""
    outbreak_dates = outbreak_dates or set()
    grouped: dict[date, list[models.StockEvent]] = defaultdict(list)
    for event in events:
        grouped[event.effective_date].append(event)
    observed = {
        day: sum(abs(e.qty_units) for e in rows if e.event_type in {"dispense", "consumption"})
        for day, rows in grouped.items()
    }
    censored = {
        day for day, rows in grouped.items() if any(e.is_zero_stock or e.is_rationed for e in rows)
    }
    # Outbreak values are treated as uncensored anchors, never passed through the smoother.
    anchors = [
        value for day, value in observed.items() if day not in censored or day in outbreak_dates
    ]
    baseline = sum(anchors) / len(anchors) if anchors else 0.0
    if intermittent:
        positives = [v for v in anchors if v > 0]
        lam = sum(positives) / max(1, len(anchors))
        # EM: censored observations provide a lower-bound truncation, not an extra outbreak uplift.
        for _ in range(12):
            expected = list(anchors)
            for day in censored - outbreak_dates:
                bound = max(1, observed.get(day, 0))
                expected.append(_poisson_tail_mean(lam, bound))
            updated = sum(expected) / max(1, len(expected))
            if abs(updated - lam) < 1e-5:
                break
            lam = updated
        baseline = max(baseline, lam)
    recovered = dict(observed)
    for day in censored - outbreak_dates:
        if intermittent:
            recovered[day] = max(
                observed.get(day, 0), _poisson_tail_mean(baseline, max(1, observed.get(day, 0)))
            )
        else:
            # Tobit conditional mean for a lower-truncated normal demand distribution.
            sigma = (variance(anchors) ** 0.5) if len(anchors) > 1 else 0.0
            lower = max(
                1 if any(e.is_zero_stock for e in grouped[day]) else 0, observed.get(day, 0)
            )
            if sigma <= 1e-9:
                estimate = max(float(lower), baseline)
            else:
                z = (lower - baseline) / sigma
                tail_probability = max(1e-12, 0.5 * erfc(z / sqrt(2)))
                mills_ratio = exp(-0.5 * z * z) / sqrt(2 * pi) / tail_probability
                estimate = baseline + sigma * mills_ratio
            recovered[day] = max(float(lower), estimate)
    return recovered


def substitute_adjusted_shortage(
    db: Session,
    facility_id: int,
    medicine_id: int,
    demand_units: float,
    *,
    stock_map: dict[tuple[int, int], models.Stock] | None = None,
    substitutes_by_medicine: dict[int, list[models.ATCSubstitute]] | None = None,
    medicine_by_id: dict[int, models.Medicine] | None = None,
) -> float:
    """Subtract available, clinically-equivalent substitute stock from gross shortage."""
    stock = (
        stock_map.get((facility_id, medicine_id))
        if stock_map is not None
        else db.query(models.Stock)
        .filter_by(facility_id=facility_id, medicine_id=medicine_id)
        .first()
    )
    own = stock.on_hand if stock else 0
    shortage = max(0.0, demand_units - own)
    if not shortage:
        return 0.0
    substitutes = (
        substitutes_by_medicine.get(medicine_id, [])
        if substitutes_by_medicine is not None
        else db.query(models.ATCSubstitute).filter_by(medicine_id=medicine_id).all()
    )
    for link in substitutes:
        sub_stock = (
            stock_map.get((facility_id, link.substitute_medicine_id))
            if stock_map is not None
            else db.query(models.Stock)
            .filter_by(
                facility_id=facility_id,
                medicine_id=link.substitute_medicine_id,
            )
            .first()
        )
        sub_medicine = (
            medicine_by_id.get(link.substitute_medicine_id)
            if medicine_by_id is not None
            else db.get(models.Medicine, link.substitute_medicine_id)
        )
        if not sub_stock or not sub_medicine:
            continue
        sub_demand = sub_stock.daily_use * 14
        surplus = max(0, sub_stock.on_hand - sub_demand)
        shortage = max(0.0, shortage - surplus / max(link.equivalence_ratio, 1e-9))
    return round(shortage, 2)
