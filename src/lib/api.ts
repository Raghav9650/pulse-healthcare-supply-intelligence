/** Typed API boundary for the Last-Mile Healthcare Supply Intelligence backend.
 * Uses Supabase access tokens in production and simulated identity headers only in local demo mode.
 */
import { getSupabaseClient, isDemoAuthEnabled } from "@/lib/supabase";

export type UserRole = "pharmacist" | "district_officer" | "admin";
export type ApiUser = { id: string; role: UserRole };
export type TransferApprovalResult = {
  transfer_id: string;
  status: "approved";
  donor_credit: number;
};
export type PolicyOverrideResult = {
  transfer_id: string;
  status: "awaiting_second_approval" | "approved";
  approvals: 1 | 2;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
    readonly details?: unknown,
    options?: ErrorOptions,
  ) {
    super(message, options);
    this.name = "ApiError";
  }
}

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL ??
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "")
).replace(/\/$/, "");
const API_REQUEST_TIMEOUT_MS = 20_000;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export interface Facility {
  id: number;
  facility_code: string;
  name: string;
  tier: string;
  area: string | null;
  district_id: string | null;
  cold_chain_capable: boolean;
  controlled_license: boolean;
  is_active: boolean;
  created_at: string;
}

export interface Medicine {
  id: number;
  code: string;
  name: string;
  description: string | null;
  ven_tier: string | null;
  pack_size: number;
  unit_volume: number;
  cold_chain_required: boolean;
  is_controlled: boolean;
  atc_code: string | null;
  is_active: boolean;
  created_at: string;
}

export interface StockRecord {
  id: number;
  facility_id: number;
  medicine_id: number;
  on_hand: number;
  daily_use: number;
  cover_days: number;
  status: string;
  updated_at: string;
}

export interface BatchRecord {
  id: number;
  facility_id: number;
  medicine_id: number;
  batch_number: string;
  batch_id: string | null;
  receipt_date: string | null;
  qty_units: number | null;
  quantity: number;
  expiry_date: string;
  is_expired: boolean;
  created_at: string;
}

export interface TransferRecord {
  id: number;
  transfer_id: string;
  from_facility_id: number;
  to_facility_id: number;
  medicine_id: number;
  quantity: number;
  packs: number;
  objective_score: number | null;
  reason: string | null;
  state: "pending" | "ready" | "needs_review" | "blocked" | "approved" | "completed";
  created_by: string | null;
  approved_by_1: string | null;
  approved_by_2: string | null;
  snapshot_id: string | null;
  milp_run_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface CopilotResponse {
  answer: string;
  snapshot_id: string;
  milp_run_timestamp: string;
  confirmed: boolean;
  proposal: TransferProposal | null;
}

export interface LedgerEvent {
  event_key: string;
  effective_date: string;
  event_timestamp: string;
  event_type: string;
  qty_units: number;
  is_zero_stock: boolean;
  is_rationed: boolean;
}
export interface LedgerSnapshot {
  snapshot_id: string;
  generated_at: string;
  facility_id: number;
  medicine_id: number;
  effective_through: string;
  on_hand_units: number;
  amc_units_per_month: number;
  ledger_event_count: number;
  events: LedgerEvent[];
}
export interface IRITask {
  task_id: string;
  facility_id: number;
  medicine_id: number;
  priority: "routine" | "watch" | "urgent" | "vital";
  reason: string;
  due_date: string;
}
export interface StockEventInput {
  event_key: string;
  stockcard_id: string;
  facility_id: number;
  medicine_id: number;
  batch_id?: string | null;
  event_timestamp: string;
  effective_date: string;
  event_type: string;
  qty_units: number;
  is_zero_stock?: boolean;
  is_rationed?: boolean;
}
export interface EventIngestResult {
  event_key: string;
  inserted: boolean;
  ledger_id: number;
}
export interface ForecastQuantile {
  period: string;
  p10: number;
  p50: number;
  p90: number;
  p99: number;
}
export interface TransferProposal {
  transfer_id: string;
  from_id: number;
  to_id: number;
  medicine_id: number;
  from_code: string;
  to_code: string;
  medicine_code: string;
  batch_id: string | null;
  packs: number;
  qty_units: number;
  status: "proposed" | "ready" | "needs_review" | "blocked" | "approved" | "completed";
  transit_days: number;
  snapshot_id: string;
  milp_run_timestamp: string;
}
export interface WhyNotLog {
  candidate_id: string;
  from_id: number;
  to_id: number;
  medicine_id: number;
  reason_code: string;
  constraint: string;
  explanation: string;
  snapshot_id: string;
}
export interface OptimizerResult {
  run_id: string;
  snapshot_id: string;
  milp_run_timestamp: string;
  horizon_days: number;
  solver: string;
  fallback_reason: string | null;
  objective_value: number | null;
  transfers: TransferProposal[];
  procurement: Array<{
    facility_id: number;
    medicine_id: number;
    medicine_code: string;
    packs: number;
    qty_units: number;
  }>;
  why_not_log: WhyNotLog[];
}
export interface CreditLedgerRecord {
  id: number;
  facility_id: number | null;
  entry_type: string;
  amount: number;
  balance_after: number;
  reason: string;
  ref_id: string | null;
  created_at: string;
}
export interface AuditLogRecord {
  id: number;
  actor_id: string;
  actor_role: string;
  action: string;
  target_type: string | null;
  target_id: string | null;
  reason_code: string | null;
  payload_json: string;
  created_at: string;
}
export interface IntegrityResult {
  as_of: string;
  count_now: Array<{
    id: number;
    facility_id: number;
    medicine_id: number;
    iri: number;
    lane: string;
    risk_score: number;
    feature_explanations: Record<string, number>;
    adjustment_written: boolean;
  }>;
  quick_verify: Array<{
    id: number;
    facility_id: number;
    medicine_id: number;
    iri: number;
    lane: string;
    risk_score: number;
    feature_explanations: Record<string, number>;
    adjustment_written: boolean;
  }>;
  auto_adjust: Array<{
    id: number;
    facility_id: number;
    medicine_id: number;
    iri: number;
    lane: string;
    risk_score: number;
    feature_explanations: Record<string, number>;
    adjustment_written: boolean;
  }>;
  issues: Array<{
    id: number;
    facility_id: number;
    medicine_id: number;
    iri: number;
    lane: string;
    risk_score: number;
    feature_explanations: Record<string, number>;
    adjustment_written: boolean;
  }>;
}

export type CopilotAction = "query" | "what_if" | "approve_transfer" | "override_policy";
export type CopilotQuery = {
  query: string;
  action?: CopilotAction;
  run_id: string;
  confirmed?: boolean;
  transfer_id?: string;
  reason_code?: string;
  scenario?: "monsoon" | "supplier_delay" | "demand_surge" | "cold_chain_loss";
};

export interface AlertRecord {
  id: number;
  facility_id: number | null;
  medicine_id: number | null;
  tier: "interruptive" | "morning_digest" | "passive";
  severity: string;
  status: string;
  disposition_status: string;
  acknowledged_by: string | null;
  disposition: string | null;
  message: string;
  created_at: string;
}

export interface ForecasterResult {
  generated_at: string;
  horizon_days: number;
  fallback_used: boolean;
  fallback_source: "model" | "cache" | "amc";
  series: Array<{
    medicine_id: number;
    medicine_code: string;
    facility_id: number;
    facility_code: string;
    model: string;
    adi: number;
    cv2: number;
    history_days: number;
    sparse_history: boolean;
    points: Array<{ period: string; p10: number; p50: number; p90: number; p99: number }>;
    fefo_waste_units_14d: number;
    surveillance_lag7: number;
  }>;
}

export interface ChaosReplayResult {
  schema_version: string;
  run_id: string;
  seed: number;
  horizon_days: number;
  generated_at: string;
  period: { start: string; end: string };
  scenario: string;
  scenario_parameters: { route_capacity_reduction: number; demand_surge_percent: number };
  scenario_injections: string[];
  forecast: {
    endpoint: string;
    timeout_fallback_used: boolean;
    fallback_source: string;
    series_count: number;
  };
  benchmark: {
    policy: {
      stockout_days_by_ven: Record<string, number>;
      service_level_by_day: number[];
      expiry_waste_units: number;
      whole_pack_transfers: number;
      emergency_procurements: number;
    };
    naive: {
      stockout_days_by_ven: Record<string, number>;
      service_level_by_day: number[];
      expiry_waste_units: number;
      whole_pack_transfers: number;
      emergency_procurements: number;
    };
    stockout_days_avoided_by_ven: Record<string, number>;
  };
  expiry_waste_prevented_units: number;
  alert_disposition_funnel: Record<
    string,
    { generated: number; acknowledged: number; resolved: number; open: number; dismissed: number }
  >;
  audit_log_completeness: { expected: number; recorded: number; percent: number };
  policy_breaches: { total: number; approved: number; unapproved: number };
  random_seed_reproducibility: string;
  artifacts: { json: string; markdown: string };
  markdown_report: string;
}

export const demoUsers: ApiUser[] = [
  { id: "user_pharma_1", role: "pharmacist" },
  { id: "user_dist_1", role: "district_officer" },
  { id: "user_admin_1", role: "admin" },
  { id: "user_admin_2", role: "admin" },
];

async function authHeaders(user?: ApiUser): Promise<Headers> {
  const headers = new Headers();
  if (isDemoAuthEnabled) {
    const effectiveUser = user ?? demoUsers[0];
    headers.set("X-User-Id", effectiveUser.id);
    headers.set("X-User-Role", effectiveUser.role);
    return headers;
  }

  const client = getSupabaseClient();
  if (!client)
    throw new Error("Sign-in is not configured. Set the Supabase URL and publishable key.");
  const { data, error } = await client.auth.getSession();
  if (error) throw new Error(`Could not read the sign-in session: ${error.message}`);
  const accessToken = data.session?.access_token;
  if (!accessToken) throw new Error("Sign in to continue.");
  headers.set("Authorization", `Bearer ${accessToken}`);
  return headers;
}

export async function streamUpdates(
  user: ApiUser,
  signal: AbortSignal,
  onEvent: (event: "snapshot" | "update", payload: { snapshot_id?: string }) => void,
): Promise<void> {
  const headers = await authHeaders(user);
  const response = await fetch(`${API_BASE}/api/v1/stream/updates`, {
    headers,
    signal,
    cache: "no-store",
  });
  if (!response.ok || !response.body)
    throw new Error(`Stream connection failed (${response.status})`);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const event = block
          .split("\n")
          .find((line) => line.startsWith("event: "))
          ?.slice(7);
        const data = block
          .split("\n")
          .filter((line) => line.startsWith("data: "))
          .map((line) => line.slice(6))
          .join("\n");
        if ((event === "snapshot" || event === "update") && data) {
          let payload: unknown;
          try {
            payload = JSON.parse(data);
          } catch (cause) {
            throw new ApiError("The backend sent an invalid stream event.", null, data, { cause });
          }
          if (!isRecord(payload)) {
            throw new ApiError("The backend sent an unexpected stream event.", null, payload);
          }
          onEvent(event, {
            snapshot_id: typeof payload.snapshot_id === "string" ? payload.snapshot_id : undefined,
          });
        }
        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    reader.releaseLock();
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { user?: ApiUser } = {},
): Promise<T> {
  const { user, headers, ...init } = options;
  const requestHeaders = new Headers(headers);
  const credentials = await authHeaders(user);
  credentials.forEach((value, key) => requestHeaders.set(key, value));
  if (init.body && !requestHeaders.has("Content-Type")) {
    requestHeaders.set("Content-Type", "application/json");
  }

  let response: Response;
  const controller = init.signal ? null : new AbortController();
  let timedOut = false;
  const timeout = controller
    ? setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, API_REQUEST_TIMEOUT_MS)
    : null;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: requestHeaders,
      signal: init.signal ?? controller!.signal,
    });
  } catch (cause) {
    if (init.signal?.aborted) throw cause;
    const message = cause instanceof Error ? cause.message : String(cause);
    const reason = timedOut ? "request timed out" : message;
    throw new ApiError(`Backend unreachable at ${API_BASE}${path}. ${reason}`, null, undefined, {
      cause,
    });
  } finally {
    if (timeout !== null) clearTimeout(timeout);
  }

  if (!response.ok) {
    const raw = await response.text();
    let details: unknown = raw.slice(0, 500);
    try {
      details = JSON.parse(raw);
    } catch {
      // Plain-text responses remain available as bounded error details.
    }
    const serverDetail = isRecord(details) ? details.detail : details;
    const message =
      typeof serverDetail === "string"
        ? serverDetail.slice(0, 500)
        : "The backend returned an error response.";
    throw new ApiError(
      `API request failed (${response.status}): ${message}`,
      response.status,
      details,
    );
  }
  if (response.status === 204) {
    throw new ApiError("The backend returned an empty response where JSON was expected.", 204);
  }
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    throw new ApiError(
      "The backend returned a non-JSON response where JSON was expected.",
      response.status,
    );
  }
  try {
    return (await response.json()) as T;
  } catch (cause) {
    throw new ApiError("The backend returned invalid JSON.", response.status, undefined, { cause });
  }
}

export const api = {
  // Facilities
  facilities: (user?: ApiUser) => apiRequest<Facility[]>("/api/v1/facilities", { user }),

  // Stock / inventory
  stock: (user?: ApiUser) => apiRequest<StockRecord[]>("/api/v1/stock", { user }),

  batches: (user?: ApiUser) => apiRequest<BatchRecord[]>("/api/v1/batches", { user }),

  // Transfers
  transfers: (user?: ApiUser) => apiRequest<TransferRecord[]>("/api/v1/transfers", { user }),

  createTransfer: (
    body: {
      from_facility_id: number;
      to_facility_id: number;
      medicine_id: number;
      quantity: number;
      packs?: number;
      batch_id?: string | null;
      optimizer_run_id?: string;
      proposal_id?: string;
      objective_score?: number;
      reason?: string;
    },
    user?: ApiUser,
  ) =>
    apiRequest<TransferRecord>("/api/v1/transfers", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),

  // MILP optimization
  milpRun: (body: { medicine_code?: string; snapshot_id?: string }, user?: ApiUser) =>
    apiRequest<{
      run_id: string;
      recommendations: Array<{
        transfer_id: string;
        from_facility: string;
        to_facility: string;
        medicine: string;
        quantity: number;
        packs: number;
        objective_score: number;
        state: string;
        reason?: string | null;
      }>;
    }>("/api/v1/milp/run", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),

  // Forecast
  forecastRun: (
    body: { medicine_code?: string; facility_code?: string; horizon_days?: number },
    user?: ApiUser,
  ) =>
    apiRequest<{
      medicine: string;
      facility: string | null;
      horizon_days: number;
      points: Array<{ day: string; demand: number; lower: number; upper: number }>;
    }>("/api/v1/forecast/run", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),

  // Canonical Part 1–4 endpoints
  health: (user?: ApiUser) => apiRequest<{ status: string }>("/health", { user }),
  streamUpdates,
  optimizerSolve: (body: { current_date?: string }, user?: ApiUser) =>
    apiRequest<OptimizerResult>("/api/v1/optimizer/solve", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),
  forecasterRun: (
    body: {
      facility_id?: number;
      medicine_id?: number;
      horizon_days?: number;
      current_date?: string;
      timeout_seconds?: number;
    },
    user?: ApiUser,
  ) =>
    apiRequest<ForecasterResult>("/api/v1/forecaster/run", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),
  integrityRun: (today?: string, user?: ApiUser) =>
    apiRequest<IntegrityResult>(
      `/api/v1/integrity/run${today ? `?today=${encodeURIComponent(today)}` : ""}`,
      { method: "POST", user },
    ),
  medicines: (user?: ApiUser) => apiRequest<Medicine[]>("/api/v1/medicines", { user }),
  alerts: (user?: ApiUser) => apiRequest<AlertRecord[]>("/api/v1/alerts", { user }),
  auditLogs: (user?: ApiUser) => apiRequest<AuditLogRecord[]>("/api/v1/audit/logs", { user }),
  credits: (user?: ApiUser) => apiRequest<CreditLedgerRecord[]>("/api/v1/credits", { user }),
  ledgerSnapshot: (facilityId: number, medicineId: number, asOf?: string, user?: ApiUser) => {
    const params = new URLSearchParams({
      facility_id: String(facilityId),
      medicine_id: String(medicineId),
    });
    if (asOf) params.set("as_of", asOf);
    return apiRequest<LedgerSnapshot>(`/api/v1/ledger/snapshot?${params}`, { user });
  },
  ingestEvent: (body: StockEventInput, user?: ApiUser) =>
    apiRequest<EventIngestResult>("/api/v1/events/ingest", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),
  updateAlertDisposition: (
    alertId: number,
    body: { status: "acknowledged" | "resolved" | "dismissed"; disposition: string },
    user?: ApiUser,
  ) =>
    apiRequest<AlertRecord>(`/api/v1/alerts/${alertId}/disposition`, {
      method: "PATCH",
      body: JSON.stringify(body),
      user,
    }),
  approveTransfer: (transferId: string, reasonCode: string, user?: ApiUser) =>
    apiRequest<TransferApprovalResult>(
      `/api/v1/transfers/${encodeURIComponent(transferId)}/approve`,
      { method: "POST", body: JSON.stringify({ reason_code: reasonCode }), user },
    ),
  overridePolicy: (transferId: string, reasonCode: string, user?: ApiUser) =>
    apiRequest<PolicyOverrideResult>("/api/v1/transfers/override-policy", {
      method: "POST",
      body: JSON.stringify({ transfer_id: transferId, reason_code: reasonCode }),
      user,
    }),
  copilotQuery: (body: CopilotQuery, user?: ApiUser) =>
    apiRequest<CopilotResponse>("/api/v1/copilot/query", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),
  chaosReplay: (
    body: {
      seed?: number;
      start_date?: string;
      scenario?: "monsoon" | "supplier_delay" | "demand_surge" | "cold_chain_loss";
      route_capacity_reduction?: number;
      demand_surge_percent?: number;
    },
    user?: ApiUser,
  ) =>
    apiRequest<ChaosReplayResult>("/api/v1/simulation/chaos-30d", {
      method: "POST",
      body: JSON.stringify(body),
      user,
    }),
};
