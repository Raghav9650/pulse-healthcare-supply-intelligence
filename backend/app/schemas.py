"""Pydantic v2 schemas for API contracts."""
from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


# ---- Users / RBAC ----
class UserBase(BaseModel):
    id: str
    role: str


class UserOut(UserBase):
    model_config = ConfigDict(from_attributes=True)


# ---- Facilities ----
class FacilityBase(BaseModel):
    facility_code: str
    name: str
    tier: str
    area: Optional[str] = None
    district_id: Optional[str] = None
    cold_chain_capable: bool = False
    controlled_license: bool = False


class FacilityCreate(FacilityBase):
    pass


class FacilityOut(FacilityBase):
    id: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Medicines ----
class MedicineBase(BaseModel):
    code: str
    name: str
    description: Optional[str] = None
    ven_tier: Optional[str] = None
    pack_size: int = Field(default=12, ge=1)
    unit_volume: float = Field(default=0.0, ge=0)
    cold_chain_required: bool = False
    is_controlled: bool = False
    atc_code: Optional[str] = None


class MedicineCreate(MedicineBase):
    pass


class MedicineOut(MedicineBase):
    id: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Stock ----
class StockBase(BaseModel):
    facility_id: int
    medicine_id: int
    on_hand: int = Field(default=0, ge=0)
    daily_use: float = Field(default=0.0, ge=0)
    cover_days: float = Field(default=0.0, ge=0)
    status: str = Field(default="Healthy")


class StockCreate(StockBase):
    pass


class StockOut(StockBase):
    id: int
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Batches ----
class BatchBase(BaseModel):
    facility_id: int
    medicine_id: int
    batch_number: str
    batch_id: Optional[str] = None
    receipt_date: Optional[date] = None
    qty_units: Optional[int] = Field(default=None, ge=0)
    quantity: int = Field(ge=0)
    expiry_date: datetime


class BatchCreate(BatchBase):
    pass


class BatchOut(BatchBase):
    id: int
    is_expired: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Transfers ----
class TransferBase(BaseModel):
    from_facility_id: int
    to_facility_id: int
    medicine_id: int
    quantity: int = Field(ge=1)
    packs: int = Field(default=1, ge=1)
    objective_score: Optional[float] = None
    reason: Optional[str] = None


class TransferCreate(TransferBase):
    pass


class TransferUpdate(BaseModel):
    state: Optional[str] = None
    approved_by_1: Optional[str] = None
    approved_by_2: Optional[str] = None
    reason: Optional[str] = None


class TransferOut(TransferBase):
    id: int
    transfer_id: str
    state: str
    created_by: Optional[str] = None
    approved_by_1: Optional[str] = None
    approved_by_2: Optional[str] = None
    snapshot_id: Optional[str] = None
    milp_run_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- MILP ----
class MILPRunRequest(BaseModel):
    medicine_code: Optional[str] = None
    snapshot_id: Optional[str] = None


class MILPRecommendation(BaseModel):
    transfer_id: str
    from_facility: str
    to_facility: str
    medicine: str
    quantity: int
    packs: int
    objective_score: float
    state: str
    reason: Optional[str] = None


class MILPRunResponse(BaseModel):
    run_id: str
    recommendations: List[MILPRecommendation]


# ---- Forecast ----
class ForecastRequest(BaseModel):
    medicine_code: Optional[str] = None
    facility_code: Optional[str] = None
    horizon_days: int = Field(default=30, ge=1, le=365)


class ForecastPoint(BaseModel):
    day: str
    demand: float
    lower: float
    upper: float


class ForecastResponse(BaseModel):
    medicine: str
    facility: Optional[str] = None
    horizon_days: int
    points: List[ForecastPoint]


# ---- Audit ----
class AuditEventOut(BaseModel):
    id: int
    event_type: str
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    facility: Optional[str] = None
    transfer_id: Optional[str] = None
    detail: Optional[str] = None
    snapshot_id: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Offline ----
class OfflineEventOut(BaseModel):
    id: int
    event_type: str
    payload: Optional[str] = None
    user_id: Optional[str] = None
    synced: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
