"use client";
import { useState } from "react";
import { Activity, Gauge, Timer, Truck, Zap } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, Metric } from "@/components/ui/primitives";
import { api, type ApiUser, type ForecasterResult } from "@/lib/api";
import { FORECAST_EXPIRY_WINDOW_DAYS } from "@/lib/constants";
import type { NetworkData } from "@/lib/network";

export function Forecasts({
  notify,
  user,
  data,
}: {
  notify: (s: string) => void;
  user: ApiUser;
  data: NetworkData;
}) {
  const [range, setRange] = useState("14 days");
  const [forecast, setForecast] = useState<ForecasterResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const chartData =
    forecast?.series[0]?.points.map((point, index) => {
      const all = forecast.series.map((series) => series.points[index]).filter(Boolean);
      return {
        day: point.period.slice(5),
        low: all.reduce((sum, row) => sum + row.p10, 0),
        p50: all.reduce((sum, row) => sum + row.p50, 0),
        high: all.reduce((sum, row) => sum + row.p99, 0),
      };
    }) ?? [];
  const runForecast = async () => {
    setLoading(true);
    setError("");
    try {
      const result = await api.forecasterRun({ horizon_days: Number.parseInt(range, 10) }, user);
      setForecast(result);
      notify(`Forecast loaded from /api/v1/forecaster/run (${result.fallback_source}).`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Forecast request failed.";
      setError(message);
    } finally {
      setLoading(false);
    }
  };
  const regimes = forecast?.series ?? [];
  const expiryWaste = regimes.reduce((sum, row) => sum + row.fefo_waste_units_14d, 0);
  return (
    <>
      <div className="metric-grid slide-up">
        <Metric
          label="Forecast series"
          value={forecast ? String(forecast.series.length) : "—"}
          detail={forecast ? `${forecast.horizon_days}-day horizon` : "Run a live forecast"}
          icon={<Gauge size={17} />}
          tone="green"
        />
        <Metric
          label="Demand regimes"
          value={forecast ? String(new Set(regimes.map((r) => r.model)).size) : "—"}
          detail="ADI / CV² classifier"
          icon={<Activity size={17} />}
          tone="blue"
        />
        <Metric
          label="14-day expiry exposure"
          value={forecast ? `${expiryWaste} units` : "—"}
          detail={forecast ? "FEFO waste estimate" : "Run a live forecast"}
          icon={<Timer size={17} />}
          tone="amber"
        />
        <Metric
          label="Near-expiry batches"
          value={String(
            data.batches.filter(
              (b) =>
                !b.is_expired &&
                (new Date(b.expiry_date).getTime() - Date.now()) / 86400000 <
                  FORECAST_EXPIRY_WINDOW_DAYS,
            ).length,
          )}
          detail="From live batch ledger"
          icon={<Truck size={17} />}
          tone="blue"
        />
      </div>
      <Card className="forecast-card slide-up">
        <div className="chart-header">
          <div>
            <div className="eyebrow">NETWORK DEMAND</div>
            <h3>{range} demand forecast</h3>
            <p className="card-subtitle">
              Units per day · P10–P99 interval
              {forecast
                ? ` · ${forecast.fallback_used ? `fallback: ${forecast.fallback_source}` : "live model"} · refreshed ${new Date(forecast.generated_at).toLocaleTimeString()}`
                : " · no live result loaded"}
            </p>
          </div>
          <div className="chart-controls">
            <div className="segmented">
              {["14 days", "30 days", "90 days"].map((value) => (
                <button
                  className={range === value ? "selected" : ""}
                  key={value}
                  onClick={() => setRange(value)}
                >
                  {value}
                </button>
              ))}
            </div>
            <Button onClick={runForecast} disabled={loading}>
              <Zap size={14} />
              {loading ? "Running…" : "Run forecast"}
            </Button>
          </div>
        </div>
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        <div className="forecast-legend">
          <span>
            <i className="legend-dot blue" />
            P50 median
          </span>
          <span>
            <i className="legend-band" />
            P10–P99 confidence interval
          </span>
        </div>
        <div className="recharts-wrap">
          {chartData.length ? (
            <ResponsiveContainer width="100%" height={300}>
              <ComposedChart data={chartData} margin={{ top: 16, right: 16, left: -14, bottom: 0 }}>
                <defs>
                  <linearGradient id="confidence" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#38bdf8" stopOpacity={0.15} />
                    <stop offset="100%" stopColor="#38bdf8" stopOpacity={0.015} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#ffffff0d" vertical={false} />
                <XAxis
                  dataKey="day"
                  stroke="#5f6d80"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11 }}
                />
                <YAxis stroke="#5f6d80" tickLine={false} axisLine={false} tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    background: "#101a29",
                    border: "1px solid #28364a",
                    borderRadius: 10,
                    color: "#e5edf6",
                    fontSize: 12,
                  }}
                />
                <Area dataKey="high" type="monotone" stroke="none" fill="url(#confidence)" />
                <Area dataKey="low" type="monotone" stroke="none" fill="#080d16" />
                <Line
                  dataKey="p50"
                  name="P50"
                  type="monotone"
                  stroke="#38bdf8"
                  strokeWidth={2.5}
                  dot={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty-state">
              Run the forecaster to load live quantiles. No sample curve is substituted.
            </div>
          )}
        </div>
        <div className="forecast-footer">
          <span>
            Canonical forecast endpoint <code>/api/v1/forecaster/run</code>
          </span>
          <span>
            {forecast
              ? `${forecast.series.length} series · ${forecast.fallback_source}`
              : "Waiting for request"}
          </span>
        </div>
      </Card>
      <div className="forecast-lower">
        <Card className="regime-card slide-up delay-100">
          <div className="card-topline">
            <div>
              <div className="eyebrow">DEMAND CLASSIFICATION</div>
              <h3>SKU regime map</h3>
            </div>
          </div>
          <div className="regime-table">
            <div className="regime-row regime-head">
              <span>MEDICINE / FACILITY</span>
              <span>ADI</span>
              <span>CV²</span>
              <span>MODEL</span>
              <span>HISTORY</span>
            </div>
            {regimes.map((row) => (
              <div className="regime-row" key={`${row.facility_id}-${row.medicine_id}`}>
                <strong>
                  {row.medicine_code} · {row.facility_code}
                </strong>
                <span className="mono">{row.adi.toFixed(2)}</span>
                <span className="mono">{row.cv2.toFixed(2)}</span>
                <Badge
                  tone={
                    row.model.includes("intermittent")
                      ? "amber"
                      : row.model === "district_prior"
                        ? "blue"
                        : "green"
                  }
                >
                  {row.model.replaceAll("_", " ")}
                </Badge>
                <span>{row.history_days} d</span>
              </div>
            ))}
            {regimes.length === 0 && (
              <div className="empty-state">Run a forecast to populate regimes.</div>
            )}
          </div>
        </Card>
        <Card className="expiry-risk-card slide-up delay-150">
          <div className="card-topline">
            <div>
              <div className="eyebrow">FEFO RISK · NEXT 14 DAYS</div>
              <h3>Expiry exposure</h3>
            </div>
            <Badge tone="amber">{data.batches.length} batches</Badge>
          </div>
          <div className="risk-total">
            <strong className="mono">{forecast ? `${expiryWaste} units` : "—"}</strong>
            <span>forecast at-risk units</span>
          </div>
          <div className="risk-meter">
            <i style={{ width: `${forecast ? Math.min(100, expiryWaste) : 0}%` }} />
          </div>
          <div className="risk-caption">
            <span>{data.batches.length} batch records</span>
            <span>FEFO estimate from model</span>
          </div>
        </Card>
      </div>
    </>
  );
}
