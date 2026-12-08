<div align="center">
  <img src="docs/assets/banner.svg" alt="Pulse — Last-Mile Healthcare Supply Intelligence" width="100%" />
  <br /><br />

[![Next.js](https://img.shields.io/badge/Next.js-15-000?style=flat-square&logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=white)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00?style=flat-square)](https://www.sqlalchemy.org/)
[![PuLP](https://img.shields.io/badge/MILP-PuLP%20%2B%20HiGHS-0EA5E9?style=flat-square)](https://coin-or.github.io/pulp/)
[![Tests](https://img.shields.io/badge/tests-45%20passing-2EA44F?style=flat-square)](#verification)
[![License](https://img.shields.io/badge/license-MIT-3B82F6?style=flat-square)](#license)

  <sub>
    <a href="#quickstart">Quickstart</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#api-reference">API reference</a>
  </sub>
</div>

---

**Pulse** is a full-stack command center for last-mile medicine distribution. It turns a noisy stock ledger into a defensible plan: recover true demand from censored history, forecast the next 14 days, and solve a **batch-aware redistribution MILP** that moves whole packs, FEFO-first, inside hard safety and policy gates.

Every recommendation carries a reason. Every refusal is logged. Every approval is auditable. And a paired 30-day replay shows the policy beating a naive baseline instead of asserting it.

---

## Contents

- [Overview](#overview)
- [The problem](#the-problem)
- [How it works](#how-it-works)
- [Screens](#screens)
- [The canonical network](#the-canonical-network)
- [Capabilities](#capabilities)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Quickstart](#quickstart)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [API reference](#api-reference)
- [Verification](#verification)
- [Demo script](#demo-script)
- [Project structure](#project-structure)
- [What makes it different](#what-makes-it-different)
- [Limitations & roadmap](#limitations--roadmap)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

| Layer            | What it delivers                                                               |
| ---------------- | ------------------------------------------------------------------------------ |
| **Ledger**       | Idempotent event ingestion with effective-date replay and zero-stock-aware AMC |
| **Demand**       | Censored-demand recovery, ADI/CV² routing and P10–P99 quantiles                |
| **Optimization** | Whole-pack, batch-aware MILP on PuLP + HiGHS with a deterministic fallback     |
| **Governance**   | Server-side RBAC, two-person overrides and append-only audit                   |
| **Proof**        | Deterministic 30-day policy-vs-baseline replay                                 |

The result is a system that behaves like an operations tool, not a dashboard: it explains what it did, refuses what it must, and leaves evidence behind.

---

## The problem

Last-mile stock does not fail because data is missing. It fails because data is **late, dirty, censored by stockouts, and trapped in silos**.

One facility runs out of a vital medicine while another 40 km away holds the same batch until it expires. Stockouts hide demand, so the next forecast under-buys. Offline events arrive out of order. Approvals live in chat.

Pulse closes that loop end to end:

- **See** real cover by facility and SKU, not a spreadsheet snapshot.
- **Predict** demand under intermittent, rationed and outbreak conditions.
- **Decide** with a constrained MILP that respects donor safety, expiry, cold chain and transport capacity.
- **Govern** with role checks, dual sign-off and immutable evidence.
- **Prove** the policy beats the baseline with a deterministic chaos replay.

---

## How it works

```mermaid
flowchart LR
  A["1 · Ingest<br/>idempotent event_key"]:::step
  B["2 · Reconcile<br/>effective-date replay"]:::step
  C["3 · Recover<br/>censored demand"]:::step
  D["4 · Forecast<br/>P10–P99 · 14 days"]:::step
  E["5 · Optimize<br/>whole-pack MILP"]:::hot
  F["6 · Govern<br/>dual sign-off · audit"]:::step
  G["7 · Stream<br/>SSE snapshots"]:::step
  A --> B --> C --> D --> E --> F --> G
  classDef step fill:#0b1624,stroke:#2b6b8c,color:#e8f2fb,stroke-width:1px
  classDef hot fill:#0c2436,stroke:#38bdf8,color:#e8f2fb,stroke-width:1.5px
```

| Stage         | What happens                                                                                                                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| **Ingest**    | Stock events arrive with a unique `event_key`; duplicate retries are rejected at the database boundary.                                    |
| **Reconcile** | Events replay by `effective_date`, so backdated offline sync lands in the right place. AMC uses 90 days and drops zero-stock days.         |
| **Recover**   | Tobit-style recovery for continuous demand and truncated-Poisson EM for intermittent demand restore what stockouts hid.                    |
| **Forecast**  | ADI / CV² routing selects smooth, Croston or TSB behaviour; sparse series use district priors. Output is `P10 ≤ P50 ≤ P90 ≤ P99`.          |
| **Optimize**  | A 14-day MILP selects packages, batches and routes under donor safety, FEFO, cooldown, shelf-life, cold-chain, licence and capacity gates. |
| **Govern**    | Approvals, dual sign-off, credits, alerts and audit rows persist; SSE pushes cursor-based updates to every client.                         |

---

## Screens

The application includes six operational views:

- **Command overview:** network health, stockout risk and pending actions.
- **Inventory & ledger:** stockcards, integrity lanes and the offline queue.
- **Demand forecasts:** de-censored demand with P10–P99 bands and fallback source.
- **Transfer workspace:** whole-pack proposals with batch, transit and WhyNotLog.
- **Governance & audit:** credits, approvals and the append-only audit trail.
- **Resilience replay:** paired 30-day benchmark against a naive reorder baseline.

---

## The canonical network

The seed is deliberately hostile: three facilities, three medicines, and every failure mode at once.

| Facility | Tier                    | Medicine X                       | Medicine Y                  | Medicine Z    |
| -------- | ----------------------- | -------------------------------- | --------------------------- | ------------- |
| **A**    | Central Depot           | **5 units · ~4 days · Critical** | 80 · surplus                | 20 · normal   |
| **B**    | District Hospital       | 100 · surplus, near expiry       | 10 · **~2 days · Critical** | 15 · low      |
| **C**    | Community Health Centre | 20 · normal                      | 15 · **~3 days · Critical** | 120 · surplus |

The optimizer responds with whole-pack FEFO transfers — for example **B → A, 24 units / 2 packs of X** and **C → B, 36 units / 3 packs of Z** — while refusing unsafe moves with a typed reason such as `cold_chain_route`, `controlled_license`, `donor_hysteresis` or `anti_cannibalization`.

---

## Capabilities

### 1 · Event-sourced ledger and true AMC

- `POST /api/v1/events/ingest` with a unique `event_key` is **idempotent** under retries and concurrent duplicates.
- Effective-date replay reconciles backdated and offline events in the correct order.
- 90-day monthlyized consumption (AMC) **excludes explicitly zero-stock days** instead of averaging them into demand.
- Opening balances, zero-stock days, rationed dispensing, ghost stock and offline sync fixtures are seeded for testing.

### 2 · Constrained 14-day redistribution MILP

- Integer **whole wholesale packs**, never fractional units.
- `1.25 ×` seven-day donor safety buffer across all outgoing batches and routes.
- Five-day post-receipt cooldown and at least five days of shelf life after transit.
- FEFO batch selection with near-expiry **anti-cannibalization** at the recipient.
- Cold-chain route and facility checks, controlled-medicine licensing, route unit and volume caps, multi-SKU bundling.
- VEN weighting (Vital > Essential > Non-essential) plus residual **procurement packs** when redistribution cannot cover need.
- HiGHS solve capped at **5 seconds**; timeout, error or non-optimal result falls back to a deterministic heuristic with the same constraints.
- **WhyNotLog** explains every rejected route, batch and SKU with a stable reason code and snapshot.

### 3 · Inventory integrity and de-censoring

- `IRI = physical_qty − system_qty`, with additive risk explanations (count age, transaction volume, emergency dispensing).
- Three-lane cycle-count routing: **Count Now / Quick Verify / Auto-Adjust**, with idempotent adjustment keys.
- **Tobit-style censored-demand recovery** for continuous demand and **truncated-Poisson EM** for intermittent demand.
- Outbreak dates anchored from surveillance reports rather than smoothed away.
- ATC substitute stock netted before net-shortage calculation.

### 4 · Multi-regime demand forecasting

- ADI / CV² classification routes each series to smooth, Croston or TSB behaviour.
- Sparse histories fall back to **district priors** with honest confidence bands.
- Ordered **P10 ≤ P50 ≤ P90 ≤ P99** quantiles over a 14-day horizon.
- 14-day FEFO batch-expiry waste simulation.
- Results cached; a timeout or model error serves cache first, then a deterministic AMC fallback.

### 5 · Governance that is enforceable

- Header-based demo RBAC (`pharmacist`, `district_officer`, `admin`).
- Policy-blocked transfers require **two distinct authorized users** with matching reason codes.
- Append-only audit, approval, credit and backstop records (ORM update/delete rejected).
- Donor priority credits: ₹10/unit, ₹1,000,000 network cap, ₹300,000 Central Depot cap.
- Tiered alerts: interruptive (Vital < 3 days), morning digest (< 14 days), passive.
- Copilot is **schema-constrained**; mutations and what-ifs require explicit `confirmed=True` and are audited with the snapshot and MILP timestamp.
- Emergency backstop allowed only when audited post-transfer demand exceeds the recorded P90.

### 6 · Offline-first frontend

- Every API call sends `X-User-Id` and `X-User-Role`.
- SSE live updates with cursor-based snapshots and keepalive.
- Demo **Simulate offline** mode queues stock scans in `localStorage`; reconnecting syncs them idempotently.
- Role-aware views, dual-signoff modal, WhyNotLog, Copilot drawer and a live solver snapshot.

### 7 · Proof by chaos replay

- `POST /api/v1/simulation/chaos-30d` runs a **paired** policy-vs-naive replay on the same seed and demand sequence.
- Injects outbreak demand, ghost stock, rationing, 48-hour offline sync, near-expiry lots and a forced forecaster timeout.
- Verifies whole-pack, donor-floor, route-capacity and shelf-life invariants.
- Writes atomic JSON and Markdown artifacts plus an audit entry; never changes live stock.

---

## Architecture

![System architecture](docs/assets/architecture.svg)

### Request lifecycle

```mermaid
sequenceDiagram
  autonumber
  participant U as Operator
  participant UI as Next.js
  participant API as FastAPI
  participant L as Ledger + AMC
  participant F as Forecaster
  participant O as MILP · HiGHS
  participant G as Governance

  U->>UI: Open workspace
  UI->>API: GET /ledger/snapshot + RBAC headers
  API->>L: Replay events by effective_date
  L-->>API: Stock, cover, AMC
  API-->>UI: Snapshot + snapshot_id

  UI->>API: POST /forecaster/run
  API->>F: Classify regime, recover demand
  F-->>API: P10–P99, 14-day horizon
  API-->>UI: Quantiles + fallback_source

  UI->>API: POST /optimizer/solve
  API->>O: Whole-pack MILP, 5 s cap
  O-->>API: Transfers + WhyNotLog
  API-->>UI: Plan + snapshot_id

  U->>UI: Approve transfer
  UI->>API: POST /transfers/{id}/approve
  API->>G: RBAC, dual sign-off, credit
  G-->>API: Committed + audit row
  API-->>UI: SSE update to every client
```

### Optimizer decision flow

```mermaid
flowchart TD
  A["Candidate: donor → recipient<br/>medicine · batch · route"]:::start
  B{"Donor keeps<br/>1.25 × 7-day cover?"}:::gate
  C{"Batch passes FEFO<br/>and ≥ 5 days shelf life?"}:::gate
  D{"Cold-chain capable<br/>route and recipient?"}:::gate
  E{"Controlled medicine<br/>licence present?"}:::gate
  F{"Route unit / volume<br/>capacity available?"}:::gate
  G{"Recipient near-expiry<br/>cannibalization risk?"}:::gate
  H["Allocate whole packs"]:::ok
  I{"Optimal within 5 s?"}:::gate
  J["Deterministic heuristic<br/>same constraints"]:::warn
  K["Plan + WhyNotLog<br/>+ snapshot_id"]:::ok

  A --> B
  B -- no --> R1["why_not: donor_hysteresis"]:::reject
  B -- yes --> C
  C -- no --> R2["why_not: expiry_window"]:::reject
  C -- yes --> D
  D -- no --> R3["why_not: cold_chain_route"]:::reject
  D -- yes --> E
  E -- no --> R4["why_not: controlled_license"]:::reject
  E -- yes --> F
  F -- no --> R5["why_not: route_capacity"]:::reject
  F -- yes --> G
  G -- yes --> R6["why_not: anti_cannibalization"]:::reject
  G -- no --> H
  H --> I
  I -- no --> J --> K
  I -- yes --> K

  classDef start fill:#0c2436,stroke:#38bdf8,color:#e8f2fb,stroke-width:1.5px
  classDef gate fill:#0b1624,stroke:#2b6b8c,color:#e8f2fb,stroke-width:1px
  classDef ok fill:#0d211a,stroke:#34d399,color:#e8f2fb,stroke-width:1.3px
  classDef warn fill:#2a2110,stroke:#f59e0b,color:#f8e3b0,stroke-width:1.1px
  classDef reject fill:#2a1116,stroke:#f87171,color:#ffd7d7,stroke-width:1px
```

**Request lifecycle:** ingest event → effective-date ledger + AMC → integrity issues → forecast quantiles → MILP allocation → governance approval → audited transfer or credit → SSE update to every client.

**Design rule:** safety and policy are constraints inside the solve. The heuristic fallback honours the same invariants, so a slow solver never becomes an unsafe plan.

---

## Tech stack

| Layer            | Choice                                                                  |
| ---------------- | ----------------------------------------------------------------------- |
| **Frontend**     | Next.js 15 (App Router), React 19, TypeScript 5.7, Tailwind CSS 4       |
| **UI**           | Radix primitives, shadcn-style local primitives, Lucide icons, Recharts |
| **Backend**      | FastAPI 0.115, Pydantic v2, SQLAlchemy 2.0, Uvicorn                     |
| **Optimization** | PuLP 3.3 + HiGHS (native solver, 5 s cap, deterministic fallback)       |
| **Statistics**   | NumPy, deterministic models (Croston, TSB, Tobit, truncated Poisson)    |
| **Database**     | SQLite by default (WAL); PostgreSQL via `DATABASE_URL`                  |
| **Realtime**     | Server-Sent Events                                                      |
| **Testing**      | pytest 8 + httpx / TestClient (45 tests)                                |

---

## Quickstart

### Prerequisites

- Python **3.11+**
- Node.js **20+** and npm
- _(Optional)_ PostgreSQL 14+

### 1 · Backend

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
APP_ENV=development DEMO_AUTH_ENABLED=true uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

On first start the backend:

1. applies additive SQLite migrations,
2. runs `Base.metadata.create_all()`,
3. seeds the canonical network **only if the facilities table is empty**,
4. backfills idempotent edge-case fixtures on older databases.

- Health check: <http://localhost:8000/health> → `{"status":"ok"}`
- OpenAPI docs: <http://localhost:8000/docs>

### 2 · Frontend

```bash
npm install
npm run dev
```

Open <http://localhost:3000>.

### 3 · Demo identities

Switch roles in the header (top-right):

| Identity        | Role             | Use it to show                    |
| --------------- | ---------------- | --------------------------------- |
| `user_pharma_1` | Pharmacist       | ordinary approvals, offline queue |
| `user_dist_1`   | District Officer | policy overrides, chaos replay    |
| `user_admin_1`  | Admin · Regional | first sign-off, admin views       |
| `user_admin_2`  | Admin · National | second distinct sign-off          |

> The role switcher uses simulated headers only in local development. Production uses Supabase Auth tokens; Neon remains the application database. Gmail sign-in requires Google OAuth credentials in a separate Supabase Auth project.

---

## Configuration

| Variable                               | Default                                                           | Purpose                                                                                                                                            |
| -------------------------------------- | ----------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`                         | `sqlite:///./app.db`                                              | SQLAlchemy connection string. Use PostgreSQL in production.                                                                                        |
| `NEXT_PUBLIC_API_URL`                  | `http://localhost:8000` in development; same-origin in production | Backend base URL used by the typed frontend client.                                                                                                |
| `ALLOWED_ORIGINS`                      | `http://localhost:3000,http://127.0.0.1:3000`                     | Comma-separated browser origins for cross-origin frontend deployments. Vercel deployment and production hostnames are also included automatically. |
| `APP_ENV`                              | `production`                                                      | Set to `development` or `demo` only for local/demo identity headers.                                                                               |
| `DEMO_AUTH_ENABLED`                    | `false`                                                           | Must be `true` with a local/demo `APP_ENV` to accept simulated identity headers. Always rejected on Vercel.                                        |
| `SUPABASE_URL`                         | unset                                                             | Supabase Auth project URL used by the backend to verify access tokens.                                                                             |
| `SUPABASE_PUBLISHABLE_KEY`             | unset                                                             | Public Supabase key used only for legacy shared-secret token verification. Never use a service-role key.                                           |
| `NEXT_PUBLIC_SUPABASE_URL`             | unset                                                             | Supabase Auth project URL used by the browser sign-in client.                                                                                      |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | unset                                                             | Public Supabase publishable key used by the browser sign-in client.                                                                                |

**PostgreSQL example:**

```bash
export DATABASE_URL="postgresql://user:pass@localhost:5432/pulse"
```

---

## Deployment

The repository includes Vercel Services routing for the Next.js frontend and FastAPI backend in one deployment. Set `DATABASE_URL` to the Neon PostgreSQL connection string in the Vercel project environment. Set `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` for sign-in; Supabase is used only for identity, not application data. Install dependencies from `backend/requirements.txt`. Keep the `.env.example` files as templates only; never commit credentials.

For local development, leave `DATABASE_URL` unset to use SQLite and run the backend and frontend separately. In production, the frontend uses same-origin `/api/*` and `/health` routes through `vercel.json`; set `NEXT_PUBLIC_API_URL` only when hosting the API on a separate domain.

```bash
npm ci
npm run build
```

Set `DATABASE_URL` to a managed PostgreSQL instance. SQLite works for a single-instance demo but is not suitable for multi-replica production.

> Configure Google as an OAuth provider in Supabase Auth. Add `https://<project-ref>.supabase.co/auth/v1/callback` to the Google OAuth client’s authorized redirect URIs, and allow the deployed `https://<domain>/login` URL in Supabase Auth’s redirect URL list. Store the Google OAuth client secret only in the Supabase dashboard. The backend accepts only verified Supabase access tokens and maps the server-controlled `app_metadata.role` claim (default: `pharmacist`). Never put a Supabase service-role key in the browser or repository.

---

## API reference

All routes are prefixed with `/api/v1` except `/health`.

<details>
<summary><strong>Show endpoints</strong></summary>

| Method  | Path                         | Purpose                                        |
| ------- | ---------------------------- | ---------------------------------------------- |
| `GET`   | `/facilities`                | Facility network                               |
| `GET`   | `/medicines`                 | Medicine catalogue                             |
| `GET`   | `/stock`                     | Stockcards                                     |
| `GET`   | `/batches`                   | Batch ledger                                   |
| `POST`  | `/events/ingest`             | Idempotent stock-event ingestion               |
| `GET`   | `/ledger/snapshot`           | Effective-date snapshot + AMC                  |
| `POST`  | `/integrity/run`             | Cycle-count risk + demand recovery             |
| `POST`  | `/forecaster/run`            | Multi-regime forecast with cache fallback      |
| `POST`  | `/optimizer/solve`           | 14-day whole-pack MILP plan                    |
| `GET`   | `/transfers`                 | Transfer proposals                             |
| `POST`  | `/transfers`                 | Create proposal                                |
| `POST`  | `/transfers/{id}/approve`    | Authorized approval                            |
| `POST`  | `/transfers/override-policy` | Dual-signoff policy override                   |
| `POST`  | `/transfers/{id}/backstop`   | Audited emergency backstop                     |
| `GET`   | `/alerts`                    | Tiered alerts                                  |
| `PATCH` | `/alerts/{id}/disposition`   | Record alert disposition                       |
| `GET`   | `/audit/logs`                | Immutable audit trail                          |
| `GET`   | `/credits`                   | Donor credit ledger                            |
| `POST`  | `/copilot/query`             | Schema-gated copilot                           |
| `GET`   | `/stream/updates`            | SSE live updates (`?once=true` for a snapshot) |
| `POST`  | `/simulation/chaos-30d`      | Paired 30-day replay                           |

</details>

```bash
curl -s -X POST http://localhost:8000/api/v1/optimizer/solve \
  -H "Content-Type: application/json" \
  -H "X-User-Id: user_admin_1" \
  -H "X-User-Role: admin" \
  -d '{}'
```

---

## Verification

```bash
# Backend
cd backend
python -m pytest -q
python -m ruff check app tests
python -m ruff format --check app tests

# Frontend
npm run lint
npm run typecheck
npm run format:check
npm run build
```

| Suite                          | Focus                                                                                                    |
| ------------------------------ | -------------------------------------------------------------------------------------------------------- |
| `test_ledger.py`               | idempotency, effective-date replay, AMC exclusions, seed idempotency, quantile ordering                  |
| `test_optimizer.py`            | routes, integer packs, cooldowns, anti-cannibalization, cold chain and licence gates, capacity, fallback |
| `test_integrity_forecaster.py` | demand recovery, cycle-count lanes, priors, timeout cache fallback                                       |
| `test_governance_copilot.py`   | single-user rejection, dual sign-off, reason-code gates, credits, confirmation, P90 backstop             |
| `test_shadow_replay.py`        | deterministic paired replay, invariants, artifacts                                                       |
| `test_hardening.py`            | schema completeness, startup hardening, compatibility                                                    |

### Benchmark — 30 days, seed 42

| Metric                     |                                          MILP policy | Naive baseline |
| -------------------------- | ---------------------------------------------------: | -------------: |
| Network service level      |                                           **99.48%** |         64.37% |
| Stockout days avoided      | **+79** (Vital 20 · Essential 34 · Non-essential 25) |              — |
| Whole-pack transfers       |                                                    7 |              0 |
| Expiry waste prevented     |                                              2 units |              — |
| Audit coverage             |                                     306 / 306 (100%) |              — |
| Unapproved policy breaches |                                                **0** |              — |

> The replay is a deterministic synthetic benchmark over the canonical seed — a prototype proof, not an operational guarantee.

---

## Demo script

1. **0:00 – 0:45 · Problem fit:** Open `/`. A has 5 units of X (~4 days) while B holds 100 near-expiry. Show the whole-pack FEFO proposal and open **WhyNotLog** on a skipped option.

2. **0:45 – 1:30 · Protection:** On `/transfers`, show donor buffer, cooldown, shelf-life, cold-chain and controlled-drug gates. Switch between Pharmacist and District Officer; force a single-user rejection, then complete a **two-person override**. Open Copilot and show `confirmed=True` plus snapshot stamping.

3. **1:30 – 2:15 · Quality:** On `/inventory`, show idempotent ingestion, backdated effective-date replay, AMC excluding zero-stock days, and the three cycle-count lanes. On `/forecasts`, show de-censored demand, ADI/CV² routing, P10–P99 bands and the fallback source.

4. **2:15 – 3:00 · Proof:** On `/simulation` as District Officer or Admin, run the 30-day replay: stockout days avoided by VEN tier, expiry waste prevented, 100% audit coverage and zero unapproved breaches.

---

## Project structure

```text
healthcare/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, safe startup hook, routers
│   │   ├── database.py          # engine/session, SQLite WAL, additive migrations
│   │   ├── models.py            # facilities, medicines, batches, ledger, governance
│   │   ├── schemas.py           # legacy CRUD / forecast schemas
│   │   ├── contracts.py         # strict canonical API contracts
│   │   ├── seed.py              # canonical network + failure injections
│   │   ├── optimizer.py         # 14-day whole-pack MILP
│   │   ├── forecaster.py        # multi-regime demand + FEFO waste
│   │   ├── integrity.py         # IRI routing + censored-demand recovery
│   │   ├── governance.py        # RBAC, approvals, credits, alerts, backstops
│   │   ├── pipeline.py          # SSE change envelopes + forecast orchestration
│   │   ├── shadow_eval.py       # paired 30-day replay + artifacts
│   │   └── api/                 # HTTP routers for every domain above
│   ├── tests/                   # pytest suite
│   ├── requirements.txt
│   ├── requirements-dev.txt     # Ruff and backend development dependencies
│   └── pyproject.toml           # pytest and Ruff configuration
├── docs/assets/banner.svg       # README banner
├── src/
│   ├── app/                     # Next.js routes: /, inventory, forecasts, transfers, governance, simulation
│   ├── components/              # dashboard modules + UI primitives
│   ├── hooks/                   # auth session and bounded network refresh hooks
│   └── lib/                     # typed API client, auth and network helpers
├── .editorconfig                # shared whitespace conventions
├── CONTRIBUTING.md              # development setup and quality gates
├── .github/workflows/ci.yml     # backend and frontend quality gates
├── scripts/                     # brief and README preview builders
├── LICENSE
└── README.md
```

---

## What makes it different

|                                     |                                                                                                                             |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| **Explainability is an output**     | WhyNotLog gives every rejected route, batch and SKU a stable reason and snapshot — not a silent omission.                   |
| **Safety is inside the solve**      | Donor buffers, cooldowns, shelf-life and policy gates are constraints; the fallback honours the same invariants.            |
| **Governance is in the data model** | Dual sign-off needs two distinct identities; approvals, credits and audit rows are append-only evidence.                    |
| **Built for dirty data**            | Idempotent ingestion, effective-date replay, censored-demand recovery and zero-stock-aware AMC.                             |
| **Failure is a designed path**      | Solver timeout → deterministic heuristic; forecast error → cache; backend down → offline queue; SSE loss → reconnect state. |
| **Claims are benchmarked**          | A paired, seed-controlled replay compares policy and naive baseline instead of asserting improvement.                       |

---

## Limitations & roadmap

- Local/demo RBAC uses simulated headers (`X-User-Id` / `X-User-Role`); production and Vercel reject them. Production verifies Supabase Auth JWTs. Application data stays in the configured PostgreSQL database.
- SQLite is the default demo store; PostgreSQL is supported but full Alembic migration history is not yet included.
- Chaos replay is a synthetic simulator, not a real-time digital twin.
- Forecasting is deterministic statistical modelling; scipy and LightGBM are optional and may need platform wheels.

**Next:** configure the production Google OAuth provider and account roles, Alembic migrations, vehicle routing and time windows, multi-depot procurement costs, and live DHIS2 / stockcard connectors.

---

## Contributing

Issues and focused pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup,
formatting, and validation instructions.

---

## License

MIT — see [`LICENSE`](LICENSE).

---

<div align="center">
  <sub><strong>Pulse</strong> — move the pack that saves the patient, before the batch expires.</sub>
</div>
