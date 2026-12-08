"""Strict Pydantic v2 contracts shared across backend layers."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Positive = Annotated[int, Field(ge=0)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LedgerSnapshot(Contract):
    snapshot_id: str = Field(min_length=1)
    generated_at: datetime
    facility_id: int
    medicine_id: int
    effective_through: date
    on_hand_units: int
    amc_units_per_month: float
    ledger_event_count: int
    events: list["LedgerEvent"]


class LedgerEvent(Contract):
    event_key: str
    effective_date: date
    event_timestamp: datetime
    event_type: str
    qty_units: int
    is_zero_stock: bool
    is_rationed: bool


class StockEventIn(Contract):
    model_config = ConfigDict(extra="forbid", strict=False)
    event_key: str = Field(min_length=1, max_length=160)
    stockcard_id: str = Field(min_length=1, max_length=160)
    facility_id: int = Field(gt=0)
    medicine_id: int = Field(gt=0)
    batch_id: str | None = None
    event_timestamp: datetime
    effective_date: date
    event_type: str = Field(min_length=1, max_length=40)
    qty_units: int
    is_zero_stock: bool = False
    is_rationed: bool = False


class EventIngestResponse(Contract):
    event_key: str
    inserted: bool
    ledger_id: int


class IRITask(Contract):
    task_id: str
    facility_id: int
    medicine_id: int
    priority: Literal["routine", "watch", "urgent", "vital"]
    reason: str
    due_date: date


class ForecastQuantile(Contract):
    period: date
    p10: Positive
    p50: Positive
    p90: Positive
    p99: Positive

    @model_validator(mode="after")
    def quantiles_are_ordered(self):
        if not self.p10 <= self.p50 <= self.p90 <= self.p99:
            raise ValueError("Forecast quantiles must satisfy P10 ≤ P50 ≤ P90 ≤ P99")
        return self


class TransferProposal(Contract):
    transfer_id: str
    from_id: int
    to_id: int
    medicine_id: int
    from_code: str
    to_code: str
    medicine_code: str
    batch_id: str | None = None
    packs: int = Field(ge=1)
    qty_units: int = Field(ge=1)
    status: Literal["proposed", "ready", "needs_review", "blocked", "approved", "completed"]
    transit_days: float
    snapshot_id: str
    milp_run_timestamp: datetime


class WhyNotLog(Contract):
    candidate_id: str
    from_id: int
    to_id: int
    medicine_id: int
    reason_code: str
    # Kept as a contract alias for consumers that group entries by violated constraint.
    constraint: str
    explanation: str
    snapshot_id: str


class CopilotResponse(Contract):
    answer: str
    snapshot_id: str
    milp_run_timestamp: datetime
    confirmed: bool = False
    proposal: TransferProposal | None = None


class ProcurementProposal(Contract):
    facility_id: int
    medicine_id: int
    medicine_code: str
    packs: int = Field(ge=1)
    qty_units: int = Field(ge=1)


class OptimizerResponse(Contract):
    run_id: str
    snapshot_id: str
    milp_run_timestamp: datetime
    horizon_days: int
    solver: str
    fallback_reason: str | None = None
    objective_value: float | None
    transfers: list[TransferProposal]
    procurement: list[ProcurementProposal]
    why_not_log: list[WhyNotLog]


class AlertRecord(Contract):
    id: int
    facility_id: int | None
    medicine_id: int | None
    tier: Literal["interruptive", "morning_digest", "passive"]
    severity: str
    message: str
    status: str
    disposition_status: str
    acknowledged_by: str | None
    disposition: str | None
    created_at: datetime


class AuditLogRecord(Contract):
    id: int
    actor_id: str
    actor_role: str
    action: str
    target_type: str | None
    target_id: str | None
    reason_code: str | None
    payload_json: str
    created_at: datetime


class CreditLedgerRecord(Contract):
    id: int
    facility_id: int | None
    entry_type: str
    amount: float
    balance_after: float
    reason: str
    ref_id: str | None
    created_at: datetime


class TransferApprovalRequest(Contract):
    reason_code: str = Field(min_length=2, max_length=80)


class TransferApprovalResponse(Contract):
    transfer_id: str
    status: Literal["approved"]
    donor_credit: float


class PolicyOverrideResponse(Contract):
    transfer_id: str
    status: Literal["awaiting_second_approval", "approved"]
    approvals: Literal[1, 2]


class OverridePolicyRequest(TransferApprovalRequest):
    transfer_id: str = Field(min_length=1, max_length=100)


class AlertDispositionRequest(Contract):
    status: Literal["acknowledged", "resolved", "dismissed"]
    disposition: str = Field(min_length=2, max_length=500)


class CopilotQuery(Contract):
    model_config = ConfigDict(extra="forbid", strict=False)
    query: str = Field(min_length=1, max_length=2000)
    action: Literal["query", "what_if", "approve_transfer", "override_policy"] = "query"
    run_id: str = Field(min_length=1, max_length=40)
    confirmed: bool = False
    transfer_id: str | None = Field(default=None, max_length=100)
    reason_code: str | None = Field(default=None, max_length=80)
    scenario: Literal["monsoon", "supplier_delay", "demand_surge", "cold_chain_loss"] | None = None

    @model_validator(mode="after")
    def require_action_arguments(self):
        if self.action in {"approve_transfer", "override_policy"} and not self.transfer_id:
            raise ValueError("transfer_id is required for transfer actions")
        if self.action == "override_policy" and not self.reason_code:
            raise ValueError("reason_code is required for policy overrides")
        if self.action == "what_if" and not self.scenario:
            raise ValueError("scenario is required for what-if actions")
        return self


class ForecasterRequest(Contract):
    model_config = ConfigDict(extra="forbid", strict=False)
    medicine_id: int | None = Field(default=None, ge=1)
    facility_id: int | None = Field(default=None, ge=1)
    horizon_days: int = Field(default=14, ge=1, le=90)
    current_date: date | None = None
    timeout_seconds: float = Field(default=2.0, gt=0, le=30)


class QuantileForecast(Contract):
    medicine_id: int
    facility_id: int
    model: Literal["smooth", "intermittent_croston", "intermittent_tsb", "district_prior"]
    adi: float
    cv2: float
    sparse_history: bool
    points: list[ForecastQuantile]


class ForecasterSeries(Contract):
    medicine_id: int
    medicine_code: str
    facility_id: int
    facility_code: str
    model: Literal[
        "smooth", "intermittent_croston", "intermittent_tsb", "district_prior", "amc_fallback"
    ]
    adi: float
    cv2: float
    history_days: int
    sparse_history: bool
    points: list[ForecastQuantile]
    fefo_waste_units_14d: int
    surveillance_lag7: int


class ForecasterResponse(Contract):
    generated_at: datetime
    horizon_days: int
    fallback_used: bool
    fallback_source: Literal["model", "cache", "amc"]
    series: list[ForecasterSeries]


class ChaosReplayRequest(Contract):
    model_config = ConfigDict(extra="forbid", strict=False)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    start_date: date | None = None
    scenario: Literal["monsoon", "supplier_delay", "demand_surge", "cold_chain_loss"] = "monsoon"
    route_capacity_reduction: int = Field(default=35, ge=0, le=80)
    demand_surge_percent: int = Field(default=20, ge=0, le=100)


class ReplayPeriod(Contract):
    start: date
    end: date


class ReplayScenarioParameters(Contract):
    route_capacity_reduction: int
    demand_surge_percent: int


class ReplayForecastSummary(Contract):
    endpoint: str
    timeout_fallback_used: bool
    fallback_source: Literal["model", "cache", "amc"]
    series_count: int


class ReplayStrategyMetrics(Contract):
    stockout_days_by_ven: dict[str, int]
    service_level_by_day: list[float]
    expiry_waste_units: int
    whole_pack_transfers: int
    emergency_procurements: int


class ReplayBenchmark(Contract):
    policy: ReplayStrategyMetrics
    naive: ReplayStrategyMetrics
    stockout_days_avoided_by_ven: dict[str, int]


class AlertDispositionCounts(Contract):
    generated: int
    acknowledged: int
    resolved: int
    open: int
    dismissed: int


class ReplayAuditCompleteness(Contract):
    expected: int
    recorded: int
    percent: float


class ReplayPolicyBreaches(Contract):
    total: int
    approved: int
    unapproved: int


class ChaosReplayResponse(Contract):
    schema_version: str
    run_id: str
    seed: int
    horizon_days: int
    generated_at: datetime
    period: ReplayPeriod
    scenario: Literal["monsoon", "supplier_delay", "demand_surge", "cold_chain_loss"]
    scenario_parameters: ReplayScenarioParameters
    scenario_injections: list[str]
    forecast: ReplayForecastSummary
    benchmark: ReplayBenchmark
    expiry_waste_prevented_units: int
    alert_disposition_funnel: dict[str, AlertDispositionCounts]
    audit_log_completeness: ReplayAuditCompleteness
    policy_breaches: ReplayPolicyBreaches
    random_seed_reproducibility: str
    artifacts: dict[str, str]
    markdown_report: str


class IntegrityIssue(Contract):
    id: int
    facility_id: int
    medicine_id: int
    iri: int
    lane: Literal["count_now", "quick_verify", "auto_adjust"]
    risk_score: float
    feature_explanations: dict[str, float]
    adjustment_written: bool


class IntegrityRunResponse(Contract):
    as_of: date
    count_now: list[IntegrityIssue]
    quick_verify: list[IntegrityIssue]
    auto_adjust: list[IntegrityIssue]
    issues: list[IntegrityIssue]
