"use client";
import { useState } from "react";
import {
  AlertTriangle,
  ArrowLeftRight,
  Download,
  FlaskConical,
  HeartPulse,
  Settings2,
  ShieldCheck,
  Timer,
  Zap,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, Metric } from "@/components/ui/primitives";
import { api, type ApiUser, type ChaosReplayResult } from "@/lib/api";
import { DEFAULT_REPLAY_SEED, isAuthorizedApprover } from "@/lib/constants";

export function Simulation({
  notify,
  user,
  backendOnline,
}: {
  notify: (s: string) => void;
  user: ApiUser;
  backendOnline: boolean;
}) {
  const [running, setRunning] = useState(false);
  const [scenario, setScenario] = useState<
    "monsoon" | "supplier_delay" | "demand_surge" | "cold_chain_loss"
  >("monsoon");
  const [routeReduction, setRouteReduction] = useState(35);
  const [demandSurge, setDemandSurge] = useState(20);
  const [report, setReport] = useState<ChaosReplayResult | null>(null);
  const [error, setError] = useState("");
  const authorized = isAuthorizedApprover(user.role);
  const runReplay = async () => {
    if (!backendOnline || !authorized) return;
    setRunning(true);
    setError("");
    try {
      const result = await api.chaosReplay(
        {
          seed: DEFAULT_REPLAY_SEED,
          scenario,
          route_capacity_reduction: routeReduction,
          demand_surge_percent: demandSurge,
        },
        user,
      );
      setReport(result);
      notify(
        `30-day replay ${result.run_id.slice(0, 8)} completed; timeout fallback was ${result.forecast.timeout_fallback_used ? "served" : "not needed"}.`,
      );
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Chaos replay failed.";
      setError(message);
      notify(message);
    } finally {
      setRunning(false);
    }
  };
  const download = (kind: "json" | "markdown") => {
    if (!report) return;
    const contents = kind === "json" ? JSON.stringify(report, null, 2) : report.markdown_report;
    const blob = new Blob([contents], {
      type: kind === "json" ? "application/json" : "text/markdown",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `chaos-30d-${report.run_id}.${kind === "json" ? "json" : "md"}`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  const avoided = report
    ? Object.values(report.benchmark.stockout_days_avoided_by_ven).reduce(
        (sum, count) => sum + count,
        0,
      )
    : null;
  const policyTransfers = report?.benchmark.policy.whole_pack_transfers;
  const benchmarkChart = report
    ? report.benchmark.policy.service_level_by_day.map((value, index) => ({
        day: String(index + 1).padStart(2, "0"),
        high: value,
        x: report.benchmark.naive.service_level_by_day[index] ?? 0,
      }))
    : [];
  return (
    <>
      <div className="simulation-banner slide-up">
        <div className="simulation-symbol">
          <FlaskConical size={20} />
        </div>
        <div>
          <Badge tone="blue">SILENT SHADOW MODE</Badge>
          <h3>Decisions are simulated, never dispatched</h3>
          <p>
            Run the seeded 30-day replay against a zero-stock reorder baseline. The simulation uses
            a shared seed and never changes stock ledger balances.
          </p>
        </div>
        <Button disabled={running || !backendOnline || !authorized} onClick={runReplay}>
          <Zap size={15} />
          {running ? "Replaying…" : "Run 30-day replay"}
        </Button>
      </div>
      <div className="metric-grid slide-up">
        <Metric
          label="Stockout days avoided"
          value={avoided === null ? "—" : `${avoided >= 0 ? "+" : ""}${avoided}`}
          detail={report ? "Policy minus naive, all VEN tiers" : "Run replay for measured result"}
          icon={<ShieldCheck size={17} />}
          tone="green"
        />
        <Metric
          label="Whole-pack transfers"
          value={policyTransfers === undefined ? "—" : String(policyTransfers)}
          detail={report ? "Policy replay dispatches" : "No live transfers are made"}
          icon={<ArrowLeftRight size={17} />}
          tone="blue"
        />
        <Metric
          label="Expiry waste prevented"
          value={report ? `${report.expiry_waste_prevented_units} units` : "—"}
          detail={report ? "FEFO policy vs. naive baseline" : "Run replay for measured result"}
          icon={<Timer size={17} />}
          tone="green"
        />
        <Metric
          label="Unapproved policy breaches"
          value={report ? String(report.policy_breaches.unapproved) : "—"}
          detail={report ? "Replay gate result" : "Expected to remain zero"}
          icon={<HeartPulse size={17} />}
          tone="green"
        />
      </div>
      <div className="simulation-grid">
        <Card className="simulation-chart-card slide-up">
          <div className="card-topline">
            <div>
              <div className="eyebrow">BENCHMARK · 30 DAYS</div>
              <h3>Network service level</h3>
            </div>
            <div className="chart-legend">
              <span>
                <i className="legend-dot blue" />
                MILP policy
              </span>
              <span>
                <i className="legend-dot red" />
                Naive baseline
              </span>
            </div>
          </div>
          <p className="card-subtitle">
            The paired replay compares the same daily demand sequence and random seed.
          </p>
          <div className="recharts-wrap">
            <ResponsiveContainer width="100%" height={286}>
              <LineChart
                data={benchmarkChart}
                margin={{ top: 16, right: 12, left: -14, bottom: 0 }}
              >
                <CartesianGrid stroke="#ffffff0d" vertical={false} />
                <XAxis
                  dataKey="day"
                  stroke="#5f6d80"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11 }}
                />
                <YAxis
                  domain={[60, 100]}
                  stroke="#5f6d80"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11 }}
                />
                <Tooltip
                  contentStyle={{
                    background: "#101a29",
                    border: "1px solid #28364a",
                    borderRadius: 10,
                    color: "#e5edf6",
                    fontSize: 12,
                  }}
                />
                <Line
                  dataKey="high"
                  name="MILP policy"
                  type="monotone"
                  stroke="#38bdf8"
                  strokeWidth={2.3}
                  dot={false}
                />
                <Line
                  dataKey="x"
                  name="Naive baseline"
                  type="monotone"
                  stroke="#fb7185"
                  strokeWidth={1.8}
                  strokeDasharray="4 5"
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
          {report && (
            <div className="replay-summary">
              <span>
                Replay <code>{report.run_id.slice(0, 12)}</code>
              </span>
              <span>
                Period{" "}
                <code>
                  {report.period.start} — {report.period.end}
                </code>
              </span>
              <span>
                Forecast fallback <b>{report.forecast.fallback_source}</b>
              </span>
            </div>
          )}
        </Card>
        <Card className="scenario-card slide-up delay-100">
          <div className="card-topline">
            <div>
              <div className="eyebrow">DISRUPTION SCENARIOS</div>
              <h3>What-if controls</h3>
            </div>
            <Settings2 size={17} className="muted-icon" />
          </div>
          <label className="field-label">
            Scenario
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value as typeof scenario)}
            >
              <option value="monsoon">Monsoon route disruption</option>
              <option value="supplier_delay">Supplier delay · 14 days</option>
              <option value="demand_surge">Demand surge</option>
              <option value="cold_chain_loss">Cold-chain capacity loss</option>
            </select>
          </label>
          <div className="scenario-control">
            <div>
              <span>Route capacity reduction</span>
              <b className="mono">{routeReduction}%</b>
            </div>
            <input
              aria-label="Route capacity reduction"
              type="range"
              value={routeReduction}
              onChange={(e) => setRouteReduction(Number(e.target.value))}
              min="0"
              max="80"
            />
          </div>
          <div className="scenario-control">
            <div>
              <span>Demand surge</span>
              <b className="mono">{demandSurge}%</b>
            </div>
            <input
              aria-label="Demand surge"
              type="range"
              value={demandSurge}
              onChange={(e) => setDemandSurge(Number(e.target.value))}
              min="0"
              max="100"
            />
          </div>
          <div className="scenario-callout">
            <AlertTriangle size={15} />
            <span>
              One seed is shared by policy and baseline; route and demand sliders are applied to
              this replay.
            </span>
          </div>
          {!authorized && (
            <small className="warning-text">
              Choose a District Officer or Admin role to run a replay.
            </small>
          )}
          {!backendOnline && (
            <small className="warning-text">Connect the backend to run the benchmark.</small>
          )}
          {error && (
            <p className="error-message" role="alert">
              {error}
            </p>
          )}
          <Button
            variant="outline"
            className="full-button"
            disabled={running || !backendOnline || !authorized}
            onClick={runReplay}
          >
            <FlaskConical size={14} />
            {running ? "Running benchmark…" : "Run seeded what-if replay"}
          </Button>
          {report && (
            <div className="replay-downloads">
              <Button variant="ghost" size="sm" onClick={() => download("json")}>
                <Download size={14} /> JSON report
              </Button>
              <Button variant="ghost" size="sm" onClick={() => download("markdown")}>
                <Download size={14} /> Markdown report
              </Button>
            </div>
          )}
        </Card>
      </div>
      {report && (
        <Card className="replay-report slide-up">
          <div className="card-topline">
            <div>
              <div className="eyebrow">REPRODUCIBLE BENCHMARK · SEED {report.seed}</div>
              <h3>30-day chaos replay results</h3>
            </div>
            <Badge tone={report.policy_breaches.unapproved === 0 ? "green" : "red"}>
              {report.policy_breaches.unapproved} unapproved breaches
            </Badge>
          </div>
          <div className="replay-summary">
            <span>
              Audit completeness <b>{report.audit_log_completeness.percent}%</b>
            </span>
            <span>
              Expiry waste prevented <b>{report.expiry_waste_prevented_units} units</b>
            </span>
            <span>
              Alerts generated{" "}
              <b>
                {Object.values(report.alert_disposition_funnel).reduce(
                  (sum, entry) => sum + entry.generated,
                  0,
                )}
              </b>
            </span>
          </div>
          <div className="ven-results">
            {(["V", "E", "N"] as const).map((tier) => (
              <div key={tier}>
                <span>{tier === "V" ? "Vital" : tier === "E" ? "Essential" : "Non-essential"}</span>
                <b className="mono">
                  {report.benchmark.stockout_days_avoided_by_ven[tier] ?? 0} days avoided
                </b>
              </div>
            ))}
          </div>
        </Card>
      )}
    </>
  );
}
