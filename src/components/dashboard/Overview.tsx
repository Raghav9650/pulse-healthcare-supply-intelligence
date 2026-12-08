import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  Check,
  Factory,
  Gauge,
  HeartPulse,
  LifeBuoy,
  MoreHorizontal,
  Package,
  ShieldCheck,
  Timer,
} from "lucide-react";
import { Badge, Button, Card, Metric } from "@/components/ui/primitives";
import type { TransferProposal } from "@/lib/api";
import { COVER_THRESHOLDS, DEFAULT_COVER_WINDOW, facilityRiskLabel } from "@/lib/constants";
import { buildStockViews, type NetworkData } from "@/lib/network";

type OverviewProps = {
  data: NetworkData;
  setModal: (value: "signoff" | "confirm" | null) => void;
  setProposal: (proposal: TransferProposal | null) => void;
  notify: (message: string) => void;
};

function MiniTrend() {
  return (
    <div className="mini-trend">
      <div className="mini-trend-heading">
        <span>Historical cover trend</span>
        <span>Live series unavailable</span>
      </div>
      <div className="empty-state">
        Trend data will appear as dated stock snapshots are collected.
      </div>
    </div>
  );
}

export function Overview({ data, setModal, setProposal, notify }: OverviewProps) {
  const rows = buildStockViews(data);
  const facilityById = new Map(data.facilities.map((facility) => [facility.id, facility]));
  const medicineById = new Map(data.medicines.map((medicine) => [medicine.id, medicine]));
  const interruptive = data.alerts.find(
    (alert) =>
      alert.tier === "interruptive" && alert.status !== "dismissed" && alert.status !== "resolved",
  );
  const proposal = data.optimizer?.transfers[0];
  const expiry = data.batches
    .filter((batch) => !batch.is_expired)
    .slice()
    .sort((a, b) => a.expiry_date.localeCompare(b.expiry_date))
    .slice(0, 2);
  const averageCover = data.stock.length
    ? data.stock.reduce((sum, row) => sum + row.cover_days, 0) / data.stock.length
    : 0;
  const facilitiesGood = data.facilities.filter((facility) =>
    rows.filter((row) => row.facilityId === facility.id).every((row) => row.cover >= 14),
  ).length;
  const activity = data.audit.slice(0, 4);

  return (
    <>
      {interruptive && (
        <div className="alert-banner">
          <div className="alert-symbol">
            <AlertTriangle size={17} />
          </div>
          <div className="alert-copy">
            <strong>Interruptive stock risk</strong>
            <span>{interruptive.message}</span>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setProposal(proposal ?? null);
              setModal("confirm");
            }}
          >
            Review transfer <ArrowRight size={14} />
          </Button>
        </div>
      )}
      <div className="metric-grid slide-up">
        <Metric
          label="Network stock cover"
          value={data.stock.length ? `${averageCover.toFixed(1)} d` : "—"}
          detail="Live stockcard average"
          icon={<Package size={17} />}
          tone="blue"
        />
        <Metric
          label="Facilities in good standing"
          value={`${facilitiesGood} / ${data.facilities.length}`}
          detail="Live cover ≥ 14 days across tracked SKUs"
          icon={<HeartPulse size={17} />}
          tone="green"
        />
        <Metric
          label="Transfers to review"
          value={String(data.optimizer?.transfers.length ?? 0).padStart(2, "0")}
          detail="Current optimizer plan"
          icon={<ArrowLeftRight size={17} />}
          tone="amber"
        />
        <Metric
          label="Forecast accuracy"
          value="—"
          detail="No backtest metric is available"
          icon={<Gauge size={17} />}
          tone="green"
        />
      </div>
      <div className="overview-grid">
        <Card className="cover-card slide-up">
          <div className="card-topline">
            <div>
              <div className="eyebrow">FACILITY HEALTH</div>
              <h3>Stock cover by facility</h3>
            </div>
            <div className="chart-legend">
              {data.medicines.map((medicine) => (
                <span key={medicine.id}>
                  <i className="legend-dot blue" />
                  {medicine.name}
                </span>
              ))}
            </div>
          </div>
          <p className="card-subtitle">Days of stock remaining · minimum threshold at 7 days</p>
          <div className="facility-bars">
            {data.facilities.map((facility) => {
              const facilityStock = rows.filter((row) => row.facilityId === facility.id);
              const risk = facilityRiskLabel(facilityStock);
              const tone =
                risk === "Action"
                  ? "status-red"
                  : risk === "Watch"
                    ? "status-amber"
                    : "status-green";
              return (
                <div className="facility-row" key={facility.id}>
                  <div className="facility-name">
                    <span className="facility-code">{facility.facility_code}</span>
                    <span>
                      <strong>{facility.name}</strong>
                      <small>
                        {facility.area ?? ""} · FAC-{String(facility.id).padStart(3, "0")}
                      </small>
                    </span>
                  </div>
                  <div className="bar-set">
                    {facilityStock.map((stock) => (
                      <div className="bar-row" key={`${stock.medicineId}-${stock.batch}`}>
                        <span>{medicineById.get(stock.medicineId)?.code ?? "—"}</span>
                        <div className="bar-track">
                          <i
                            className={`bar-fill ${
                              medicineById.get(stock.medicineId)?.code === "X"
                                ? "fill-blue"
                                : medicineById.get(stock.medicineId)?.code === "Y"
                                  ? "fill-teal"
                                  : "fill-purple"
                            } ${stock.cover < COVER_THRESHOLDS.critical ? "fill-critical" : ""}`}
                            style={{
                              width: `${Math.max(
                                6,
                                Math.min(100, (stock.cover / DEFAULT_COVER_WINDOW) * 100),
                              )}%`,
                            }}
                          />
                        </div>
                        <b
                          className={`mono ${stock.cover < COVER_THRESHOLDS.critical ? "text-red" : ""}`}
                        >
                          {stock.cover.toFixed(1)}d
                        </b>
                      </div>
                    ))}
                  </div>
                  <div className="facility-status">
                    <span className={`status-dot ${tone}`} />
                    <span>{risk}</span>
                  </div>
                </div>
              );
            })}
            {data.facilities.length === 0 && (
              <div className="empty-state">No facilities were returned by the API.</div>
            )}
          </div>
          <MiniTrend />
          <div className="chart-footnote">
            <span>
              <i className="threshold-dash" /> Minimum safety threshold · 7 days
            </span>
            <span>{rows.length} live stockcards</span>
          </div>
        </Card>
        <Card className="activity-card slide-up delay-100">
          <div className="card-topline">
            <div>
              <div className="eyebrow">LIVE FEED</div>
              <h3>Recent activity</h3>
            </div>
            <button
              className="icon-plain"
              onClick={() => notify("Activity is sourced from the immutable audit log.")}
            >
              <MoreHorizontal size={18} />
            </button>
          </div>
          <div className="activity-list">
            {activity.map((entry, index) => (
              <div className="activity-item" key={entry.id}>
                <div
                  className={`activity-icon ${
                    entry.action.includes("transfer")
                      ? "activity-blue"
                      : entry.action.includes("alert")
                        ? "activity-amber"
                        : "activity-green"
                  }`}
                >
                  <Check size={14} />
                </div>
                <div className="activity-detail">
                  <strong>{entry.action.replaceAll("_", " ")}</strong>
                  <span>{entry.payload_json}</span>
                </div>
                <time className="mono">
                  {new Date(entry.created_at).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </time>
                {index < activity.length - 1 && <i className="activity-line" />}
              </div>
            ))}
            {activity.length === 0 && (
              <div className="empty-state">No audit activity is available.</div>
            )}
          </div>
          <Link className="activity-link" href="/governance">
            View audit log <ArrowRight size={14} />
          </Link>
        </Card>
      </div>
      <div className="lower-grid">
        <Card className="proposal-card slide-up delay-150">
          <div className="card-topline">
            <div>
              <div className="eyebrow">RECOMMENDED ACTION</div>
              <h3>Optimizer proposal</h3>
            </div>
            <Badge tone={proposal ? "green" : "neutral"}>
              {proposal ? "FEFO eligible" : "No proposal"}
            </Badge>
          </div>
          {proposal ? (
            <>
              <div className="proposal-route">
                <div className="route-node">
                  <span className="route-icon route-source">
                    <Factory size={16} />
                  </span>
                  <span>
                    <small>FROM · {proposal.from_code}</small>
                    <strong>
                      {facilityById.get(proposal.from_id)?.name ?? proposal.from_code}
                    </strong>
                    <em>
                      {proposal.medicine_code} · {proposal.qty_units.toLocaleString()} units
                    </em>
                  </span>
                </div>
                <div className="route-connector">
                  <span />
                  <ArrowRight size={15} />
                </div>
                <div className="route-node">
                  <span className="route-icon route-dest">
                    <LifeBuoy size={16} />
                  </span>
                  <span>
                    <small>TO · {proposal.to_code}</small>
                    <strong>{facilityById.get(proposal.to_id)?.name ?? proposal.to_code}</strong>
                    <em>
                      {proposal.packs} whole packs · arrives in {proposal.transit_days} days
                    </em>
                  </span>
                </div>
              </div>
              <div className="proposal-bottom">
                <div className="proposal-meta">
                  <span>
                    <Package size={14} /> <b className="mono">{proposal.qty_units}</b> units ·{" "}
                    {proposal.packs} packs
                  </span>
                  <span>
                    <Timer size={14} /> Batch {proposal.batch_id}
                  </span>
                  <span>
                    <ShieldCheck size={14} /> Snapshot{" "}
                    <b className="mono">{proposal.snapshot_id}</b>
                  </span>
                </div>
                <Button
                  onClick={() => {
                    setProposal(proposal);
                    setModal("confirm");
                  }}
                >
                  Review proposal <ArrowRight size={15} />
                </Button>
              </div>
            </>
          ) : (
            <div className="empty-state">Run the optimizer when live stock data is available.</div>
          )}
        </Card>
        <Card className="expiry-card slide-up delay-200">
          <div className="card-topline">
            <div>
              <div className="eyebrow">FEFO WATCH</div>
              <h3>Upcoming expiry risk</h3>
            </div>
            <Badge tone="amber">{expiry.length} batches</Badge>
          </div>
          {expiry.map((batch) => {
            const days = Math.ceil((new Date(batch.expiry_date).getTime() - Date.now()) / 86400000);
            const medicine = medicineById.get(batch.medicine_id);
            const facility = facilityById.get(batch.facility_id);
            return (
              <div className="expiry-item" key={batch.id}>
                <div className="expiry-date">
                  <strong className="mono">{new Date(batch.expiry_date).getDate()}</strong>
                  <span>
                    {new Date(batch.expiry_date)
                      .toLocaleString("en", { month: "short" })
                      .toUpperCase()}
                  </span>
                </div>
                <div className="expiry-description">
                  <strong>
                    {medicine?.name ?? `Medicine ${batch.medicine_id}`}{" "}
                    <span className="mono">· {batch.batch_id ?? batch.batch_number}</span>
                  </strong>
                  <span>
                    {facility?.name ?? `Facility ${batch.facility_id}`} ·{" "}
                    {batch.qty_units ?? batch.quantity} units
                  </span>
                </div>
                <span className="expiry-days">{days} days</span>
              </div>
            );
          })}
          {expiry.length === 0 && (
            <div className="empty-state">No unexpired batches are available.</div>
          )}
        </Card>
      </div>
    </>
  );
}
