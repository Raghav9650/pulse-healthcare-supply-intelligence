"use client";
import { useEffect, useState } from "react";
import { Database, History, Package, Plus, Search, Timer } from "lucide-react";
import { Badge, Button, Card, Metric } from "@/components/ui/primitives";
import { api, type ApiUser, type StockEventInput } from "@/lib/api";
import { COVER_THRESHOLDS, NEAR_EXPIRY_WINDOW_DAYS } from "@/lib/constants";
import { buildStockViews, stockStatusTone, type NetworkData } from "@/lib/network";

export function Inventory({
  data,
  search,
  setSearch,
  filter,
  setFilter,
  offline,
  notify,
  user,
  refresh,
}: {
  data: NetworkData;
  search: string;
  setSearch: (s: string) => void;
  filter: string;
  setFilter: (s: string) => void;
  offline: boolean;
  notify: (s: string) => void;
  user: ApiUser;
  refresh: () => Promise<void>;
}) {
  const [lane, setLane] = useState("All counts");
  const [queue, setQueue] = useState<StockEventInput[]>([]);
  const [queueLoaded, setQueueLoaded] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState("");
  const [issues, setIssues] = useState<
    Array<{
      id: number;
      facility_id: number;
      medicine_id: number;
      iri: number;
      lane: string;
      risk_score: number;
    }>
  >([]);
  const [countLoading, setCountLoading] = useState(false);
  const [countError, setCountError] = useState("");
  useEffect(() => {
    const saved = window.localStorage.getItem("pulse-offline-queue");
    if (saved) {
      try {
        const parsed: unknown = JSON.parse(saved);
        if (Array.isArray(parsed)) setQueue(parsed as StockEventInput[]);
      } catch {
        window.localStorage.removeItem("pulse-offline-queue");
      }
    }
    setQueueLoaded(true);
  }, []);
  useEffect(() => {
    if (queueLoaded) window.localStorage.setItem("pulse-offline-queue", JSON.stringify(queue));
  }, [queue, queueLoaded]);
  const rows = buildStockViews(data);
  const filtered = rows.filter(
    (row) =>
      (filter === "All facilities" || row.facility === filter) &&
      `${row.facility} ${row.medicine} ${row.batch}`.toLowerCase().includes(search.toLowerCase()),
  );
  const runCount = async () => {
    setCountLoading(true);
    setCountError("");
    try {
      const result = await api.integrityRun(undefined, user);
      setIssues(result.issues);
      await refresh();
    } catch (error) {
      setCountError(error instanceof Error ? error.message : "Integrity check failed");
    } finally {
      setCountLoading(false);
    }
  };
  const queueScan = () => {
    const stock = data.stock[0];
    if (!stock) {
      setSyncError("Load a live stockcard before queueing a scan.");
      return;
    }
    const timestamp = new Date();
    const event: StockEventInput = {
      event_key: `offline-${timestamp.getTime()}-${Math.random().toString(36).slice(2, 8)}`,
      stockcard_id: `${stock.facility_id}-${stock.medicine_id}`,
      facility_id: stock.facility_id,
      medicine_id: stock.medicine_id,
      event_timestamp: timestamp.toISOString(),
      effective_date: timestamp.toISOString().slice(0, 10),
      event_type: "offline_cycle_scan",
      qty_units: 0,
    };
    setQueue((current) => [...current, event]);
    setSyncError("");
    notify("Cycle scan queued locally for idempotent sync.");
  };
  const syncQueue = async () => {
    if (!queue.length) return;
    setSyncing(true);
    setSyncError("");
    try {
      await Promise.all(queue.map((event) => api.ingestEvent(event, user)));
      setQueue([]);
      await refresh();
      notify("Offline event queue synchronized.");
    } catch (error) {
      setSyncError(
        error instanceof Error
          ? error.message
          : "Queue synchronization failed; events remain stored locally.",
      );
    } finally {
      setSyncing(false);
    }
  };
  const counts = ["count_now", "quick_verify", "auto_adjust"] as const;
  const laneItems =
    lane === "All counts"
      ? issues
      : issues.filter(
          (item) =>
            item.lane ===
            (
              {
                "To count": "count_now",
                "In review": "quick_verify",
                Verified: "auto_adjust",
              } as Record<string, string>
            )[lane],
        );
  const facilityMap = new Map(data.facilities.map((f) => [f.id, f.name]));
  const medicineMap = new Map(data.medicines.map((m) => [m.id, m.name]));
  const nearExpiry = data.batches.filter(
    (b) =>
      !b.is_expired &&
      (new Date(b.expiry_date).getTime() - Date.now()) / 86400000 < NEAR_EXPIRY_WINDOW_DAYS,
  ).length;
  return (
    <>
      <div className="metric-grid metric-grid-three">
        <Metric
          label="Active stockcards"
          value={String(data.stock.length)}
          detail={`Across ${data.facilities.length} facilities`}
          icon={<Package size={17} />}
        />
        <Metric
          label="Batches near expiry"
          value={String(nearExpiry)}
          detail="Within the next 30 days"
          icon={<Timer size={17} />}
          tone="amber"
        />
        <Metric
          label="Offline event queue"
          value={String(queue.length).padStart(2, "0")}
          detail={
            offline || queue.length > 0 ? (
              <span className="warning-text">
                {offline ? "Waiting for connection" : "Local demo queue"}
              </span>
            ) : (
              <span className="positive">Queue empty</span>
            )
          }
          icon={<History size={17} />}
          tone={offline || queue.length > 0 ? "amber" : "green"}
        />
      </div>
      <Card className="table-card">
        <div className="table-toolbar">
          <div>
            <h3>Stock ledger</h3>
            <p>Batch-level visibility from the live API</p>
          </div>
          <div className="toolbar-actions">
            <label className="search-field">
              <Search size={15} />
              <input
                placeholder="Search inventory…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <select
              className="filter-select"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option>All facilities</option>
              {data.facilities.map((f) => (
                <option key={f.id}>{f.name}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>FACILITY / BATCH</th>
                <th>MEDICINE</th>
                <th>ON HAND</th>
                <th>DAILY USE</th>
                <th>STOCK COVER</th>
                <th>EXPIRY DATE</th>
                <th>STATUS</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr key={`${row.facilityId}-${row.medicineId}-${row.batch}`}>
                  <td>
                    <div className="primary-cell">{row.facility}</div>
                    <div className="secondary-cell mono">
                      {row.code} · {row.batch}
                    </div>
                  </td>
                  <td>{row.medicine}</td>
                  <td className="mono tabular">{row.onHand.toLocaleString()}</td>
                  <td className="mono tabular">{row.dailyUse}</td>
                  <td>
                    <div className="cover-cell">
                      <div className="cover-meter">
                        <i
                          className={
                            row.cover < COVER_THRESHOLDS.critical
                              ? "meter-red"
                              : row.cover < COVER_THRESHOLDS.watch
                                ? "meter-amber"
                                : "meter-green"
                          }
                          style={{ width: `${Math.min(100, (row.cover / 30) * 100)}%` }}
                        />
                      </div>
                      <b
                        className={`mono ${row.cover < COVER_THRESHOLDS.critical ? "text-red" : ""}`}
                      >
                        {row.cover.toFixed(1)} d
                      </b>
                    </div>
                  </td>
                  <td className="mono">{row.expiry}</td>
                  <td>
                    <Badge tone={stockStatusTone(row.status)}>{row.status}</Badge>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-state">
                    {data.stock.length
                      ? "No inventory matches these filters."
                      : "No live inventory records are available."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="table-bottom">
          <span>
            Showing <b>{filtered.length}</b> of {rows.length} batch rows
          </span>
          <span>
            {filtered.length
              ? "Live stockcard and batch records"
              : "Clear search or facility filters to see records"}
          </span>
        </div>
      </Card>
      <div className="inventory-bottom">
        <Card className="cycle-card slide-up delay-100">
          <div className="card-topline">
            <div>
              <div className="eyebrow">FIELD OPERATIONS</div>
              <h3>Three-lane cycle count</h3>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={runCount}
              disabled={countLoading || !data.stock.length}
            >
              {countLoading ? "Checking…" : "Run integrity check"}
            </Button>
          </div>
          {countError && (
            <p className="error-message" role="alert">
              {countError}
            </p>
          )}
          <div className="lane-tabs">
            {["All counts", "To count", "In review", "Verified"].map((value, index) => (
              <button
                key={value}
                className={lane === value ? "lane-active" : ""}
                onClick={() => setLane(value)}
              >
                {value}
                <span>
                  {index === 0
                    ? issues.length
                    : issues.filter((item) => item.lane === counts[index - 1]).length}
                </span>
              </button>
            ))}
          </div>
          <div className="count-lanes">
            {counts.map((kind, index) => {
              const label = ["TO COUNT", "IN REVIEW", "AUTO-ADJUSTED"][index];
              const visible = laneItems.filter((item) =>
                lane === "All counts" ? item.lane === kind : true,
              );
              return (
                <div className="count-lane" key={kind}>
                  <div className="lane-title">
                    <span
                      className={`lane-dot ${index === 0 ? "lane-blue" : index === 1 ? "lane-amber" : "lane-green"}`}
                    />
                    {label}
                    <b>{visible.length.toString().padStart(2, "0")}</b>
                  </div>
                  {visible.map((item) => (
                    <div className="count-card" key={item.id}>
                      <strong>
                        {facilityMap.get(item.facility_id) ?? `Facility ${item.facility_id}`}
                      </strong>
                      <span>
                        {medicineMap.get(item.medicine_id) ?? `Medicine ${item.medicine_id}`} · IRI{" "}
                        {item.iri > 0 ? "+" : ""}
                        {item.iri}
                      </span>
                      <small>Risk {Math.round(item.risk_score * 100)}%</small>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
          {issues.length === 0 && (
            <div className="empty-state">
              Run an integrity check to populate the count lanes from physical-count records.
            </div>
          )}
        </Card>
        <Card className="sync-card slide-up delay-150">
          <div className="card-topline">
            <div>
              <div className="eyebrow">LOCAL-FIRST SYNC</div>
              <h3>Offline event queue</h3>
            </div>
            <div className={`sync-status ${offline ? "sync-offline" : ""}`}>
              <span className="live-dot" />
              {offline ? "Offline" : "Online"}
            </div>
          </div>
          <div className="sync-illustration">
            <div className="sync-cloud">
              <Database size={22} />
            </div>
            <div className="sync-path">
              <span />
              <span />
              <span />
            </div>
            <div className="sync-device">
              <Package size={20} />
            </div>
          </div>
          <p>
            {offline
              ? `${queue.length} events are queued on this device.`
              : queue.length > 0
                ? `${queue.length} locally stored events are ready to sync.`
                : "No offline events are pending."}
          </p>
          <Button
            variant="outline"
            className="full-button"
            onClick={offline ? queueScan : syncQueue}
            disabled={syncing || (!offline && queue.length === 0)}
          >
            {offline ? (
              <>
                <Plus size={14} /> Simulate scan event
              </>
            ) : (
              <>
                <History size={14} /> {syncing ? "Synchronizing…" : "Sync queued events"}
              </>
            )}
          </Button>
          {syncError && (
            <p className="error-message" role="alert">
              {syncError}
            </p>
          )}
          <small className="storage-note">
            Queued events persist locally and use event-key idempotency on sync.
          </small>
        </Card>
      </div>
    </>
  );
}
