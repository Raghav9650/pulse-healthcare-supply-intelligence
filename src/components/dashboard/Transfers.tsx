"use client";
import { useState } from "react";
import { AlertTriangle, ArrowRight, Search, Shield, Zap } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { COVER_THRESHOLDS } from "@/lib/constants";
import type { TransferProposal, TransferRecord } from "@/lib/api";
import { proposalStatusTone, type NetworkData } from "@/lib/network";

export function Transfers({
  data,
  search,
  setSearch,
  setModal,
  setProposal,
  setBlocked,
  refresh,
}: {
  data: NetworkData;
  search: string;
  setSearch: (s: string) => void;
  setModal: (v: "signoff" | "confirm" | null) => void;
  setProposal: (proposal: TransferProposal | null) => void;
  setBlocked: (transfer: TransferRecord | null) => void;
  refresh: () => Promise<void>;
}) {
  const [status, setStatus] = useState("All proposals");
  const facilities = new Map(data.facilities.map((f) => [f.id, f.name]));
  const medicines = new Map(data.medicines.map((m) => [m.id, m.name]));
  const proposals = data.optimizer?.transfers ?? [];
  const candidates = proposals.filter(
    (p) =>
      (status === "All proposals" || p.status === status) &&
      `${p.transfer_id} ${p.medicine_code} ${p.to_code}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const whyNot = data.optimizer?.why_not_log ?? [];
  const critical = proposals.find(
    (p) =>
      (data.stock.find((s) => s.facility_id === p.to_id && s.medicine_id === p.medicine_id)
        ?.cover_days ?? Infinity) < COVER_THRESHOLDS.critical,
  );
  return (
    <>
      <div className="transfer-summary slide-up">
        <div>
          <span className="summary-icon icon-red">
            <AlertTriangle size={17} />
          </span>
          <span>
            <small>{critical ? "URGENT · PROPOSAL" : "OPTIMIZER STATUS"}</small>
            <strong>
              {critical
                ? `${critical.medicine_code} · ${facilities.get(critical.to_id) ?? critical.to_code}`
                : `${proposals.length} eligible proposals`}
            </strong>
            <em>
              {data.optimizer
                ? `14-day plan · ${data.optimizer.solver}`
                : "No optimizer response loaded"}
            </em>
          </span>
        </div>
        <Button onClick={() => void refresh()} disabled={!data.facilities.length}>
          <Zap size={14} /> Re-run optimizer
        </Button>
      </div>
      <div className="table-card glass-card slide-up">
        <div className="table-toolbar">
          <div>
            <h3>MILP transfer proposals</h3>
            <p>
              Whole-pack allocations · snapshot{" "}
              <span className="mono">{data.optimizer?.snapshot_id ?? "—"}</span>
            </p>
          </div>
          <div className="toolbar-actions">
            <label className="search-field">
              <Search size={15} />
              <input
                placeholder="Search proposals…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <select
              className="filter-select"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              {["All proposals", "proposed", "ready", "needs_review", "blocked"].map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="table-scroll">
          <table className="transfers-table">
            <thead>
              <tr>
                <th>PROPOSAL</th>
                <th>ROUTE</th>
                <th>MEDICINE</th>
                <th>PACKS</th>
                <th>TRANSIT</th>
                <th>BATCH</th>
                <th>STATUS</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {candidates.map((p) => (
                <tr key={p.transfer_id}>
                  <td className="mono">{p.transfer_id}</td>
                  <td>
                    <div className="route-cell">
                      <span>{facilities.get(p.from_id) ?? p.from_code}</span>
                      <ArrowRight size={13} />
                      <strong>{facilities.get(p.to_id) ?? p.to_code}</strong>
                    </div>
                  </td>
                  <td>{medicines.get(p.medicine_id) ?? p.medicine_code}</td>
                  <td className="mono tabular">
                    {p.packs} <span className="muted">({p.qty_units})</span>
                  </td>
                  <td className="mono">{p.transit_days} d</td>
                  <td className="mono">{p.batch_id ?? "—"}</td>
                  <td>
                    <Badge tone={proposalStatusTone(p.status)}>
                      {p.status.replaceAll("_", " ")}
                    </Badge>
                  </td>
                  <td>
                    <button
                      className="text-button"
                      onClick={() => {
                        setProposal(p);
                        setBlocked(null);
                        setModal("confirm");
                      }}
                    >
                      Review <ArrowRight size={13} />
                    </button>
                  </td>
                </tr>
              ))}
              {candidates.length === 0 && (
                <tr>
                  <td colSpan={8} className="empty-state">
                    {proposals.length
                      ? "No proposals match these filters."
                      : "No eligible whole-pack proposals were returned."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="table-bottom">
          <span>
            {candidates.length} of {proposals.length} proposals · run{" "}
            <span className="mono">{data.optimizer?.milp_run_timestamp ?? "—"}</span>
          </span>
          <span>{data.optimizer?.solver ?? "Optimizer unavailable"}</span>
        </div>
      </div>
      <div className="transfer-lower">
        <Card className="whynot-card slide-up delay-100">
          <div className="card-topline">
            <div>
              <div className="eyebrow">EXPLAINABILITY</div>
              <h3>Why not allocated?</h3>
            </div>
            <Badge tone="neutral">WhyNotLog · {whyNot.length}</Badge>
          </div>
          <p className="card-subtitle">
            Structured policy and optimization rejections from the latest run.
          </p>
          <div className="whynot-list">
            {whyNot.slice(0, 8).map((item) => (
              <div className="whynot-row" key={item.candidate_id}>
                <span className="whynot-id mono">{item.reason_code}</span>
                <span>
                  <strong>
                    {item.from_id} → {item.to_id} ·{" "}
                    {medicines.get(item.medicine_id) ?? `Medicine ${item.medicine_id}`}
                  </strong>
                  <small>{item.explanation}</small>
                </span>
                <Badge
                  tone={
                    item.reason_code.includes("cold_chain") || item.reason_code.includes("license")
                      ? "red"
                      : "amber"
                  }
                >
                  {item.constraint.replaceAll("_", " ")}
                </Badge>
              </div>
            ))}
            {whyNot.length === 0 && (
              <div className="empty-state">
                No rejected candidate routes in the latest optimizer run.
              </div>
            )}
          </div>
        </Card>
        <Card className="approval-card slide-up delay-150">
          <div className="card-topline">
            <div>
              <div className="eyebrow">CONTROLLED OVERRIDE</div>
              <h3>Two-person sign-off</h3>
            </div>
            <span className="approval-lock">
              <Shield size={16} />
            </span>
          </div>
          <p>
            Policy-blocked transfers need two distinct officer or admin approvals. Persisted blocked
            proposals are listed here.
          </p>
          {data.transfers.filter((t) => t.state === "blocked").length ? (
            data.transfers
              .filter((t) => t.state === "blocked")
              .map((t) => (
                <div className="approver-row" key={t.transfer_id}>
                  <span>{t.transfer_id}</span>
                  <strong>Awaiting two approvals</strong>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setBlocked(t);
                      setProposal(null);
                      setModal("signoff");
                    }}
                  >
                    Review
                  </Button>
                </div>
              ))
          ) : (
            <div className="empty-state">No persisted policy-blocked transfers.</div>
          )}
        </Card>
      </div>
    </>
  );
}
