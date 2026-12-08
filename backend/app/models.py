"""SQLAlchemy models for the Last-Mile Healthcare Supply Intelligence network."""

import enum
import json
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import event as sqlalchemy_event
from sqlalchemy.orm import relationship, synonym

from .database import Base


def utcnow() -> datetime:
    """Naive UTC timestamp (storage stays timezone-naive for SQLite portability)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserRole(str, enum.Enum):
    pharmacist = "pharmacist"
    district_officer = "district_officer"
    admin = "admin"


class Facility(Base):
    __tablename__ = "facilities"

    id = Column(Integer, primary_key=True, index=True)
    facility_code = Column(String, unique=True, index=True, nullable=False)  # A, B, C
    name = Column(String, nullable=False)
    tier = Column(String, nullable=False)  # PHC, CHC, District Hospital, Central Depot
    area = Column(String, nullable=True)
    district_id = Column(String, nullable=True, index=True)
    cold_chain_capable = Column(Boolean, nullable=False, default=False)
    controlled_license = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

    stock_items = relationship("Stock", back_populates="facility", cascade="all, delete-orphan")
    batches = relationship("Batch", back_populates="facility", cascade="all, delete-orphan")
    transfers_from = relationship(
        "Transfer", foreign_keys="Transfer.from_facility_id", back_populates="from_facility"
    )
    transfers_to = relationship(
        "Transfer", foreign_keys="Transfer.to_facility_id", back_populates="to_facility"
    )
    audit_events = relationship("AuditLog", back_populates="facility")


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)  # X, Y, Z
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    ven_tier = Column(String, nullable=True)
    pack_size = Column(Integer, nullable=False, default=12)
    unit_volume = Column(Float, nullable=False, default=0.0)
    cold_chain_required = Column(Boolean, nullable=False, default=False)
    is_controlled = Column(Boolean, nullable=False, default=False)
    atc_code = Column(String, nullable=True, index=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

    stock_items = relationship("Stock", back_populates="medicine", cascade="all, delete-orphan")
    batches = relationship("Batch", back_populates="medicine", cascade="all, delete-orphan")


class Stock(Base):
    __tablename__ = "stock"

    id = Column(Integer, primary_key=True, index=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False)
    on_hand = Column(Integer, default=0, nullable=False)
    daily_use = Column(Float, default=0.0, nullable=False)
    cover_days = Column(Float, default=0.0, nullable=False)
    status = Column(String, default="Healthy", nullable=False)  # Healthy, Watch, Critical
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    facility = relationship("Facility", back_populates="stock_items")
    medicine = relationship("Medicine", back_populates="stock_items")


class Batch(Base):
    __tablename__ = "batches"

    id = Column(Integer, primary_key=True, index=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False)
    batch_number = Column(String, nullable=False)
    batch_id = Column(String, unique=True, nullable=True, index=True)
    receipt_date = Column(Date, nullable=True)
    qty_units = Column(Integer, nullable=True)
    quantity = Column(Integer, nullable=False)
    expiry_date = Column(DateTime, nullable=False)
    is_expired = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)

    facility = relationship("Facility", back_populates="batches")
    medicine = relationship("Medicine", back_populates="batches")


class TransferState(str, enum.Enum):
    pending = "pending"
    ready = "ready"
    needs_review = "needs_review"
    blocked = "blocked"
    approved = "approved"
    completed = "completed"


class Transfer(Base):
    __tablename__ = "transfers"

    id = Column(Integer, primary_key=True, index=True)
    transfer_id = Column(String, unique=True, index=True, nullable=False)
    from_facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    to_facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    batch_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    received_at = Column(DateTime, nullable=True)
    # Domain names used by Part 1 contracts; retain Part 0 attribute names for API compatibility.
    from_id = synonym("from_facility_id")
    to_id = synonym("to_facility_id")
    qty_units = synonym("quantity")
    status = synonym("state")
    packs = Column(Integer, default=1, nullable=False)
    objective_score = Column(Float, nullable=True)
    state = Column(Enum(TransferState), default=TransferState.pending, nullable=False)
    reason = Column(Text, nullable=True)  # WhyNotLog constraint reason
    created_by = Column(String, nullable=True)
    approved_by_1 = Column(String, nullable=True)
    approved_by_2 = Column(String, nullable=True)
    snapshot_id = Column(String, nullable=True)
    milp_run_id = Column(String, nullable=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    from_facility = relationship(
        "Facility", foreign_keys=[from_facility_id], back_populates="transfers_from"
    )
    to_facility = relationship(
        "Facility", foreign_keys=[to_facility_id], back_populates="transfers_to"
    )
    medicine = relationship("Medicine")
    audit_events = relationship("AuditLog", back_populates="transfer")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String, nullable=False)
    user_id = Column(String, nullable=True)
    user_role = Column(String, nullable=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=True)
    transfer_id = Column(Integer, ForeignKey("transfers.id"), nullable=True)
    detail = Column(Text, nullable=True)
    snapshot_id = Column(String, nullable=True)
    # Canonical immutable audit contract; legacy event/user/detail fields remain aliases.
    actor_id = Column(String(120), nullable=True, index=True)
    actor_role = Column(String(40), nullable=True)
    action = Column(String(100), nullable=True, index=True)
    target_type = Column(String(80), nullable=True)
    target_id = Column(String(160), nullable=True)
    reason_code = Column(String(80), nullable=True)
    payload_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    facility = relationship("Facility", back_populates="audit_events")
    transfer = relationship("Transfer", back_populates="audit_events")


class TransferApproval(Base):
    __tablename__ = "transfer_approvals"
    id = Column(Integer, primary_key=True)
    transfer_id = Column(Integer, ForeignKey("transfers.id"), nullable=False, index=True)
    user_id = Column(String, nullable=False)
    user_role = Column(String, nullable=False)
    action = Column(String(30), nullable=False)
    reason_code = Column(String(80), nullable=False)
    approved_at = Column(DateTime, nullable=False, default=utcnow)
    __table_args__ = (
        UniqueConstraint("transfer_id", "user_id", "action", name="uq_transfer_approval_actor"),
    )


class OfflineEvent(Base):
    __tablename__ = "offline_events"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String, nullable=False)
    payload = Column(Text, nullable=True)
    user_id = Column(String, nullable=True)
    synced = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow)
    synced_at = Column(DateTime, nullable=True)


class StockEvent(Base):
    """Immutable, idempotently ingested stock ledger event."""

    __tablename__ = "stock_events"
    id = Column(Integer, primary_key=True)
    event_key = Column(String(160), nullable=False, unique=True, index=True)
    stockcard_id = Column(String(160), nullable=False, index=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False, index=True)
    batch_id = Column(String, ForeignKey("batches.batch_id"), nullable=True)
    event_timestamp = Column(DateTime, nullable=False, default=utcnow)
    effective_date = Column(Date, nullable=False, index=True)
    event_type = Column(String(40), nullable=False)
    qty_units = Column(Integer, nullable=False)
    is_zero_stock = Column(Boolean, nullable=False, default=False)
    is_rationed = Column(Boolean, nullable=False, default=False)


class PhysicalCount(Base):
    __tablename__ = "physical_counts"
    id = Column(Integer, primary_key=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False, index=True)
    count_date = Column(Date, nullable=False)
    physical_qty = Column(Integer, nullable=False)
    system_qty = Column(Integer, nullable=False)


class Surveillance(Base):
    __tablename__ = "surveillance"
    id = Column(Integer, primary_key=True)
    district_id = Column(String, nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    disease_code = Column(String, nullable=False, index=True)
    case_count = Column(Integer, nullable=False)


class Route(Base):
    __tablename__ = "routes"
    id = Column(Integer, primary_key=True)
    from_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    to_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    transit_days = Column(Float, nullable=False)
    fixed_cost = Column(Float, nullable=False, default=0)
    var_cost = Column(Float, nullable=False, default=0)
    max_units = Column(Integer, nullable=False)
    max_volume = Column(Float, nullable=False)
    cold_chain_ok = Column(Boolean, nullable=False, default=False)
    __table_args__ = (UniqueConstraint("from_id", "to_id", name="uq_route_pair"),)


class ATCSubstitute(Base):
    __tablename__ = "atc_substitutes"
    id = Column(Integer, primary_key=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False, index=True)
    substitute_medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False, index=True)
    conversion_ratio = Column(Float, nullable=False, default=1.0)
    clinical_notes = Column(Text, nullable=False, default="")
    equivalence_ratio = synonym("conversion_ratio")
    __table_args__ = (
        UniqueConstraint("medicine_id", "substitute_medicine_id", name="uq_atc_substitute"),
    )


class CreditLedger(Base):
    __tablename__ = "credit_ledger"
    id = Column(Integer, primary_key=True)
    entry_key = Column(String(160), nullable=False, unique=True, index=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=True)
    entry_type = Column(String(40), nullable=False, default="credit", index=True)
    amount = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False, default=0.0)
    reason = Column(Text, nullable=False, default="")
    ref_id = Column(String(160), nullable=True, index=True)
    currency = Column(String(3), nullable=False, default="INR")
    description = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=True, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=True, index=True)
    alert_type = Column(String(60), nullable=False, index=True)
    severity = Column(String(20), nullable=False)
    message = Column(Text, nullable=False)
    tier = Column(String(24), nullable=False, default="passive")
    status = Column(String(24), nullable=False, default="open")
    disposition_status = Column(String(24), nullable=False, default="open", index=True)
    acknowledged_by = Column(String(120), nullable=True)
    disposition = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    resolved_at = Column(DateTime, nullable=True)


class ForecastCache(Base):
    __tablename__ = "forecast_cache"
    id = Column(Integer, primary_key=True)
    cache_key = Column(String(200), nullable=False, unique=True, index=True)
    result_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class OptimizerRun(Base):
    __tablename__ = "optimizer_runs"

    id = Column(Integer, primary_key=True)
    run_id = Column(String(40), nullable=False, unique=True, index=True)
    snapshot_id = Column(String(100), nullable=False, unique=True, index=True)
    run_timestamp = Column(String(40), nullable=False)
    plan_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class BackstopShipment(Base):
    __tablename__ = "backstop_shipments"
    id = Column(Integer, primary_key=True)
    transfer_id = Column(Integer, ForeignKey("transfers.id"), nullable=False, unique=True)
    observed_demand = Column(Float, nullable=False)
    forecast_p90 = Column(Float, nullable=False)
    quantity_units = Column(Integer, nullable=False)
    triggered_at = Column(DateTime, nullable=False, default=utcnow)


def _append_only(mapper, connection, target):
    raise ValueError(f"{target.__class__.__name__} rows are append-only")


for _immutable_model in (AuditLog, TransferApproval, CreditLedger, BackstopShipment, OptimizerRun):
    sqlalchemy_event.listen(_immutable_model, "before_update", _append_only)
    sqlalchemy_event.listen(_immutable_model, "before_delete", _append_only)


@sqlalchemy_event.listens_for(AuditLog, "before_insert")
def _populate_canonical_audit_fields(_mapper, _connection, row: AuditLog) -> None:
    """Keep legacy audit writes populated in the canonical append-only schema."""
    row.actor_id = row.actor_id or row.user_id or "system"
    row.actor_role = row.actor_role or row.user_role or "system"
    row.action = row.action or row.event_type
    if row.target_type is None and (row.transfer_id is not None or row.facility_id is not None):
        row.target_type = "transfer" if row.transfer_id is not None else "facility"
    if row.target_id is None:
        row.target_id = (
            str(row.transfer_id if row.transfer_id is not None else row.facility_id)
            if (row.transfer_id is not None or row.facility_id is not None)
            else None
        )
    if row.payload_json is None:
        row.payload_json = row.detail or "{}"
    if row.reason_code is None and row.detail:
        try:
            row.reason_code = json.loads(row.detail).get("reason_code")
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass


@sqlalchemy_event.listens_for(Alert, "before_insert")
@sqlalchemy_event.listens_for(Alert, "before_update")
def _synchronize_alert_disposition(_mapper, _connection, row: Alert) -> None:
    if row.disposition_status == "open" and row.status != "open":
        row.disposition_status = row.status
    elif row.status == "open" and row.disposition_status != "open":
        row.status = row.disposition_status
