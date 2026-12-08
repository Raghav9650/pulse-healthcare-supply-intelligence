"use client";
import {
  ArrowRight,
  Check,
  Database,
  FileClock,
  Filter,
  History,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Badge, Button, Card, Metric } from "@/components/ui/primitives";
import type { NetworkData } from "@/lib/network";

export function Governance({
  data,
  notify,
  refresh,
}: {
  data: NetworkData;
  notify: (s: string) => void;
  refresh: () => Promise<void>;
}) {
  const facilityNames = new Map(data.facilities.map((f) => [f.id, f.name]));
  const pending = data.transfers.filter((t) =>
    ["pending", "needs_review", "blocked"].includes(t.state),
  ).length;
  const creditTotal = data.credits.reduce((sum, row) => sum + row.amount, 0);
  return (
    <>
      <div className="metric-grid slide-up">
        <Metric
          label="Audit events loaded"
          value={String(data.audit.length)}
          detail="Latest 500 immutable records"
          icon={<FileClock size={17} />}
          tone="blue"
        />
        <Metric
          label="Donor credit ledger"
          value={`₹${creditTotal.toLocaleString("en-IN")}`}
          detail={`${data.credits.length} persisted entries`}
          icon={<Database size={17} />}
          tone="green"
        />
        <Metric
          label="Pending approvals"
          value={String(pending).padStart(2, "0")}
          detail="From persisted transfers"
          icon={<Users size={17} />}
          tone="amber"
        />
        <Metric
          label="Policy compliance"
          value="—"
          detail="No compliance ratio endpoint"
          icon={<ShieldCheck size={17} />}
          tone="green"
        />
      </div>
      <div className="governance-grid">
        <Card className="donor-card slide-up">
          <div className="card-topline">
            <div>
              <div className="eyebrow">REPLENISHMENT BACKSTOP</div>
              <h3>Donor credit ledger</h3>
            </div>
            <Button variant="outline" size="sm" onClick={() => void refresh()}>
              <History size={14} /> Refresh
            </Button>
          </div>
          <p className="card-subtitle">Persisted replenishment credits and obligations.</p>
          <div className="donor-balance">
            <div>
              <small>NETWORK CREDIT ENTRIES</small>
              <strong className="mono">₹{creditTotal.toLocaleString("en-IN")}</strong>
            </div>
            <span>{data.credits.length} ledger rows</span>
          </div>
          <div className="donor-ledger">
            <div className="ledger-head">
              <span>FACILITY / PROGRAM</span>
              <span>ENTRY</span>
              <span>BALANCE AFTER</span>
              <span>TYPE</span>
            </div>
            {data.credits.map((row) => (
              <div className="ledger-row" key={row.id}>
                <span>
                  <strong>
                    {facilityNames.get(row.facility_id ?? -1) ??
                      `Facility ${row.facility_id ?? "—"}`}
                  </strong>
                  <small>{row.reason}</small>
                </span>
                <span className="mono">₹{row.amount.toLocaleString("en-IN")}</span>
                <span className="mono">₹{row.balance_after.toLocaleString("en-IN")}</span>
                <Badge tone="green">{row.entry_type}</Badge>
              </div>
            ))}
            {data.credits.length === 0 && (
              <div className="empty-state">No replenishment credit entries have been recorded.</div>
            )}
          </div>
        </Card>
        <Card className="audit-card slide-up delay-100">
          <div className="card-topline">
            <div>
              <div className="eyebrow">IMMUTABLE RECORD</div>
              <h3>Audit log</h3>
            </div>
            <button
              className="icon-plain"
              onClick={() => void refresh()}
              aria-label="Refresh audit records"
            >
              <Filter size={15} />
            </button>
          </div>
          <div className="audit-summary">
            <span>
              <i className="live-dot" />
              Append-only records
            </span>
            <span className="mono">{data.audit.length} EVENTS</span>
          </div>
          <div className="audit-list">
            {data.audit.slice(0, 10).map((item) => (
              <div className="audit-event" key={item.id}>
                <div className="audit-icon audit-blue">
                  <FileClock size={14} />
                </div>
                <div className="audit-copy">
                  <strong>{item.action.replaceAll("_", " ")}</strong>
                  <span>
                    {item.target_type ?? "system"} {item.target_id ?? ""} ·{" "}
                    {item.reason_code ?? "No reason code"}
                  </span>
                  <small className="mono">
                    {item.actor_id} · {item.actor_role}
                  </small>
                </div>
                <time className="mono">
                  {new Date(item.created_at).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </time>
              </div>
            ))}
            {data.audit.length === 0 && (
              <div className="empty-state">No audit entries are available.</div>
            )}
          </div>
        </Card>
      </div>
      <Card className="execution-gate">
        <div className="gate-mark">
          <ShieldCheck size={20} />
        </div>
        <div className="gate-copy">
          <div className="eyebrow">SAFE EXECUTION GATE</div>
          <h3>Confirmed actions are recorded with context</h3>
          <p>
            Live Copilot actions require explicit confirmation and retain their snapshot and MILP
            run timestamp.
          </p>
          <div className="gate-tags">
            <span>
              <Check size={13} /> Role-checked
            </span>
            <span>
              <Check size={13} /> Snapshot-stamped
            </span>
            <span>
              <Check size={13} /> Audit-logged
            </span>
          </div>
        </div>
        <Button
          variant="outline"
          onClick={() => notify("Use the Ask Pulse drawer to submit a confirmed action.")}
        >
          Review execution policy <ArrowRight size={14} />
        </Button>
      </Card>
    </>
  );
}
