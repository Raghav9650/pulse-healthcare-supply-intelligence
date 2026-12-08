"""Canonical network seeding for the three-facility reference scenario.

Populates Facilities A, B, and C across Medicines X, Y, and Z plus
historical consumption, batch expiries, surveillance spikes, and offline
sync test events.

Canonical scenario:
  Medicine X:  A=5 (4-day stockout), B=100 (surplus, near-expiry), C=20 (normal)
               -> recommend FEFO whole-pack transfer B -> A
  Medicine Y:  A=80 (surplus), B=10 (low), C=15 (low)
               -> evaluate A surplus after retaining 1.25x safety buffer
  Medicine Z:  C=120 (surplus), B=15 (low), A=20 (normal)
               -> bundle C surplus onto multi-drug transport routes within caps
"""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from . import models
from .database import SessionLocal


def seed_canonical_network(db: Session | None = None) -> None:
    """Seed the canonical three-facility network if tables are empty."""
    own_session = False
    if db is None:
        db = SessionLocal()
        own_session = True

    try:
        # Guard: only seed if facilities table is empty
        if db.query(models.Facility).count() > 0:
            seed_failure_injections(db)
            return

        # ---- Facilities ----
        facilities = [
            models.Facility(
                facility_code="A",
                name="Central Depot",
                tier="Central Depot",
                area="Region HQ",
                district_id="DIST-001",
                cold_chain_capable=True,
                controlled_license=True,
            ),
            models.Facility(
                facility_code="B",
                name="District Hospital",
                tier="District Hospital",
                area="District Capital",
                district_id="DIST-001",
                cold_chain_capable=True,
                controlled_license=True,
            ),
            models.Facility(
                facility_code="C",
                name="Community Health Centre",
                tier="CHC",
                area="Rural Subdistrict",
                district_id="DIST-001",
                cold_chain_capable=True,
                controlled_license=False,
            ),
        ]
        db.add_all(facilities)
        db.flush()

        # ---- Medicines ----
        medicines = [
            models.Medicine(
                code="X",
                name="Medicine X",
                description="Essential antibiotic",
                ven_tier="V",
                pack_size=12,
                atc_code="J01CA04",
            ),
            models.Medicine(
                code="Y",
                name="Medicine Y",
                description="Cold-chain hypertension biologic",
                ven_tier="E",
                pack_size=12,
                cold_chain_required=True,
                atc_code="C09AA05",
            ),
            models.Medicine(
                code="Z",
                name="Medicine Z",
                description="Controlled intermittent-demand medicine",
                ven_tier="N",
                pack_size=12,
                is_controlled=True,
                atc_code="A10BA02",
            ),
        ]
        db.add_all(medicines)
        db.flush()

        # Lookup maps
        fac_by_code = {f.facility_code: f for f in facilities}
        med_by_code = {m.code: m for m in medicines}

        # ---- Stock (canonical scenario) ----
        # Medicine X: A=5 (stockout), B=100 (surplus near-expiry), C=20 (normal)
        # Medicine Y: A=80 (surplus), B=10 (low), C=15 (low)
        # Medicine Z: C=120 (surplus), B=15 (low), A=20 (normal)
        stock_rows = [
            # (facility, medicine, on_hand, daily_use, cover_days, status)
            ("A", "X", 5, 1.25, 4.0, "Critical"),
            ("B", "X", 100, 1.0, 100.0, "Healthy"),  # surplus donor for the 14-day plan
            ("C", "X", 20, 2.5, 8.0, "Healthy"),
            ("A", "Y", 80, 2.0, 40.0, "Healthy"),  # donor surplus supports B and C
            ("B", "Y", 10, 5.0, 2.0, "Critical"),
            ("C", "Y", 15, 5.0, 3.0, "Critical"),
            ("A", "Z", 20, 2.0, 10.0, "Healthy"),
            ("B", "Z", 15, 3.0, 5.0, "Watch"),
            ("C", "Z", 120, 3.0, 40.0, "Healthy"),  # surplus donor for B
        ]
        for f_code, m_code, on_hand, daily_use, cover, status in stock_rows:
            db.add(
                models.Stock(
                    facility_id=fac_by_code[f_code].id,
                    medicine_id=med_by_code[m_code].id,
                    on_hand=on_hand,
                    daily_use=daily_use,
                    cover_days=cover,
                    status=status,
                )
            )

        # ---- Batches (with near-expiry / surveillance spikes) ----
        base = models.utcnow()
        batch_rows = [
            # Medicine X near-expiry at B (surplus but expiring soon)
            ("B", "X", "BN-X-B-001", 60, base + timedelta(days=14)),
            ("B", "X", "BN-X-B-002", 40, base + timedelta(days=21)),
            # Medicine X healthy at C
            ("C", "X", "BN-X-C-001", 20, base + timedelta(days=180)),
            # Medicine Y surplus at A
            ("A", "Y", "BN-Y-A-001", 80, base + timedelta(days=90)),
            # Medicine Y low at B / C
            ("B", "Y", "BN-Y-B-001", 10, base + timedelta(days=60)),
            ("C", "Y", "BN-Y-C-001", 15, base + timedelta(days=45)),
            # Medicine Z surplus at C
            ("C", "Z", "BN-Z-C-001", 120, base + timedelta(days=120)),
            # Medicine Z at A / B
            ("A", "Z", "BN-Z-A-001", 20, base + timedelta(days=200)),
            ("B", "Z", "BN-Z-B-001", 15, base + timedelta(days=30)),
        ]
        for f_code, m_code, bn, qty, expiry in batch_rows:
            db.add(
                models.Batch(
                    facility_id=fac_by_code[f_code].id,
                    medicine_id=med_by_code[m_code].id,
                    batch_number=bn,
                    batch_id=bn,
                    receipt_date=(base - timedelta(days=60)).date(),
                    qty_units=qty,
                    quantity=qty,
                    expiry_date=expiry,
                    is_expired=False,
                )
            )

        # ---- Offline sync test events ----
        offline_events = [
            models.OfflineEvent(
                event_type="stock_adjustment",
                payload='{"facility":"A","medicine":"X","delta":-2}',
                user_id="user_pharma_1",
                synced=False,
            ),
            models.OfflineEvent(
                event_type="transfer_proposal",
                payload='{"from":"B","to":"A","medicine":"X","quantity":48}',
                user_id="user_dist_1",
                synced=False,
            ),
            models.OfflineEvent(
                event_type="cycle_count",
                payload='{"facility":"C","medicine":"Y","count":14}',
                user_id="user_pharma_1",
                synced=True,
            ),
        ]
        db.add_all(offline_events)

        # ---- Audit seed events ----
        audit_events = [
            models.AuditLog(
                event_type="seed_network",
                user_id="system",
                user_role="admin",
                detail="Canonical network seeded: Facilities A/B/C, Medicines X/Y/Z",
                snapshot_id="SNAP-SEED-001",
            ),
            models.AuditLog(
                event_type="surveillance_spike",
                user_id="system",
                user_role="admin",
                facility_id=fac_by_code["B"].id,
                detail="Medicine X near-expiry surveillance spike at Facility B",
                snapshot_id="SNAP-SEED-001",
            ),
        ]
        db.add_all(audit_events)

        db.flush()
        seed_failure_injections(db, fac_by_code=fac_by_code, med_by_code=med_by_code, now=base)

        db.commit()
    finally:
        if own_session:
            db.close()


def seed_failure_injections(
    db: Session,
    fac_by_code: dict | None = None,
    med_by_code: dict | None = None,
    now: datetime | None = None,
) -> None:
    """Idempotently add ledger edge cases used by integration and failure tests."""
    facilities = fac_by_code or {f.facility_code: f for f in db.query(models.Facility).all()}
    medicines = med_by_code or {m.code: m for m in db.query(models.Medicine).all()}
    if not facilities or not medicines:
        return
    facilities_by_id = {f.id: f for f in facilities.values()}
    medicines_by_id = {m.id: m for m in medicines.values()}
    now = now or models.utcnow()
    today = now.date()

    # Canonical secondary scenarios, applied idempotently to fresh and existing DBs.
    facility_c = facilities.get("C")
    medicine_y, medicine_z = medicines.get("Y"), medicines.get("Z")
    facility_b = facilities.get("B")
    if facility_c:
        facility_c.cold_chain_capable = True
    if facility_b:
        facility_b.controlled_license = True
    if medicine_y:
        medicine_y.cold_chain_required = True
    if medicine_z:
        medicine_z.is_controlled = True

    # Opening balances make replay from the event ledger deterministic.
    stock_rows = db.query(models.Stock).all()
    known = {key for (key,) in db.query(models.StockEvent.event_key).all()}
    for stock in stock_rows:
        fac_code = facilities_by_id.get(stock.facility_id)
        med_code = medicines_by_id.get(stock.medicine_id)
        if not fac_code or not med_code:
            continue
        key = f"seed-opening-{fac_code.facility_code}-{med_code.code}"
        if key not in known:
            db.add(
                models.StockEvent(
                    event_key=key,
                    stockcard_id=f"{fac_code.facility_code}-{med_code.code}",
                    facility_id=stock.facility_id,
                    medicine_id=stock.medicine_id,
                    event_timestamp=now,
                    effective_date=today - timedelta(days=89),
                    event_type="opening_balance",
                    qty_units=stock.on_hand,
                )
            )

    fac_a, fac_b, fac_c = (facilities.get(code) for code in ("A", "B", "C"))
    med_x = medicines.get("X")
    if not all((fac_a, fac_b, fac_c, med_x)):
        return
    # Backdated offline adjustment arrives after a newer event; effective-date replay must reorder it.
    fixtures = [
        dict(
            event_key="seed-backdated-a-x",
            stockcard_id="A-X",
            facility_id=fac_a.id,
            medicine_id=med_x.id,
            event_timestamp=now,
            effective_date=today - timedelta(days=20),
            event_type="offline_adjustment",
            qty_units=3,
        ),
        dict(
            event_key="seed-newer-a-x",
            stockcard_id="A-X",
            facility_id=fac_a.id,
            medicine_id=med_x.id,
            event_timestamp=now - timedelta(days=3),
            effective_date=today - timedelta(days=3),
            event_type="offline_adjustment",
            qty_units=-1,
        ),
        dict(
            event_key="seed-zero-day-a-x",
            stockcard_id="A-X",
            facility_id=fac_a.id,
            medicine_id=med_x.id,
            event_timestamp=now,
            effective_date=today - timedelta(days=10),
            event_type="dispense",
            qty_units=-8,
            is_zero_stock=True,
        ),
        dict(
            event_key="seed-rationed-b-x",
            stockcard_id="B-X",
            facility_id=fac_b.id,
            medicine_id=med_x.id,
            event_timestamp=now,
            effective_date=today - timedelta(days=1),
            event_type="dispense",
            qty_units=-4,
            is_rationed=True,
        ),
    ]
    for values in fixtures:
        if values["event_key"] not in known:
            db.add(models.StockEvent(**values))

    # Sparse sporadic consumption creates an explicit intermittent series for forecasting.
    med_z, facility_c = medicines.get("Z"), facilities.get("C")
    if med_z and facility_c:
        for offset, quantity in ((72, 2), (55, 1), (29, 4), (8, 1)):
            event_key = f"seed-intermittent-c-z-{offset}"
            if event_key not in known:
                db.add(
                    models.StockEvent(
                        event_key=event_key,
                        stockcard_id="C-Z",
                        facility_id=facility_c.id,
                        medicine_id=med_z.id,
                        event_timestamp=now - timedelta(days=offset),
                        effective_date=today - timedelta(days=offset),
                        event_type="dispense",
                        qty_units=-quantity,
                    )
                )

    if (
        not db.query(models.PhysicalCount)
        .filter_by(facility_id=fac_a.id, medicine_id=med_x.id)
        .first()
    ):
        db.add(
            models.PhysicalCount(
                facility_id=fac_a.id,
                medicine_id=med_x.id,
                count_date=today,
                physical_qty=0,
                system_qty=5,
            )
        )  # ghost stock discrepancy
    if (
        not db.query(models.Surveillance)
        .filter_by(district_id="DIST-001", disease_code="ILI", date=today)
        .first()
    ):
        db.add(
            models.Surveillance(
                district_id="DIST-001", date=today, disease_code="ILI", case_count=240
            )
        )
    route_fixtures = (
        (fac_a, fac_b, 1.0, True),
        (fac_a, fac_c, 1.5, True),
        (fac_b, fac_a, 1.0, True),
        (fac_b, fac_c, 1.5, False),
        (fac_c, fac_a, 2.0, False),
        (fac_c, fac_b, 1.5, False),
    )
    existing_routes = {(row.from_id, row.to_id): row for row in db.query(models.Route).all()}
    for source, destination, transit, cold in route_fixtures:
        if source.facility_code == "A" and destination.facility_code == "C":
            cold = True
        existing_route = existing_routes.get((source.id, destination.id))
        if existing_route is None:
            db.add(
                models.Route(
                    from_id=source.id,
                    to_id=destination.id,
                    transit_days=transit,
                    fixed_cost=350,
                    var_cost=4.5,
                    max_units=36
                    if (source.facility_code, destination.facility_code) in {("A", "B"), ("A", "C")}
                    else 1200,
                    max_volume=2.5,
                    cold_chain_ok=cold,
                )
            )
        elif source.facility_code == "A" and destination.facility_code == "C":
            existing_route.cold_chain_ok = True
    meds = list(medicines.values())
    if (
        len(meds) > 1
        and not db.query(models.ATCSubstitute)
        .filter_by(medicine_id=meds[0].id, substitute_medicine_id=meds[1].id)
        .first()
    ):
        db.add(models.ATCSubstitute(medicine_id=meds[0].id, substitute_medicine_id=meds[1].id))
    db.commit()
