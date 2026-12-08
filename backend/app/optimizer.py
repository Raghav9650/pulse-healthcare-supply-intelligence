"""Fourteen-day, batch-aware whole-pack redistribution/procurement MILP.

Hard eligibility gates are evaluated before optimization and every excluded
route/batch/SKU gets one stable WhyNotLog reason. PuLP/CBC chooses the global
bundle subject to donor, demand, vehicle-unit and vehicle-volume constraints.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

import pulp
from sqlalchemy.orm import Session

from . import models
from .contracts import WhyNotLog

HORIZON_DAYS = 14
SAFETY_STOCK_DAYS = 7
DONOR_BUFFER = 1.25
VEN_SHORTAGE_PENALTY = {"V": 10_000.0, "E": 7_000.0, "N": 4_000.0}
PROCUREMENT_COST_PER_UNIT = 500.0
SOLVER_TIME_LIMIT_SECONDS = 5


@dataclass(frozen=True)
class Candidate:
    route: models.Route
    batch: models.Batch
    medicine: models.Medicine
    source: models.Facility
    destination: models.Facility
    pack_size: int
    max_packs: int


def _why(
    candidate_id: str,
    route: models.Route,
    batch: models.Batch,
    medicine: models.Medicine,
    code: str,
    explanation: str,
    snapshot_id: str,
) -> dict[str, Any]:
    return WhyNotLog(
        candidate_id=candidate_id,
        from_id=route.from_id,
        to_id=route.to_id,
        medicine_id=medicine.id,
        reason_code=code,
        constraint=code,
        explanation=explanation,
        snapshot_id=snapshot_id,
    ).model_dump()


def _stock_map(db: Session) -> dict[tuple[int, int], models.Stock]:
    return {(row.facility_id, row.medicine_id): row for row in db.query(models.Stock).all()}


def _validate_network(
    medicines: list[models.Medicine],
    routes: list[models.Route],
    batches: list[models.Batch],
    stocks: dict[tuple[int, int], models.Stock],
) -> None:
    for medicine in medicines:
        if medicine.pack_size <= 0 or medicine.unit_volume < 0:
            raise ValueError(
                f"Medicine {medicine.code} must have positive pack_size and non-negative unit_volume"
            )
        if (medicine.ven_tier or "N").strip().lower() not in {
            "v",
            "vital",
            "e",
            "essential",
            "n",
            "non-essential",
            "nonessential",
        }:
            raise ValueError(
                f"Medicine {medicine.code} has unsupported VEN tier {medicine.ven_tier!r}"
            )
    for route in routes:
        if (
            min(
                route.transit_days,
                route.fixed_cost,
                route.var_cost,
                route.max_units,
                route.max_volume,
            )
            < 0
        ):
            raise ValueError(
                f"Route {route.from_id}->{route.to_id} has a negative cost, duration, or capacity"
            )
    for stock in stocks.values():
        if stock.on_hand < 0 or stock.daily_use < 0:
            raise ValueError(
                f"Stockcard {stock.facility_id}/{stock.medicine_id} has negative inventory or demand"
            )
    for batch in batches:
        if (batch.qty_units if batch.qty_units is not None else batch.quantity) < 0:
            raise ValueError(f"Batch {batch.batch_id or batch.batch_number} has negative quantity")


def _candidate_rejection(
    route: models.Route,
    batch: models.Batch,
    medicine: models.Medicine,
    destination: models.Facility,
    donor_stock: models.Stock | None,
    recipient_stock: models.Stock | None,
    recipient_batches: list[models.Batch],
    today: date,
) -> tuple[str, str] | None:
    pack = medicine.pack_size
    if not donor_stock or not recipient_stock:
        return "missing_stockcard", "Source and recipient must both have stockcards."
    if batch.is_expired or batch.expiry_date.date() <= today:
        return "expired_batch", "Expired inventory cannot be proposed for transfer."
    if batch.receipt_date and (today - batch.receipt_date).days < 5:
        return (
            "post_receipt_cooldown",
            "Batch has been at the source for fewer than five full days.",
        )
    remaining_after_transit = (batch.expiry_date.date() - today).days - route.transit_days
    if remaining_after_transit < 5:
        return (
            "fefo_shelf_life",
            "Batch would have fewer than five shelf-life days after route transit.",
        )
    if medicine.cold_chain_required and not route.cold_chain_ok:
        return "cold_chain_route", "Route is not certified for the medicine cold-chain requirement."
    if medicine.cold_chain_required and not destination.cold_chain_capable:
        return "recipient_cold_chain", "Recipient facility lacks cold-chain capability."
    if medicine.is_controlled and not destination.controlled_license:
        return (
            "controlled_license",
            "Recipient facility lacks the required controlled-medicine license.",
        )
    # Near-expiry means no more than the planning horizon remains after transit.
    if remaining_after_transit <= HORIZON_DAYS:
        existing_unconsumable = any(
            max(0, existing.qty_units if existing.qty_units is not None else existing.quantity)
            > recipient_stock.daily_use * max(0, (existing.expiry_date.date() - today).days)
            for existing in recipient_batches
            if not existing.is_expired and existing.expiry_date.date() > today
        )
        if existing_unconsumable:
            return (
                "anti_cannibalization",
                "Recipient's existing stock already exceeds what it can consume before this batch expires.",
            )
    donor_buffer_units = DONOR_BUFFER * SAFETY_STOCK_DAYS * donor_stock.daily_use
    transferable = min(
        batch.qty_units if batch.qty_units is not None else batch.quantity,
        donor_stock.on_hand - donor_buffer_units,
    )
    if transferable < pack:
        return (
            "donor_hysteresis",
            "Source cannot export one whole pack while retaining its 1.25× seven-day safety buffer.",
        )
    if pack <= 0:
        return "invalid_pack_size", "Medicine pack size must be positive."
    return None


def _deterministic_fallback(
    *,
    candidates: list[Candidate],
    stocks: dict[tuple[int, int], models.Stock],
    medicines: dict[int, models.Medicine],
    routes: list[models.Route],
    why_not: list[dict[str, Any]],
    snapshot: str,
    run_at: datetime,
    run_id: str,
    reason: str,
) -> dict[str, Any]:
    """Fast bounded whole-pack planner used when HiGHS fails or hits its deadline."""
    donor_used: dict[tuple[int, int], int] = {}
    recipient_incoming: dict[tuple[int, int], int] = {}
    route_units: dict[int, int] = {}
    route_volume: dict[int, float] = {}
    chosen: list[tuple[Candidate, int]] = []
    tier_priority = {
        "v": 0,
        "vital": 0,
        "e": 1,
        "essential": 1,
        "n": 2,
        "non-essential": 2,
        "nonessential": 2,
    }
    ordered = sorted(
        candidates,
        key=lambda c: (
            tier_priority.get((c.medicine.ven_tier or "n").strip().lower(), 2),
            stocks[(c.destination.id, c.medicine.id)].cover_days,
            c.batch.expiry_date,
            c.route.fixed_cost + c.route.var_cost * c.medicine.pack_size,
            c.route.from_id,
            c.route.to_id,
            c.medicine.id,
            c.batch.id,
        ),
    )
    for candidate in ordered:
        c = candidate
        donor_key = (c.source.id, c.medicine.id)
        recipient_key = (c.destination.id, c.medicine.id)
        donor = stocks[donor_key]
        recipient = stocks[recipient_key]
        reserve = DONOR_BUFFER * SAFETY_STOCK_DAYS * donor.daily_use
        donor_available = max(0, int(donor.on_hand - reserve) - donor_used.get(donor_key, 0))
        recipient_need = max(
            0,
            int(round(recipient.daily_use * HORIZON_DAYS - recipient.on_hand))
            - recipient_incoming.get(recipient_key, 0),
        )
        unit_room = c.route.max_units - route_units.get(c.route.id, 0)
        volume_room = c.route.max_volume - route_volume.get(c.route.id, 0.0)
        if c.medicine.unit_volume > 0:
            volume_units = int(max(0.0, volume_room) / c.medicine.unit_volume)
        else:
            volume_units = unit_room
        packs = min(
            c.max_packs,
            donor_available // c.pack_size,
            recipient_need // c.pack_size,
            unit_room // c.pack_size,
            volume_units // c.pack_size,
        )
        if packs < 1:
            code = "optimizer_fallback_not_selected"
            explanation = "Fallback retained donor, recipient, whole-pack and shared route limits; no complete pack fit."
            why_not.append(
                _why(
                    f"{c.route.from_id}:{c.route.to_id}:{c.medicine.id}:{c.batch.batch_id or c.batch.batch_number}",
                    c.route,
                    c.batch,
                    c.medicine,
                    code,
                    explanation,
                    snapshot,
                )
            )
            continue
        qty = packs * c.pack_size
        chosen.append((c, packs))
        donor_used[donor_key] = donor_used.get(donor_key, 0) + qty
        recipient_incoming[recipient_key] = recipient_incoming.get(recipient_key, 0) + qty
        route_units[c.route.id] = route_units.get(c.route.id, 0) + qty
        route_volume[c.route.id] = route_volume.get(c.route.id, 0.0) + qty * c.medicine.unit_volume

    transfer_rows = [
        {
            "transfer_id": f"TR-{uuid4().hex[:10].upper()}",
            "from_id": c.source.id,
            "to_id": c.destination.id,
            "from_code": c.source.facility_code,
            "to_code": c.destination.facility_code,
            "medicine_id": c.medicine.id,
            "medicine_code": c.medicine.code,
            "batch_id": c.batch.batch_id or c.batch.batch_number,
            "packs": packs,
            "qty_units": packs * c.pack_size,
            "status": "proposed",
            "transit_days": c.route.transit_days,
            "snapshot_id": snapshot,
            "milp_run_timestamp": run_at,
        }
        for c, packs in chosen
    ]
    outgoing_by_key = donor_used
    procurement_rows = []
    for (facility_id, medicine_id), row in sorted(stocks.items()):
        medicine = medicines[medicine_id]
        deficit = max(
            0,
            int(
                round(
                    row.daily_use * HORIZON_DAYS
                    - row.on_hand
                    - recipient_incoming.get((facility_id, medicine_id), 0)
                    + outgoing_by_key.get((facility_id, medicine_id), 0)
                )
            ),
        )
        packs = (deficit + medicine.pack_size - 1) // medicine.pack_size
        if packs:
            procurement_rows.append(
                {
                    "facility_id": facility_id,
                    "medicine_id": medicine_id,
                    "medicine_code": medicine.code,
                    "packs": packs,
                    "qty_units": packs * medicine.pack_size,
                }
            )
    return {
        "run_id": run_id,
        "snapshot_id": snapshot,
        "milp_run_timestamp": run_at,
        "horizon_days": HORIZON_DAYS,
        "solver": "deterministic_heuristic_fallback",
        "fallback_reason": reason,
        "objective_value": None,
        "transfers": transfer_rows,
        "procurement": procurement_rows,
        "why_not_log": why_not,
    }


def solve_optimizer(
    db: Session, *, current_date: date | None = None, snapshot_id: str | None = None
) -> dict[str, Any]:
    """Return global transfer plan, procurement quantities, and complete rejection log."""
    today = current_date or date.today()
    snapshot = snapshot_id or f"SNAP-OPT-{uuid4().hex[:10].upper()}"
    run_id = f"RUN-{uuid4().hex[:12].upper()}"
    run_at = datetime.now(timezone.utc)
    facilities = db.query(models.Facility).order_by(models.Facility.id).all()
    medicines = db.query(models.Medicine).order_by(models.Medicine.id).all()
    routes = db.query(models.Route).order_by(models.Route.from_id, models.Route.to_id).all()
    batches = db.query(models.Batch).order_by(models.Batch.expiry_date, models.Batch.id).all()
    stocks = _stock_map(db)
    batches_by_pair: dict[tuple[int, int], list[models.Batch]] = {}
    for batch in batches:
        batches_by_pair.setdefault((batch.facility_id, batch.medicine_id), []).append(batch)
    _validate_network(medicines, routes, batches, stocks)
    facility_by_id = {row.id: row for row in facilities}
    medicine_by_id = {row.id: row for row in medicines}
    eligible: list[Candidate] = []
    why_not: list[dict[str, Any]] = []
    worst_route_cost = max(
        (route.fixed_cost + route.max_units * route.var_cost for route in routes), default=0.0
    )
    penalty_scale = max(1.0, (worst_route_cost + 1.0) / VEN_SHORTAGE_PENALTY["N"])

    for route in routes:
        source, destination = facility_by_id.get(route.from_id), facility_by_id.get(route.to_id)
        if source is None or destination is None:
            continue
        seen_medicines: set[int] = set()
        for batch in batches:
            medicine = medicine_by_id.get(batch.medicine_id)
            if not medicine or batch.facility_id != route.from_id:
                continue
            seen_medicines.add(medicine.id)
            donor = stocks.get((route.from_id, medicine.id))
            recipient = stocks.get((route.to_id, medicine.id))
            recipient_batches = batches_by_pair.get((route.to_id, medicine.id), [])
            candidate_id = f"{route.from_id}:{route.to_id}:{medicine.id}:{batch.batch_id or batch.batch_number}"
            rejection = _candidate_rejection(
                route, batch, medicine, destination, donor, recipient, recipient_batches, today
            )
            if rejection:
                why_not.append(_why(candidate_id, route, batch, medicine, *rejection, snapshot))
                continue
            assert donor is not None
            buffer_units = DONOR_BUFFER * SAFETY_STOCK_DAYS * donor.daily_use
            available_units = min(
                batch.qty_units if batch.qty_units is not None else batch.quantity,
                int(donor.on_hand - buffer_units),
            )
            max_packs = min(
                available_units // medicine.pack_size,
                route.max_units // medicine.pack_size,
                int(route.max_volume // (medicine.pack_size * medicine.unit_volume))
                if medicine.unit_volume > 0
                else route.max_units // medicine.pack_size,
            )
            if max_packs < 1:
                code = (
                    "route_unit_cap" if route.max_units < medicine.pack_size else "route_volume_cap"
                )
                why_not.append(
                    _why(
                        candidate_id,
                        route,
                        batch,
                        medicine,
                        code,
                        "Route capacity cannot accommodate one whole wholesale pack.",
                        snapshot,
                    )
                )
                continue
            eligible.append(
                Candidate(
                    route, batch, medicine, source, destination, medicine.pack_size, max_packs
                )
            )
        for medicine in medicines:
            if medicine.id not in seen_medicines:
                candidate_id = f"{route.from_id}:{route.to_id}:{medicine.id}:NO-BATCH"
                why_not.append(
                    WhyNotLog(
                        candidate_id=candidate_id,
                        from_id=route.from_id,
                        to_id=route.to_id,
                        medicine_id=medicine.id,
                        reason_code="no_available_batch",
                        constraint="no_available_batch",
                        explanation="Source has no batch for this medicine.",
                        snapshot_id=snapshot,
                    ).model_dump()
                )

    problem = pulp.LpProblem("14_day_redistribution_procurement", pulp.LpMinimize)
    pack_vars = {
        c: pulp.LpVariable(f"packs_{i}", lowBound=0, upBound=c.max_packs, cat=pulp.LpInteger)
        for i, c in enumerate(eligible)
    }
    stock_keys = sorted({(c.destination.id, c.medicine.id) for c in eligible})
    # Also procure for every stockcard, including locations without an eligible route.
    stock_keys = sorted(set(stock_keys) | set(stocks))
    procurement: dict[tuple[int, int], pulp.LpVariable] = {}
    unmet: dict[tuple[int, int], pulp.LpVariable] = {}
    objective = []

    for key in stock_keys:
        row = stocks.get(key)
        if row is None:
            continue
        medicine = medicine_by_id[key[1]]
        deficit = max(0, int(round(row.daily_use * HORIZON_DAYS - row.on_hand)))
        max_procurement_packs = (deficit + medicine.pack_size - 1) // medicine.pack_size
        proc = pulp.LpVariable(
            f"procure_{key[0]}_{key[1]}",
            lowBound=0,
            upBound=max_procurement_packs,
            cat=pulp.LpInteger,
        )
        short = pulp.LpVariable(f"unmet_{key[0]}_{key[1]}", lowBound=0, cat=pulp.LpContinuous)
        procurement[key] = proc
        unmet[key] = short
        incoming = pulp.lpSum(
            pack_vars[c] * c.pack_size for c in eligible if (c.destination.id, c.medicine.id) == key
        )
        outgoing = pulp.lpSum(
            pack_vars[c] * c.pack_size for c in eligible if (c.source.id, c.medicine.id) == key
        )
        problem += (
            row.on_hand + incoming - outgoing + proc * medicine.pack_size + short
            >= row.daily_use * HORIZON_DAYS
        )
        tier = (medicine.ven_tier or "N").strip().lower()
        tier_code = {
            "v": "V",
            "vital": "V",
            "e": "E",
            "essential": "E",
            "n": "N",
            "non-essential": "N",
            "nonessential": "N",
        }.get(tier, "N")
        penalty = VEN_SHORTAGE_PENALTY[tier_code] * penalty_scale
        objective.append(proc * medicine.pack_size * PROCUREMENT_COST_PER_UNIT)
        objective.append(short * penalty)

    # Enforce source hysteresis over the entire multi-route plan.
    for key, row in stocks.items():
        outgoing = pulp.lpSum(
            pack_vars[c] * c.pack_size for c in eligible if (c.source.id, c.medicine.id) == key
        )
        reserve = DONOR_BUFFER * SAFETY_STOCK_DAYS * row.daily_use
        problem += outgoing <= max(0, row.on_hand - reserve)

    # Every vehicle's unit and volume limits apply across all medicines/batches.
    route_active_vars = {}
    for route in routes:
        route_candidates = [c for c in eligible if c.route.id == route.id]
        route_vars = [pack_vars[c] for c in route_candidates]
        if route_vars:
            problem += (
                pulp.lpSum(pack_vars[c] * c.pack_size for c in route_candidates) <= route.max_units
            )
            problem += (
                pulp.lpSum(
                    pack_vars[c] * c.pack_size * c.medicine.unit_volume for c in route_candidates
                )
                <= route.max_volume
            )
            route_active_vars[route.id] = pulp.LpVariable(
                f"route_active_{route.id}", cat=pulp.LpBinary
            )
            for c in route_candidates:
                problem += pack_vars[c] <= c.max_packs * route_active_vars[route.id]

    for route in routes:
        if route.id in route_active_vars:
            objective.append(route_active_vars[route.id] * route.fixed_cost)
    for c, var in pack_vars.items():
        objective.append(var * c.pack_size * c.route.var_cost)

    problem += pulp.lpSum(objective)
    # HiGHS is installed as a native arm64 wheel; CBC bundled by older PuLP
    # releases is x86_64 on this platform. This remains a PuLP MILP model.
    try:
        status_code = problem.solve(pulp.HiGHS(msg=False, timeLimit=SOLVER_TIME_LIMIT_SECONDS))
        solve_status = pulp.LpStatus[status_code]
    except Exception as exc:
        return _deterministic_fallback(
            candidates=eligible,
            stocks=stocks,
            medicines=medicine_by_id,
            routes=routes,
            why_not=why_not,
            snapshot=snapshot,
            run_at=run_at,
            run_id=run_id,
            reason=f"MILP solver error: {type(exc).__name__}",
        )
    if solve_status != "Optimal":
        return _deterministic_fallback(
            candidates=eligible,
            stocks=stocks,
            medicines=medicine_by_id,
            routes=routes,
            why_not=why_not,
            snapshot=snapshot,
            run_at=run_at,
            run_id=run_id,
            reason=f"MILP solver status: {solve_status}",
        )

    transfers: list[dict[str, Any]] = []
    selected_allocations = {
        candidate: int(round(variable.value() or 0)) for candidate, variable in pack_vars.items()
    }
    for c, var in pack_vars.items():
        packs = selected_allocations[c]
        candidate_id = f"{c.route.from_id}:{c.route.to_id}:{c.medicine.id}:{c.batch.batch_id or c.batch.batch_number}"
        if packs <= 0:
            donor = stocks[(c.source.id, c.medicine.id)]
            donor_limit = max(0, donor.on_hand - DONOR_BUFFER * SAFETY_STOCK_DAYS * donor.daily_use)
            donor_used = sum(
                qty * candidate.pack_size
                for candidate, qty in selected_allocations.items()
                if candidate.source.id == c.source.id and candidate.medicine.id == c.medicine.id
            )
            route_candidates = [
                candidate for candidate in eligible if candidate.route.id == c.route.id
            ]
            route_units = sum(
                selected_allocations[candidate] * candidate.pack_size
                for candidate in route_candidates
            )
            route_volume = sum(
                selected_allocations[candidate]
                * candidate.pack_size
                * candidate.medicine.unit_volume
                for candidate in route_candidates
            )
            if donor_used >= donor_limit and donor_limit > 0:
                code, explanation = (
                    "donor_hysteresis",
                    "The global plan used the donor's export allowance while preserving its safety-stock buffer.",
                )
            elif route_units >= c.route.max_units or route_volume >= c.route.max_volume:
                code, explanation = (
                    "route_bundle_capacity",
                    "Other selected medicines use the route's shared vehicle capacity.",
                )
            else:
                code, explanation = (
                    "optimizer_not_selected",
                    "Eligible candidate was not selected in the minimum-cost global plan.",
                )
            why_not.append(
                _why(candidate_id, c.route, c.batch, c.medicine, code, explanation, snapshot)
            )
            continue
        transfers.append(
            {
                "transfer_id": f"TR-{uuid4().hex[:10].upper()}",
                "from_id": c.source.id,
                "to_id": c.destination.id,
                "from_code": c.source.facility_code,
                "to_code": c.destination.facility_code,
                "medicine_id": c.medicine.id,
                "medicine_code": c.medicine.code,
                "batch_id": c.batch.batch_id or c.batch.batch_number,
                "packs": packs,
                "qty_units": packs * c.pack_size,
                "status": "proposed",
                "transit_days": c.route.transit_days,
                "snapshot_id": snapshot,
                "milp_run_timestamp": run_at,
            }
        )

    procurement_rows = []
    for (facility_id, medicine_id), variable in procurement.items():
        packs = int(round(variable.value() or 0))
        if packs:
            procurement_rows.append(
                {
                    "facility_id": facility_id,
                    "medicine_id": medicine_id,
                    "medicine_code": medicine_by_id[medicine_id].code,
                    "packs": packs,
                    "qty_units": packs * medicine_by_id[medicine_id].pack_size,
                }
            )

    return {
        "run_id": run_id,
        "snapshot_id": snapshot,
        "milp_run_timestamp": run_at,
        "horizon_days": HORIZON_DAYS,
        "solver": "PuLP/HiGHS",
        "objective_value": round(float(pulp.value(problem.objective) or 0), 2),
        "transfers": transfers,
        "procurement": procurement_rows,
        "why_not_log": why_not,
    }
