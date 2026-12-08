"""Build the judge-facing Pulse project brief PDF.

Run from the repository root:
    backend/.venv/bin/python scripts/build_brief.py
"""
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "photos and videos of site"
OUT = ROOT / "Pulse-Project-Brief.pdf"

FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_B = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_I = "/System/Library/Fonts/Supplemental/Arial Italic.ttf"

INK = (11, 18, 32)
MUTED = (90, 103, 122)
BLUE = (14, 165, 233)
GREEN = (16, 185, 129)
PAPER = (247, 249, 252)
DARK = (7, 11, 19)
WHITE = (255, 255, 255)
LINE = (219, 226, 235)

W = 210
MARGIN = 14
CONTENT_W = W - 2 * MARGIN


class Brief(FPDF):
    def footer(self):
        if self.page_no() == 1:
            return
        self.set_y(-12)
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.line(MARGIN, self.get_y(), W - MARGIN, self.get_y())
        self.set_y(-10)
        self.set_font("Arial", "", 7)
        self.set_text_color(*MUTED)
        self.cell(0, 5, "Pulse - Last-Mile Healthcare Supply Intelligence", align="L")
        self.set_y(-10)
        self.cell(0, 5, f"{self.page_no()}", align="R")


pdf = Brief(format="A4")
pdf.set_margins(MARGIN, 14, MARGIN)
pdf.set_auto_page_break(auto=True, margin=16)
pdf.add_font("Arial", "", FONT)
pdf.add_font("Arial", "B", FONT_B)
pdf.add_font("Arial", "I", FONT_I)


def new_page(dark: bool = False) -> None:
    pdf.add_page()
    pdf.set_fill_color(*(DARK if dark else PAPER))
    pdf.rect(0, 0, W, 297, "F")
    pdf.set_xy(MARGIN, 16)


def kicker(text: str, color=BLUE) -> None:
    pdf.set_font("Arial", "B", 8)
    pdf.set_text_color(*color)
    pdf.cell(0, 5, text.upper(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1)


def heading(text: str, size: float = 22) -> None:
    pdf.set_font("Arial", "B", size)
    pdf.set_text_color(*INK)
    pdf.multi_cell(CONTENT_W, size * 0.46, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)


def body(text: str, size: float = 9.6, color=INK, lh: float = 5.0) -> None:
    pdf.set_font("Arial", "", size)
    pdf.set_text_color(*color)
    pdf.multi_cell(CONTENT_W, lh, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1.2)


def bullet(items: list[str], size: float = 9.0, color=INK) -> None:
    pdf.set_font("Arial", "", size)
    pdf.set_text_color(*color)
    for item in items:
        pdf.set_x(MARGIN + 1)
        pdf.set_text_color(*BLUE)
        pdf.cell(4, 4.7, "-")
        pdf.set_text_color(*color)
        pdf.multi_cell(CONTENT_W - 5, 4.7, item, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(0.5)
    pdf.ln(1)


def subhead(text: str, color=INK, size: float = 11) -> None:
    pdf.ln(1)
    pdf.set_font("Arial", "B", size)
    pdf.set_text_color(*color)
    pdf.cell(0, 6, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(0.5)


def table(headers: list[str], rows: list[list[str]], widths: list[float], size: float = 8.6) -> None:
    pdf.set_font("Arial", "B", size)
    pdf.set_fill_color(*(235, 241, 248))
    pdf.set_text_color(*INK)
    for head, width in zip(headers, widths):
        pdf.cell(width, 7, head, border=0, fill=True)
    pdf.ln(7)
    pdf.set_font("Arial", "", size)
    for index, row in enumerate(rows):
        pdf.set_fill_color(*(WHITE if index % 2 == 0 else PAPER))
        pdf.set_text_color(*INK)
        for value, width in zip(row, widths):
            pdf.cell(width, 6.4, value, border=0, fill=True)
        pdf.ln(6.4)
    pdf.ln(2)


def callout(title: str, text: str, color=GREEN) -> None:
    y = pdf.get_y()
    pdf.set_fill_color(*(239, 250, 245))
    pdf.rect(MARGIN, y, CONTENT_W, 16, "F")
    pdf.set_fill_color(*color)
    pdf.rect(MARGIN, y, 1.6, 16, "F")
    pdf.set_xy(MARGIN + 4, y + 2)
    pdf.set_font("Arial", "B", 9)
    pdf.set_text_color(*color)
    pdf.cell(0, 4, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(MARGIN + 4)
    pdf.set_font("Arial", "", 8.4)
    pdf.set_text_color(*INK)
    pdf.multi_cell(CONTENT_W - 8, 4, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(y + 18)


def caption(text: str) -> None:
    pdf.set_font("Arial", "I", 7.4)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 4, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


# ---------------------------------------------------------------- 1 cover
new_page(dark=True)
pdf.set_fill_color(*BLUE)
pdf.rect(MARGIN, 22, 16, 1.2, "F")
pdf.set_xy(MARGIN, 27)
pdf.set_font("Arial", "B", 8)
pdf.set_text_color(*BLUE)
pdf.cell(0, 5, "PROJECT BRIEF  /  2026", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
pdf.ln(6)
pdf.set_font("Arial", "B", 44)
pdf.set_text_color(*WHITE)
pdf.cell(0, 20, "Pulse", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
pdf.set_font("Arial", "", 16)
pdf.set_text_color(190, 208, 227)
pdf.multi_cell(CONTENT_W, 8, "Last-mile healthcare supply intelligence &\nlateral redistribution", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
pdf.ln(4)
pdf.set_font("Arial", "", 10)
pdf.set_text_color(150, 168, 188)
pdf.multi_cell(CONTENT_W - 10, 5.2, "Predict stockouts, move surplus before it expires, and prove every decision with a constrained optimizer, enforceable governance, and a paired 30-day replay.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

chips = ["Next.js 15 + React 19", "FastAPI + SQLAlchemy", "PuLP / HiGHS MILP", "24 tests passing"]
x = MARGIN
pdf.set_y(112)
for chip in chips:
    pdf.set_font("Arial", "B", 7.6)
    width = pdf.get_string_width(chip) + 8
    pdf.set_fill_color(14, 23, 38)
    pdf.set_draw_color(45, 62, 82)
    pdf.rect(x, pdf.get_y(), width, 8, "DF", round_corners=True, corner_radius=2)
    pdf.set_text_color(190, 208, 227)
    pdf.set_xy(x + 4, pdf.get_y() + 1.8)
    pdf.cell(width - 8, 4.5, chip)
    x += width + 4

cover_w = 150
cover_x = (W - cover_w) / 2
pdf.image(str(MEDIA / "01-command-overview.jpg"), x=cover_x, y=128, w=cover_w)
pdf.set_y(270)
pdf.set_font("Arial", "I", 7.6)
pdf.set_text_color(120, 137, 157)
pdf.cell(0, 4, "Live command overview - canonical three-facility, three-medicine network", align="C")
pdf.set_y(277)
pdf.set_font("Arial", "", 7.2)
pdf.set_text_color(90, 106, 124)
pdf.cell(0, 4, "FastAPI  |  Next.js 15  |  SQLite / PostgreSQL  |  SSE  |  MILP", align="C")

# ---------------------------------------------------------------- 2 problem
new_page()
kicker("01 - The problem and the product")
heading("Stock does not fail because data is missing.\nIt fails because data is late, dirty and siloed.")
body("One facility runs out of a vital medicine while another 40 km away holds the same batch until it expires. Stockouts censor demand, so the next forecast under-buys. Offline events arrive out of order. Approvals live in chat. Pulse closes the loop from ledger to forecast to allocation to signed evidence.")
subhead("What Pulse does")
bullet([
    "Ingests an event-sourced stock ledger with idempotent keys and effective-date replay.",
    "Recovers true demand from stockout-censored and rationed history, then forecasts 14 days with P10-P99 bands.",
    "Solves a batch-aware, whole-pack FEFO plan under donor-safety, expiry, cold-chain, licence and route constraints.",
    "Explains every excluded option with a typed WhyNotLog reason and snapshot.",
    "Enforces RBAC, two-person policy overrides, donor credits and an append-only audit trail.",
    "Proves the policy with a paired 30-day replay against a naive reorder baseline.",
])
subhead("The canonical demo network")
table(
    ["Facility", "Tier", "Medicine X", "Medicine Y", "Medicine Z"],
    [
        ["A  Central Depot", "Region HQ", "5 units - 4 d - Critical", "80 - surplus", "20 - normal"],
        ["B  District Hospital", "District", "100 - near-expiry", "10 - 2 d - Critical", "15 - low"],
        ["C  Community CHC", "Rural", "20 - normal", "15 - 3 d - Critical", "120 - surplus"],
    ],
    [42, 22, 42, 38, 38],
    8.2,
)
body("The optimizer responds with whole packs, for example B -> A 24 units (2 packs) of X and C -> B 36 units (3 packs) of Z, while refusing unsafe moves with reasons such as cold_chain_route, controlled_license, donor_hysteresis and anti_cannibalization.")
callout("THE CORE IDEA", "The plan is not just a quantity. Every recommendation, refusal and approval carries a reason, a constraint, a snapshot and an accountable actor.")

pdf.set_y(178)
pillars = [
    ("PREDICT", "See cover by facility and SKU, then forecast 14 days from de-censored demand."),
    ("PROTECT", "Move whole packs FEFO under donor-safety, expiry, cold-chain and licence gates."),
    ("PROVE", "Explain every refusal, require dual sign-off, and keep an append-only audit trail."),
    ("BENCHMARK", "Run the paired 30-day replay to show the policy beating a naive baseline."),
]
gap = 4
card_w = (CONTENT_W - 3 * gap) / 4
x = MARGIN
y = pdf.get_y()
for index, (label, text) in enumerate(pillars, 1):
    pdf.set_fill_color(*WHITE)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.25)
    pdf.rect(x, y, card_w, 34, "DF", round_corners=True, corner_radius=2)
    pdf.set_xy(x + 4, y + 3)
    pdf.set_font("Arial", "B", 7.2)
    pdf.set_text_color(*BLUE)
    pdf.cell(0, 4, f"0{index}  {label}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(x + 4)
    pdf.set_font("Arial", "", 7.4)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(card_w - 8, 3.6, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    x += card_w + gap
pdf.set_y(y + 38)

# ---------------------------------------------------------------- 3 how it works
new_page()
kicker("02 - How it works")
heading("One request lifecycle, six deterministic stages")
steps = [
    ("1. Ingest", "Events arrive with a unique event_key. Duplicate retries, including concurrent races, are ignored at the database boundary."),
    ("2. Reconcile", "Events replay by effective_date, so backdated offline sync lands in the correct chronological position. AMC uses 90 days and removes zero-stock days."),
    ("3. Recover", "Tobit-style recovery for continuous demand and truncated-Poisson EM for intermittent demand restore what stockouts hid. Outbreak dates are anchored."),
    ("4. Forecast", "ADI / CV-squared routing selects smooth, Croston or TSB behaviour. Sparse history uses district priors. Output is P10 <= P50 <= P90 <= P99."),
    ("5. Optimize", "A 14-day MILP chooses whole packs, batches and routes under donor safety, FEFO, cooldown, shelf-life, cold-chain, licence and capacity gates."),
    ("6. Govern", "Approval moves stock and batches atomically; dual sign-off, credits, alerts and audit rows persist. SSE pushes cursor-based updates."),
]
for title, text in steps:
    pdf.set_font("Arial", "B", 9.2)
    pdf.set_text_color(*BLUE)
    pdf.cell(25, 5, title)
    pdf.set_font("Arial", "", 8.9)
    pdf.set_text_color(*INK)
    pdf.multi_cell(CONTENT_W - 25, 4.7, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1.2)

pdf.ln(1)
subhead("System flow")
boxes = ["Ingest", "Ledger\n+ AMC", "Forecast", "MILP", "Govern", "UI / SSE"]
box_w = 26
gap = 4.4
x = MARGIN
y = pdf.get_y()
for index, label in enumerate(boxes):
    pdf.set_fill_color(*(14, 23, 38))
    pdf.rect(x, y, box_w, 13, "F", round_corners=True, corner_radius=2)
    pdf.set_font("Arial", "B", 7.2)
    pdf.set_text_color(*WHITE)
    for offset, line in enumerate(label.split("\n")):
        pdf.set_xy(x, y + 4 + offset * 3.4)
        pdf.cell(box_w, 3.4, line, align="C")
    if index < len(boxes) - 1:
        pdf.set_draw_color(*BLUE)
        pdf.set_line_width(0.6)
        pdf.line(x + box_w, y + 6.5, x + box_w + gap, y + 6.5)
    x += box_w + gap
pdf.set_y(y + 18)

img_w = 140
img_x = (W - img_w) / 2
img_y = pdf.get_y()
pdf.image(str(MEDIA / "02-transfer-workspace.jpg"), x=img_x, y=img_y, w=img_w)
pdf.set_y(img_y + img_w / 1.087 + 2)
pdf.set_x(img_x)
pdf.set_font("Arial", "I", 7.4)
pdf.set_text_color(*MUTED)
pdf.cell(img_w, 4, "Whole-pack proposals with batch, transit and status", align="C")

# ---------------------------------------------------------------- 4 technical
new_page()
kicker("03 - Technical details")
heading("Hard constraints, not post-hoc filters")
subhead("Optimization (PuLP + HiGHS)")
bullet([
    "14-day horizon, integer wholesale packs, objective combining VEN-weighted shortage, route cost and procurement.",
    "Donor reserve: 1.25 x seven-day demand retained across all outgoing batches and routes.",
    "Eligibility: 5-day receipt cooldown, >= 5 shelf-life days after transit, FEFO expiry, near-expiry anti-cannibalization.",
    "Capability: cold-chain route and recipient, controlled-medicine licence, route unit/volume caps, multi-SKU bundling.",
    "5-second HiGHS cap. Timeout, error or non-optimal result falls back to a deterministic planner with identical invariants.",
    "Every excluded candidate gets a WhyNotLog entry with reason code, constraint, explanation and snapshot.",
], size=8.8)

subhead("Forecasting and integrity")
bullet([
    "ADI / CV-squared regime selection: smooth, Croston or TSB; sparse series use district priors.",
    "Censored-demand recovery removes stockout bias; rationed and zero-stock flags stay distinct.",
    "Surveillance outbreaks anchored with reporting lag; 14-day FEFO waste simulation.",
    "IRI = physical - system, routed to Count Now / Quick Verify / Auto-Adjust with idempotent adjustment keys.",
    "ATC substitute stock is netted before calculating net shortage.",
], size=8.8)

subhead("Governance and reliability")
bullet([
    "Roles: pharmacist, district officer, admin. Supabase JWTs are verified server-side; simulated headers are local/demo-only.",
    "Policy override requires two distinct authorized users and a matching reason code.",
    "Audit, approvals, credits and backstops are append-only at the ORM layer.",
    "Donor credit: INR 10/unit, INR 1,000,000 network cap, INR 300,000 Central Depot cap.",
    "Forecast timeout serves cache first, then deterministic AMC fallback. Solver timeout serves the heuristic.",
    "SSE cursors on audit and stock-event IDs with keepalive; the frontend queues offline scans in localStorage.",
], size=8.8)

pdf.ln(2)
subhead("Evidence in the product")
half = (CONTENT_W - 6) / 2
img_y = pdf.get_y() + 1
pdf.image(str(MEDIA / "03-inventory-ledger.jpg"), x=MARGIN, y=img_y, w=half)
pdf.image(str(MEDIA / "04-demand-forecasts.jpg"), x=MARGIN + half + 6, y=img_y, w=half)
pdf.set_y(img_y + half / 1.087 + 2)
pdf.set_font("Arial", "I", 7.4)
pdf.set_text_color(*MUTED)
pdf.set_x(MARGIN)
pdf.cell(half, 4, "Inventory ledger with integrity lanes and offline queue")
pdf.set_x(MARGIN + half + 6)
pdf.cell(half, 4, "De-censored demand with ordered P10-P99 bands")
pdf.set_y(img_y + half / 1.087 + 8)

# ---------------------------------------------------------------- 5 differentiation
new_page()
kicker("04 - Differentiation")
heading("Why this is different")
differentiators = [
    ("Explainability is an output", "WhyNotLog gives every rejected route, batch and SKU a stable reason and snapshot - not a silent omission."),
    ("Safety is inside the solve", "Donor buffers, cooldowns, shelf-life and policy gates are constraints; the fallback honours the same invariants."),
    ("Governance is in the data model", "Dual sign-off needs two distinct identities; approvals, credits and audit rows are append-only evidence."),
    ("Designed for dirty data", "Idempotent ingestion, effective-date replay, censored-demand recovery and zero-stock-aware AMC."),
    ("Failure is a designed path", "Solver timeout, forecast error, backend loss and SSE drop each have an explicit degraded mode."),
    ("Claims are benchmarked", "A paired, seed-controlled replay compares policy against a naive baseline instead of asserting improvement."),
]
for index, (title, text) in enumerate(differentiators, 1):
    pdf.set_font("Arial", "B", 9.4)
    pdf.set_text_color(*BLUE)
    pdf.cell(7, 5, f"{index:02d}")
    pdf.set_text_color(*INK)
    pdf.cell(0, 5, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(MARGIN + 7)
    pdf.set_font("Arial", "", 8.7)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(CONTENT_W - 7, 4.5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(0.9)

pdf.ln(1)
subhead("30-day paired replay - seed 42")
table(
    ["Metric", "MILP policy", "Naive baseline"],
    [
        ["Network service level", "99.48%", "64.37%"],
        ["Stockout days avoided", "+79  (Vital 20 / Essential 34 / Non-essential 25)", "-"],
        ["Whole-pack transfers", "7", "0"],
        ["Expiry waste prevented", "2 units", "-"],
        ["Audit coverage", "306 / 306  (100%)", "-"],
        ["Unapproved policy breaches", "0", "-"],
    ],
    [66, 72, 44],
    8.3,
)
thumb_w = 56
thumb_y = pdf.get_y() + 1
pdf.image(str(MEDIA / "03-inventory-ledger.jpg"), x=MARGIN, y=thumb_y, w=thumb_w)
pdf.image(str(MEDIA / "04-demand-forecasts.jpg"), x=MARGIN + thumb_w + 6, y=thumb_y, w=thumb_w)
pdf.image(str(MEDIA / "05-governance-audit.jpg"), x=MARGIN + 2 * (thumb_w + 6), y=thumb_y, w=thumb_w)
pdf.set_y(thumb_y + thumb_w / 1.087 + 1)
caption("Inventory ledger  |  demand forecasts  |  governance and audit")

# ---------------------------------------------------------------- 6 proof
new_page()
kicker("05 - Benchmark proof")
heading("The policy holds while the baseline collapses")
body("A deterministic 30-day replay feeds the same daily demand sequence and random seed to the MILP policy and a zero-stock reorder baseline. It injects outbreak demand, ghost stock, rationing, 48-hour offline sync, near-expiry lots and a forced forecaster timeout. The replay never changes live stock and verifies whole-pack, donor-floor, route-capacity and shelf-life invariants.")
img_w = CONTENT_W
img_y = pdf.get_y() + 1
pdf.image(str(MEDIA / "06-resilience-replay.jpg"), x=MARGIN, y=img_y, w=img_w)
pdf.set_y(img_y + img_w / 1.087 + 2)
caption("Policy service level stays near 100%; the naive baseline oscillates with disruptions. Seed 42, 08 Dec 2026 - 06 Jan 2027.")
pdf.ln(2)
callout("MEASURED OUTCOME", "+79 stockout days avoided (Vital 20 / Essential 34 / Non-essential 25)  |  7 whole-pack transfers  |  2 units of expiry waste prevented  |  306/306 audited events  |  0 unapproved policy breaches.")

# ---------------------------------------------------------------- 7 demo
new_page()
kicker("06 - Demo and verification")
heading("A three-minute judge walkthrough")
timeline = [
    ("0:00 - 0:45", "Problem fit", "Open Command overview. Show A with 5 units of X (~4 days) while B holds 100 near-expiry. Open a proposal and a WhyNotLog refusal."),
    ("0:45 - 1:30", "Protection", "Show donor buffer, cooldown, cold-chain and licence gates. Reject a single-user override, then complete two distinct sign-offs. Show Copilot confirmed=True."),
    ("1:30 - 2:15", "Quality", "Show idempotent ingestion, backdated replay, zero-stock-aware AMC, cycle-count lanes, de-censored demand and forecast fallback."),
    ("2:15 - 3:00", "Proof", "Run the 30-day replay as District Officer: +79 stockout days avoided, 7 whole-pack transfers, 2 units of waste prevented, 0 unapproved breaches."),
]
for time, title, text in timeline:
    pdf.set_font("Arial", "B", 8.3)
    pdf.set_text_color(*BLUE)
    pdf.cell(24, 5, time)
    pdf.set_font("Arial", "B", 9.0)
    pdf.set_text_color(*INK)
    pdf.cell(0, 5, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(MARGIN + 24)
    pdf.set_font("Arial", "", 8.7)
    pdf.multi_cell(CONTENT_W - 24, 4.6, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(0.9)

pdf.ln(1)
subhead("Stack")
table(
    ["Layer", "Choice"],
    [
        ["Frontend", "Next.js 15 App Router, React 19, TypeScript 5.7, Tailwind CSS 4"],
        ["UI", "Radix primitives, shadcn-style local primitives, Lucide, Recharts"],
        ["Backend", "FastAPI 0.115, Pydantic v2, SQLAlchemy 2.0, Uvicorn"],
        ["Optimization", "PuLP 3.3 + HiGHS native solver (5s cap, deterministic fallback)"],
        ["Data", "SQLite WAL by default; PostgreSQL via DATABASE_URL"],
        ["Realtime / tests", "Server-Sent Events; pytest + httpx (40 tests)"],
    ],
    [40, 142],
    8.1,
)

subhead("Verification commands")
pdf.set_fill_color(*(14, 23, 38))
code_y = pdf.get_y()
pdf.rect(MARGIN, code_y, CONTENT_W, 24, "F", round_corners=True, corner_radius=2)
pdf.set_xy(MARGIN + 4, code_y + 3)
pdf.set_font("Courier", "", 7.8)
pdf.set_text_color(190, 208, 227)
for line in [
    "cd backend && .venv/bin/python -m pytest -q     # 44 passed",
    "npx tsc --noEmit && npm run build              # clean",
    "curl -s localhost:8000/health                   # {\"status\":\"ok\"}",
]:
    pdf.cell(0, 5.6, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(MARGIN + 4)

pdf.set_y(code_y + 29)
subhead("Known limits and next steps")
body("Production sign-in uses Supabase Auth (Google OAuth and email/password); Neon remains the application database. The project URL and publishable key must be configured for deployment, and Google OAuth credentials must be stored in Supabase. SQLite is the default development store; PostgreSQL is supported without a full Alembic history. Forecasting is deterministic statistics, not a trained ML service. The replay is synthetic. Next: account provisioning, migrations, vehicle routing and time windows, multi-depot procurement costs, and DHIS2 connectors.", size=8.7)

pdf.ln(3)
box_y = pdf.get_y()
pdf.set_fill_color(*(239, 250, 245))
pdf.rect(MARGIN, box_y, CONTENT_W, 18, "F")
pdf.set_fill_color(*GREEN)
pdf.rect(MARGIN, box_y, 1.6, 18, "F")
pdf.set_xy(MARGIN + 4, box_y + 3)
pdf.set_font("Arial", "B", 10)
pdf.set_text_color(*GREEN)
pdf.cell(0, 5, "Pulse - move the pack that saves the patient, before the batch expires.")
pdf.set_xy(MARGIN + 4, box_y + 10)
pdf.set_font("Arial", "", 8)
pdf.set_text_color(*MUTED)
pdf.cell(0, 4, "Full-stack prototype  |  FastAPI  |  Next.js  |  MILP  |  SSE  |  24 tests")

pdf.output(str(OUT))
print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
