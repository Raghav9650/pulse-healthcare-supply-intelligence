"use client";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { User } from "@supabase/supabase-js";
import { Activity, AlertTriangle, ArrowDownRight, ArrowLeftRight, ArrowRight, ArrowUpRight, BarChart3, Bell, Check, CheckCircle2, ChevronDown, ChevronRight, CircleHelp, ClipboardCheck, Command, Database, Download, Factory, FileClock, Filter, FlaskConical, Gauge, HeartPulse, History, LayoutDashboard, LifeBuoy, Menu, MoreHorizontal, Package, PanelRightClose, PanelRightOpen, Plus, Search, Settings2, Shield, ShieldAlert, ShieldCheck, SlidersHorizontal, Sparkles, Boxes, Timer, Truck, Users, X, Zap, type LucideIcon } from "lucide-react";
import { Area, CartesianGrid, ComposedChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, Metric, SectionHeading, Skeleton } from "@/components/ui/primitives";
import { api, type ApiUser, type AlertRecord, type AuditLogRecord, type BatchRecord, type ChaosReplayResult, type CreditLedgerRecord, type Facility, type ForecasterResult, type Medicine, type OptimizerResult, type StockEventInput, type StockRecord, type TransferProposal, type TransferRecord, type UserRole } from "@/lib/api";
import { getSupabaseClient, isDemoAuthEnabled } from "@/lib/supabase";

type PageKey = "overview" | "inventory" | "forecasts" | "transfers" | "governance" | "simulation";
const nav: { key: PageKey; label: string; href: string; icon: LucideIcon; group: string }[] = [
  { key: "overview", label: "Command overview", href: "/", icon: LayoutDashboard, group: "Workspace" },
  { key: "inventory", label: "Inventory", href: "/inventory", icon: Boxes, group: "Workspace" },
  { key: "forecasts", label: "Forecasts", href: "/forecasts", icon: BarChart3, group: "Workspace" },
  { key: "transfers", label: "Transfers", href: "/transfers", icon: ArrowLeftRight, group: "Operations" },
  { key: "governance", label: "Governance", href: "/governance", icon: ShieldCheck, group: "Operations" },
  { key: "simulation", label: "Chaos replay", href: "/simulation", icon: FlaskConical, group: "Operations" },
];
const roleOptions: (ApiUser & { label: string; initials: string })[] = [
  { id: "user_pharma_1", role: "pharmacist", label: "Pharmacist", initials: "PH" },
  { id: "user_dist_1", role: "district_officer", label: "District officer", initials: "DO" },
  { id: "user_admin_1", role: "admin", label: "Admin · Regional", initials: "AD" },
  { id: "user_admin_2", role: "admin", label: "Admin · National", initials: "AN" },
];
type DisplayRole = ApiUser & { label: string; initials: string };

function sessionIdentity(user: User): ApiUser {
  const candidate = user.app_metadata.role;
  const role: UserRole = candidate === "admin" || candidate === "district_officer" || candidate === "pharmacist"
    ? candidate
    : "pharmacist";
  return { id: user.id, role };
}

function IdentityMenu({ demoMode, role, activeRole, accountEmail, onRoleChange, onSignOut }: {
  demoMode: boolean;
  role: number;
  activeRole: DisplayRole;
  accountEmail: string;
  onRoleChange: (role: number) => void;
  onSignOut: () => void;
}) {
  if (demoMode) {
    return <div className="role-switch"><span className="role-label">ACTING AS</span><select aria-label="Switch role" value={role} onChange={event => onRoleChange(Number(event.target.value))}>{roleOptions.map((option, index) => <option key={option.id} value={index}>{option.id} · {option.label}</option>)}</select><small className="role-demo-note">Simulated demo identity</small><span className="avatar avatar-small">{activeRole.initials}</span><ChevronDown size={14} /></div>;
  }
  return <div className="identity-menu"><span><strong>{accountEmail}</strong><small>{activeRole.label}</small></span><Button variant="outline" size="sm" onClick={onSignOut}>Sign out</Button></div>;
}
const titles: Record<PageKey, { title: string; subtitle: string; kicker: string }> = {
  overview: { title: "Command overview", subtitle: "A clear view of medicine availability across your network.", kicker: "Tuesday, 08 December 2026" },
  inventory: { title: "Inventory ledger", subtitle: "Trace stock, batches and cycle counts across every facility.", kicker: "STOCK INTELLIGENCE" },
  forecasts: { title: "Demand forecasts", subtitle: "Signals for the next 30 days, with uncertainty made visible.", kicker: "PLANNING & REPLENISHMENT" },
  transfers: { title: "Transfer workspace", subtitle: "Whole-pack recommendations, ranked by urgency and impact.", kicker: "NETWORK BALANCING" },
  governance: { title: "Governance & audit", subtitle: "Transparent decisions, verified approvals and donor obligations.", kicker: "TRUST & ACCOUNTABILITY" },
  simulation: { title: "Resilience replay", subtitle: "Stress-test distribution plans against realistic disruptions.", kicker: "SHADOW MODE · 30 DAYS" },
};

type NetworkData = {
  facilities: Facility[]; medicines: Medicine[]; stock: StockRecord[]; batches: BatchRecord[];
  transfers: TransferRecord[]; alerts: AlertRecord[]; audit: AuditLogRecord[];
  credits: CreditLedgerRecord[]; optimizer: OptimizerResult | null;
};
const emptyNetwork: NetworkData = { facilities: [], medicines: [], stock: [], batches: [], transfers: [], alerts: [], audit: [], credits: [], optimizer: null };
type StockView = { facility: string; facilityId: number; code: string; medicine: string; medicineId: number; onHand: number; dailyUse: number; cover: number; expiry: string; batch: string; status: "Healthy" | "Watch" | "Critical" };
function stockViews(data: NetworkData): StockView[] {
  const rows: StockView[] = [];
  const facilities = new Map(data.facilities.map(row => [row.id, row]));
  const medicines = new Map(data.medicines.map(row => [row.id, row]));
  for (const stock of data.stock) {
    const facility = facilities.get(stock.facility_id);
    const medicine = medicines.get(stock.medicine_id);
    if (!facility || !medicine) continue;
    const batches = data.batches.filter(row => row.facility_id === stock.facility_id && row.medicine_id === stock.medicine_id && !row.is_expired).sort((a, b) => a.expiry_date.localeCompare(b.expiry_date));
    const entries = batches.length ? batches : [null];
    for (const batch of entries) {
      const onHand = batch ? (batch.qty_units ?? batch.quantity) : stock.on_hand;
      const cover = stock.daily_use > 0 ? onHand / stock.daily_use : 0;
      rows.push({ facility: facility.name, facilityId: facility.id, code: facility.facility_code,
        medicine: medicine.name, medicineId: medicine.id, onHand, dailyUse: stock.daily_use,
        cover, expiry: batch?.expiry_date.slice(0, 10) ?? "—", batch: batch?.batch_id ?? batch?.batch_number ?? "No batch",
        status: cover < 3 ? "Critical" : cover < 14 ? "Watch" : "Healthy" });
    }
  }
  return rows;
}

export default function CommandCenter() {
  const pathname = usePathname();
  const router = useRouter();
  const page: PageKey = nav.find(n => n.href === pathname)?.key ?? "overview";
  const demoMode = isDemoAuthEnabled;
  const [role, setRole] = useState(0);
  const [authReady, setAuthReady] = useState(demoMode);
  const [authConfigured, setAuthConfigured] = useState(demoMode);
  const [authenticatedUser, setAuthenticatedUser] = useState<ApiUser | null>(null);
  const [accountEmail, setAccountEmail] = useState("");
  const [authError, setAuthError] = useState("");
  const [offline, setOffline] = useState(false);
  const [copilot, setCopilot] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All facilities");
  const [modal, setModal] = useState<"signoff" | "confirm" | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [alertVisible, setAlertVisible] = useState(true);
  const [streamStatus, setStreamStatus] = useState<"connecting" | "live" | "reconnecting" | "paused" | "offline">("connecting");
  const [snapshotId, setSnapshotId] = useState("");
  const [selectedProposal, setSelectedProposal] = useState<TransferProposal | null>(null);
  const [selectedBlocked, setSelectedBlocked] = useState<TransferRecord | null>(null);
  const [network, setNetwork] = useState<NetworkData>(emptyNetwork);
  const [networkLoading, setNetworkLoading] = useState(false);
  const [networkError, setNetworkError] = useState("");
  const [lastRefreshAt, setLastRefreshAt] = useState<Date | null>(null);
  const noticeTimer = useRef<number | null>(null);
  const refreshInFlight = useRef(false);
  const refreshSeq = useRef(0);
  const activeRole = useMemo<DisplayRole>(() => {
    if (demoMode) return roleOptions[role];
    const user = authenticatedUser ?? roleOptions[0];
    return {
      ...user,
      label: user.role.replaceAll("_", " "),
      initials: (accountEmail.split("@")[0] || "US").slice(0, 2).toUpperCase(),
    };
  }, [accountEmail, authenticatedUser, demoMode, role]);
  const activeName = demoMode ? activeRole.id.replaceAll("_", " ") : accountEmail || activeRole.id;
  const pageInfo = titles[page];
  const notify = (message: string) => {
    setNotice(message);
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current);
    noticeTimer.current = window.setTimeout(() => { setNotice(""); noticeTimer.current = null; }, 3200);
  };

  useEffect(() => {
    if (demoMode) return;
    const client = getSupabaseClient();
    if (!client) {
      setAuthConfigured(false);
      setAuthReady(true);
      return;
    }

    let mounted = true;
    const applyUser = (user: User | null) => {
      if (!mounted) return;
      setAuthenticatedUser(user ? sessionIdentity(user) : null);
      setAccountEmail(user?.email ?? "");
      setAuthError("");
      setAuthReady(true);
    };
    const { data: { subscription } } = client.auth.onAuthStateChange((_event, session) => {
      applyUser(session?.user ?? null);
    });
    void client.auth.getSession().then(({ data, error }) => {
      if (!mounted) return;
      if (error) setAuthError(error.message);
      applyUser(data.session?.user ?? null);
    });
    setAuthConfigured(true);
    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, [demoMode]);

  useEffect(() => {
    if (!demoMode && authReady && authConfigured && !authenticatedUser) router.replace("/login");
  }, [authConfigured, authReady, authenticatedUser, demoMode, router]);

  const signOut = async () => {
    const client = getSupabaseClient();
    if (!client) return;
    const { error } = await client.auth.signOut({ scope: "local" });
    if (error) notify(`Could not sign out: ${error.message}`);
    else router.replace("/login");
  };

  const refreshNetwork = useCallback(async () => {
    if (!authReady || (!demoMode && !authenticatedUser) || backendOnline !== true || refreshInFlight.current) return;
    refreshInFlight.current = true;
    setNetworkLoading(true);
    const seq = ++refreshSeq.current;
    try {
      const requests: Array<() => Promise<unknown>> = [
        () => api.facilities(activeRole), () => api.medicines(activeRole), () => api.stock(activeRole), () => api.batches(activeRole),
        () => api.transfers(activeRole), () => api.alerts(activeRole), () => api.auditLogs(activeRole), () => api.credits(activeRole),
      ];
      const results: PromiseSettledResult<unknown>[] = new Array(requests.length);
      let nextRequest = 0;
      const loadRequests = async () => {
        while (nextRequest < requests.length) {
          const index = nextRequest++;
          [results[index]] = await Promise.allSettled([requests[index]()]);
        }
      };
      await Promise.all([loadRequests(), loadRequests()]);
      if (seq !== refreshSeq.current) return;
      const names = ["facilities", "medicines", "stock", "batches", "transfers", "alerts", "audit logs", "credit ledger"];
      const errors = results.flatMap((result, index) => result.status === "rejected" ? [`${names[index]}: ${result.reason instanceof Error ? result.reason.message : "request failed"}`] : []);
      const get = <T,>(index: number, fallback: T): T => results[index].status === "fulfilled" ? results[index].value as T : fallback;
      setNetwork(previous => ({ facilities: get(0, previous.facilities), medicines: get(1, previous.medicines), stock: get(2, previous.stock), batches: get(3, previous.batches),
        transfers: get(4, previous.transfers), alerts: get(5, previous.alerts), audit: get(6, previous.audit), credits: get(7, previous.credits), optimizer: previous.optimizer }));
      setNetworkError(errors.join(" · "));
      setLastRefreshAt(new Date());

      // The MILP solve is the slowest call; resolve it out-of-band so the shell renders immediately.
      void api.optimizerSolve({ current_date: new Date().toISOString().slice(0, 10) }, activeRole)
        .then(result => {
          if (seq !== refreshSeq.current) return;
          setNetwork(previous => ({ ...previous, optimizer: result }));
          setSnapshotId(result.snapshot_id);
        })
        .catch(error => {
          if (seq !== refreshSeq.current) return;
          const message = error instanceof Error ? error.message : "request failed";
          setNetworkError(previous => previous ? `${previous} · optimizer: ${message}` : `optimizer: ${message}`);
        });
    } finally {
      if (seq === refreshSeq.current) {
        refreshInFlight.current = false;
        setNetworkLoading(false);
      }
    }
  }, [activeRole, authReady, authenticatedUser, backendOnline, demoMode]);
  // A role/backend transition must be able to start a fresh refresh even if the
  // previous (now stale) request is still settling; sequence numbers discard its result.
  useEffect(() => { refreshInFlight.current = false; }, [activeRole, backendOnline]);
  useEffect(() => { void refreshNetwork(); }, [refreshNetwork]);
  useEffect(() => { if (backendOnline === false) setNetwork(emptyNetwork); }, [backendOnline]);

  // Poll backend health for RBAC header switcher status
  useEffect(() => {
    if (!authReady || (!demoMode && !authenticatedUser)) return;
    let mounted = true;
    const check = async () => {
      try {
        await api.health(activeRole);
        if (mounted) setBackendOnline(true);
      } catch {
        if (mounted) setBackendOnline(false);
      }
    };
    check();
    const timer = window.setInterval(check, 10000);
    return () => { mounted = false; window.clearInterval(timer); };
  }, [activeRole, authReady, authenticatedUser, demoMode]);

  useEffect(() => {
    if (!authReady || (!demoMode && !authenticatedUser)) return;
    if (!backendOnline) {
      setStreamStatus(offline ? "paused" : "offline");
      return;
    }
    if (offline) {
      setStreamStatus("paused");
      return;
    }
    setStreamStatus("connecting");
    const controller = new AbortController();
    void api.streamUpdates(activeRole, controller.signal, (event) => {
      setStreamStatus("live");
      if (event === "update") void refreshNetwork();
    }).catch(() => { if (!controller.signal.aborted) setStreamStatus("reconnecting"); });
    return () => controller.abort();
  }, [authReady, authenticatedUser, backendOnline, demoMode, offline, activeRole, refreshNetwork]);

  useEffect(() => () => { if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current); }, []);

  if (!authReady) return <main className="auth-message">Checking your sign-in…</main>;
  if (!demoMode && !authConfigured) {
    return <main className="auth-message"><h1>Sign-in is not configured</h1><p>Set the Supabase project URL and publishable key, then reload Pulse.</p><Link href="/login">Open sign-in</Link></main>;
  }
  if (!demoMode && !authenticatedUser) return <main className="auth-message">{authError || "Redirecting to sign-in…"}</main>;

  return <div className="app-shell">
    <div className="bg-mesh" />
    <aside className={`sidebar ${mobileNav ? "sidebar-open" : ""}`}>
      <Link className="brand" href="/" onClick={() => setMobileNav(false)}><span className="brand-mark"><HeartPulse size={19} strokeWidth={2.2} /></span><span className="brand-copy"><strong>pulse<span>.</span></strong><small>PUBLIC HEALTH LOGISTICS</small></span></Link>
      <div className="network-switch" title="Connected network: Karnataka regional command (single-network demo)">
        <span className="network-icon"><Factory size={16} /></span>
        <span><strong>Karnataka Network</strong><small>Regional command</small></span>
        <span className="network-status" aria-label="Live network"><span className="live-dot" />Live</span>
      </div>
      <nav className="side-nav" aria-label="Main navigation">{["Workspace", "Operations"].map(group => <div className="nav-group" key={group}><div className="nav-label">{group}</div>{nav.filter(n => n.group === group).map(({ key, label, href, icon: Icon }) => <Link key={key} href={href} onClick={() => setMobileNav(false)} className={`nav-link ${page === key ? "active" : ""}`}><Icon size={17} strokeWidth={1.8} /><span>{label}</span>{key === "transfers" && <span className="nav-count">3</span>}</Link>)}</div>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-divider" /><Link href="/governance" className="nav-link"><CircleHelp size={17} /><span>Help & documentation</span><ArrowUpRight size={14} className="link-end" /></Link><div className="profile-mini"><div className="avatar">{activeRole.initials}</div><div className="profile-copy"><strong>{activeName}</strong><span>{activeRole.label}</span></div><MoreHorizontal size={18} /></div><div className="sidebar-version"><span className={`live-dot ${backendOnline === false ? "offline-dot" : backendOnline === null ? "status-pending" : ""}`} /> {backendOnline === true ? "API connected" : backendOnline === false ? "API offline" : "Checking API"} <span className="mono">v0.9.4</span></div></div>
    </aside>
    {mobileNav && <button className="mobile-backdrop" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
    <main className="main-shell">
      <header className="topbar">
        <div className="topbar-left"><Button variant="ghost" size="icon" className="mobile-menu" aria-expanded={mobileNav} aria-label={mobileNav ? "Close navigation" : "Open navigation"} onClick={() => setMobileNav(!mobileNav)}><Menu size={18} /></Button><div className="breadcrumb"><span>Workspace</span><ChevronRight size={14} /><strong>{pageInfo.title}</strong></div></div>
        <div className="topbar-actions">
          <div className="telemetry"><span className={`live-dot ${streamStatus === "live" ? "" : streamStatus === "connecting" ? "status-pending" : "offline-dot"}`} /><span>{streamStatus === "live" ? "Live stream" : streamStatus === "paused" ? "Offline simulation" : streamStatus === "connecting" ? "Connecting stream" : streamStatus === "reconnecting" ? "Reconnecting stream" : "Stream offline"}</span></div>
          <div className="topbar-separator" />
          <Button variant={offline ? "danger" : "outline"} size="sm" className="offline-toggle" aria-pressed={offline} onClick={() => setOffline(!offline)}><span className={offline ? "offline-dot" : ""} />{offline ? "Offline mode" : "Simulate offline"}</Button>
          <div className="topbar-separator" />
          <div className="snapshot-pill"><Database size={14} /><span className="mono">{snapshotId}</span><span className="snapshot-run mono">{network.optimizer?.milp_run_timestamp ?? "Optimizer not run"}</span></div>
          <div className="topbar-separator" />
          <div className="backend-status"><span className={`live-dot ${backendOnline === false ? "offline-dot" : backendOnline === null ? "status-pending" : ""}`} /><span style={{ color: backendOnline === true ? "#4ade80" : backendOnline === false ? "#ef4444" : "#94a3b8", fontSize: "10px" }}>{backendOnline === true ? "API connected" : backendOnline === false ? "API offline" : "Checking API…"}</span></div>
          <div className="topbar-separator" />
          <IdentityMenu demoMode={demoMode} role={role} activeRole={activeRole} accountEmail={accountEmail} onRoleChange={setRole} onSignOut={() => void signOut()} />
          <Button variant="ghost" size="icon" className="notification-button" aria-label="Notifications" onClick={() => notify("You’re all caught up.")}><Bell size={17} /><i /></Button>
        </div>
      </header>
      <div className="content-wrap"><div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line" />{pageInfo.kicker}</div><h1>{pageInfo.title}</h1><p>{pageInfo.subtitle}</p></div><div className="heading-actions">{page === "overview" && <><Button variant="outline" onClick={() => notify("Choose a facility and medicine to export a ledger snapshot.")}><Download size={15} /> Export report</Button><Button onClick={() => { setSelectedProposal(network.optimizer?.transfers[0] ?? null); setSelectedBlocked(null); setModal("confirm"); }}><Plus size={16} /> New transfer</Button></>}</div></div>
        {networkLoading && <div className="data-state" role="status"><Skeleton className="data-skeleton" /> Loading live network data…</div>}
        {backendOnline === false && <div className="data-state" role="status">Backend unavailable. Live data is not shown; reconnect the API to load this view.</div>}
        {networkError && <div className="error-message data-error" role="alert">Some live data could not be loaded: {networkError}<button onClick={() => void refreshNetwork()}>Retry</button></div>}
        {page === "overview" && <Overview data={network} setModal={setModal} setProposal={setSelectedProposal} notify={notify} refresh={refreshNetwork} />}
        {page === "inventory" && <Inventory data={network} search={search} setSearch={setSearch} filter={filter} setFilter={setFilter} offline={offline} notify={notify} user={activeRole} refresh={refreshNetwork} />}
        {page === "forecasts" && <Forecasts notify={notify} user={activeRole} data={network} />}
        {page === "transfers" && <Transfers data={network} search={search} setSearch={setSearch} setModal={setModal} setProposal={setSelectedProposal} setBlocked={setSelectedBlocked} notify={notify} refresh={refreshNetwork} />}
        {page === "governance" && <Governance data={network} notify={notify} refresh={refreshNetwork} />}
        {page === "simulation" && <Simulation notify={notify} user={activeRole} backendOnline={backendOnline === true && !offline} />}
        <footer className="page-footer"><span><Shield size={13} /> Live API data · {demoMode ? "simulated demo identity" : "authenticated account"}</span><span>{lastRefreshAt ? `Last refreshed ${lastRefreshAt.toLocaleTimeString()}` : "Not synchronized"} <span className="footer-separator">·</span> <button onClick={() => void refreshNetwork()} disabled={networkLoading}>Refresh now</button></span></footer>
      </div>
    </main>
    <button className={`copilot-trigger ${copilot ? "copilot-trigger-open" : ""}`} onClick={() => setCopilot(!copilot)} aria-label={copilot ? "Close Pulse assistant" : "Open Pulse assistant"}>{copilot ? <X size={19} /> : <><Sparkles size={17} /><span>Ask Pulse</span></>}</button>
    {copilot && <Copilot onClose={() => setCopilot(false)} notify={notify} user={activeRole}
      runId={network.optimizer?.run_id ?? ""} snapshotId={snapshotId}
      milpTimestamp={network.optimizer?.milp_run_timestamp ?? ""} />}
    {notice && <div className="toast"><CheckCircle2 size={16} />{notice}</div>}
    {modal && <Dialog type={modal} proposal={selectedProposal} blockedTransfer={selectedBlocked}
      optimizerRunId={network.optimizer?.run_id ?? ""} user={activeRole} demoMode={demoMode} onClose={() => setModal(null)}
      onDone={async message => { setModal(null); notify(message); await refreshNetwork(); }} />}
  </div>;
}

function MiniTrend() {
  return <div className="mini-trend"><div className="mini-trend-heading"><span>Historical cover trend</span><span>Live series unavailable</span></div><div className="empty-state">Trend data will appear as dated stock snapshots are collected.</div></div>;
}

function Overview({ data, setModal, setProposal, notify }: { data: NetworkData; setModal: (v: "signoff" | "confirm" | null) => void; setProposal: (proposal: TransferProposal | null) => void; notify: (s: string) => void; refresh: () => Promise<void> }) {
  const rows = stockViews(data);
  const facilityById = new Map(data.facilities.map(f => [f.id, f]));
  const medicineById = new Map(data.medicines.map(m => [m.id, m]));
  const interruptive = data.alerts.find(a => a.tier === "interruptive" && a.status !== "dismissed" && a.status !== "resolved");
  const proposal = data.optimizer?.transfers[0];
  const expiry = data.batches.filter(b => !b.is_expired).slice().sort((a, b) => a.expiry_date.localeCompare(b.expiry_date)).slice(0, 2);
  const averageCover = data.stock.length ? data.stock.reduce((sum, row) => sum + row.cover_days, 0) / data.stock.length : 0;
  const facilitiesGood = data.facilities.filter(f => rows.filter(s => s.facilityId === f.id).every(s => s.cover >= 14)).length;
  const activity = data.audit.slice(0, 4);
  return <>
    {interruptive && <div className="alert-banner"><div className="alert-symbol"><AlertTriangle size={17} /></div><div className="alert-copy"><strong>Interruptive stock risk</strong><span>{interruptive.message}</span></div><Button variant="outline" size="sm" onClick={() => { setProposal(proposal ?? null); setModal("confirm"); }}>Review transfer <ArrowRight size={14} /></Button></div>}
    <div className="metric-grid slide-up">
      <Metric label="Network stock cover" value={data.stock.length ? `${averageCover.toFixed(1)} d` : "—"} detail="Live stockcard average" icon={<Package size={17} />} tone="blue" />
      <Metric label="Facilities in good standing" value={`${facilitiesGood} / ${data.facilities.length}`} detail="Live cover ≥ 14 days across tracked SKUs" icon={<HeartPulse size={17} />} tone="green" />
      <Metric label="Transfers to review" value={String(data.optimizer?.transfers.length ?? 0).padStart(2, "0")} detail="Current optimizer plan" icon={<ArrowLeftRight size={17} />} tone="amber" />
      <Metric label="Forecast accuracy" value="—" detail="No backtest metric is available" icon={<Gauge size={17} />} tone="green" />
    </div>
    <div className="overview-grid">
      <Card className="cover-card slide-up"><div className="card-topline"><div><div className="eyebrow">FACILITY HEALTH</div><h3>Stock cover by facility</h3></div><div className="chart-legend">{data.medicines.map(m => <span key={m.id}><i className="legend-dot blue" />{m.name}</span>)}</div></div><p className="card-subtitle">Days of stock remaining · minimum threshold at 7 days</p>
        <div className="facility-bars">{data.facilities.map(f => { const facilityStock = rows.filter(s => s.facilityId === f.id); const risk = facilityStock.some(s => s.cover < 3) ? "Action" : facilityStock.some(s => s.cover < 14) ? "Watch" : "Healthy"; const tone = risk === "Action" ? "status-red" : risk === "Watch" ? "status-amber" : "status-green"; return <div className="facility-row" key={f.id}><div className="facility-name"><span className="facility-code">{f.facility_code}</span><span><strong>{f.name}</strong><small>{f.area ?? ""} · FAC-{String(f.id).padStart(3, "0")}</small></span></div><div className="bar-set">{facilityStock.map(s => <div className="bar-row" key={`${s.medicineId}-${s.batch}`}><span>{medicineById.get(s.medicineId)?.code ?? "—"}</span><div className="bar-track"><i className={`bar-fill ${medicineById.get(s.medicineId)?.code === "X" ? "fill-blue" : medicineById.get(s.medicineId)?.code === "Y" ? "fill-teal" : "fill-purple"} ${s.cover < 3 ? "fill-critical" : ""}`} style={{ width: `${Math.max(6, Math.min(100, s.cover / 30 * 100))}%` }} /></div><b className={`mono ${s.cover < 3 ? "text-red" : ""}`}>{s.cover.toFixed(1)}d</b></div>)}</div><div className="facility-status"><span className={`status-dot ${tone}`} /><span>{risk}</span></div></div>; })}{data.facilities.length === 0 && <div className="empty-state">No facilities were returned by the API.</div>}</div><MiniTrend /><div className="chart-footnote"><span><i className="threshold-dash" /> Minimum safety threshold · 7 days</span><span>{rows.length} live stockcards</span></div>
      </Card>
      <Card className="activity-card slide-up delay-100"><div className="card-topline"><div><div className="eyebrow">LIVE FEED</div><h3>Recent activity</h3></div><button className="icon-plain" onClick={() => notify("Activity is sourced from the immutable audit log.")}><MoreHorizontal size={18} /></button></div><div className="activity-list">{activity.map((a, i) => <div className="activity-item" key={a.id}><div className={`activity-icon ${a.action.includes("transfer") ? "activity-blue" : a.action.includes("alert") ? "activity-amber" : "activity-green"}`}><Check size={14} /></div><div className="activity-detail"><strong>{a.action.replaceAll("_", " ")}</strong><span>{a.payload_json}</span></div><time className="mono">{new Date(a.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time>{i < activity.length - 1 && <i className="activity-line" />}</div>)}{activity.length === 0 && <div className="empty-state">No audit activity is available.</div>}</div><Link className="activity-link" href="/governance">View audit log <ArrowRight size={14} /></Link></Card>
    </div>
    <div className="lower-grid"><Card className="proposal-card slide-up delay-150"><div className="card-topline"><div><div className="eyebrow">RECOMMENDED ACTION</div><h3>Optimizer proposal</h3></div><Badge tone={proposal ? "green" : "neutral"}>{proposal ? "FEFO eligible" : "No proposal"}</Badge></div>{proposal ? <><div className="proposal-route"><div className="route-node"><span className="route-icon route-source"><Factory size={16} /></span><span><small>FROM · {proposal.from_code}</small><strong>{facilityById.get(proposal.from_id)?.name ?? proposal.from_code}</strong><em>{proposal.medicine_code} · {proposal.qty_units.toLocaleString()} units</em></span></div><div className="route-connector"><span /><ArrowRight size={15} /></div><div className="route-node"><span className="route-icon route-dest"><LifeBuoy size={16} /></span><span><small>TO · {proposal.to_code}</small><strong>{facilityById.get(proposal.to_id)?.name ?? proposal.to_code}</strong><em>{proposal.packs} whole packs · arrives in {proposal.transit_days} days</em></span></div></div><div className="proposal-bottom"><div className="proposal-meta"><span><Package size={14} /> <b className="mono">{proposal.qty_units}</b> units · {proposal.packs} packs</span><span><Timer size={14} /> Batch {proposal.batch_id}</span><span><ShieldCheck size={14} /> Snapshot <b className="mono">{proposal.snapshot_id}</b></span></div><Button onClick={() => { setProposal(proposal); setModal("confirm"); }}>Review proposal <ArrowRight size={15} /></Button></div></> : <div className="empty-state">Run the optimizer when live stock data is available.</div>}</Card>
      <Card className="expiry-card slide-up delay-200"><div className="card-topline"><div><div className="eyebrow">FEFO WATCH</div><h3>Upcoming expiry risk</h3></div><Badge tone="amber">{expiry.length} batches</Badge></div>{expiry.map(batch => { const days = Math.ceil((new Date(batch.expiry_date).getTime() - Date.now()) / 86400000); const medicine = medicineById.get(batch.medicine_id); const facility = facilityById.get(batch.facility_id); return <div className="expiry-item" key={batch.id}><div className="expiry-date"><strong className="mono">{new Date(batch.expiry_date).getDate()}</strong><span>{new Date(batch.expiry_date).toLocaleString("en", { month: "short" }).toUpperCase()}</span></div><div className="expiry-description"><strong>{medicine?.name ?? `Medicine ${batch.medicine_id}`} <span className="mono">· {batch.batch_id ?? batch.batch_number}</span></strong><span>{facility?.name ?? `Facility ${batch.facility_id}`} · {batch.qty_units ?? batch.quantity} units</span></div><span className="expiry-days">{days} days</span></div>})}{expiry.length === 0 && <div className="empty-state">No unexpired batches are available.</div>}</Card></div>
  </>;
}

function Inventory({ data, search, setSearch, filter, setFilter, offline, notify, user, refresh }: { data: NetworkData; search: string; setSearch: (s: string) => void; filter: string; setFilter: (s: string) => void; offline: boolean; notify: (s: string) => void; user: ApiUser; refresh: () => Promise<void> }) {
  const [lane, setLane] = useState("All counts");
  const [queue, setQueue] = useState<StockEventInput[]>([]);
  const [queueLoaded, setQueueLoaded] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState("");
  const [issues, setIssues] = useState<Array<{ id: number; facility_id: number; medicine_id: number; iri: number; lane: string; risk_score: number }>>([]);
  const [countLoading, setCountLoading] = useState(false);
  const [countError, setCountError] = useState("");
  useEffect(() => { const saved = window.localStorage.getItem("pulse-offline-queue"); if (saved) { try { const parsed: unknown = JSON.parse(saved); if (Array.isArray(parsed)) setQueue(parsed as StockEventInput[]); } catch { window.localStorage.removeItem("pulse-offline-queue"); } } setQueueLoaded(true); }, []);
  useEffect(() => { if (queueLoaded) window.localStorage.setItem("pulse-offline-queue", JSON.stringify(queue)); }, [queue, queueLoaded]);
  const rows = stockViews(data);
  const filtered = rows.filter(row => (filter === "All facilities" || row.facility === filter) && `${row.facility} ${row.medicine} ${row.batch}`.toLowerCase().includes(search.toLowerCase()));
  const runCount = async () => { setCountLoading(true); setCountError(""); try { const result = await api.integrityRun(undefined, user); setIssues(result.issues); await refresh(); } catch (error) { setCountError(error instanceof Error ? error.message : "Integrity check failed"); } finally { setCountLoading(false); } };
  const queueScan = () => { const stock = data.stock[0]; if (!stock) { setSyncError("Load a live stockcard before queueing a scan."); return; } const timestamp = new Date(); const event: StockEventInput = { event_key: `offline-${timestamp.getTime()}-${Math.random().toString(36).slice(2, 8)}`, stockcard_id: `${stock.facility_id}-${stock.medicine_id}`, facility_id: stock.facility_id, medicine_id: stock.medicine_id, event_timestamp: timestamp.toISOString(), effective_date: timestamp.toISOString().slice(0, 10), event_type: "offline_cycle_scan", qty_units: 0 }; setQueue(current => [...current, event]); setSyncError(""); notify("Cycle scan queued locally for idempotent sync."); };
  const syncQueue = async () => { if (!queue.length) return; setSyncing(true); setSyncError(""); try { await Promise.all(queue.map(event => api.ingestEvent(event, user))); setQueue([]); await refresh(); notify("Offline event queue synchronized."); } catch (error) { setSyncError(error instanceof Error ? error.message : "Queue synchronization failed; events remain stored locally."); } finally { setSyncing(false); } };
  const counts = ["count_now", "quick_verify", "auto_adjust"] as const;
  const laneItems = lane === "All counts" ? issues : issues.filter(item => item.lane === ({ "To count": "count_now", "In review": "quick_verify", "Verified": "auto_adjust" } as Record<string, string>)[lane]);
  const facilityMap = new Map(data.facilities.map(f => [f.id, f.name]));
  const medicineMap = new Map(data.medicines.map(m => [m.id, m.name]));
  const nearExpiry = data.batches.filter(b => !b.is_expired && (new Date(b.expiry_date).getTime() - Date.now()) / 86400000 < 30).length;
  return <><div className="metric-grid metric-grid-three"><Metric label="Active stockcards" value={String(data.stock.length)} detail={`Across ${data.facilities.length} facilities`} icon={<Package size={17} />} /><Metric label="Batches near expiry" value={String(nearExpiry)} detail="Within the next 30 days" icon={<Timer size={17} />} tone="amber" /><Metric label="Offline event queue" value={String(queue.length).padStart(2, "0")} detail={offline || queue.length > 0 ? <span className="warning-text">{offline ? "Waiting for connection" : "Local demo queue"}</span> : <span className="positive">Queue empty</span>} icon={<History size={17} />} tone={offline || queue.length > 0 ? "amber" : "green"} /></div>
    <Card className="table-card"><div className="table-toolbar"><div><h3>Stock ledger</h3><p>Batch-level visibility from the live API</p></div><div className="toolbar-actions"><label className="search-field"><Search size={15} /><input placeholder="Search inventory…" value={search} onChange={e => setSearch(e.target.value)} /></label><select className="filter-select" value={filter} onChange={e => setFilter(e.target.value)}><option>All facilities</option>{data.facilities.map(f => <option key={f.id}>{f.name}</option>)}</select></div></div><div className="table-scroll"><table><thead><tr><th>FACILITY / BATCH</th><th>MEDICINE</th><th>ON HAND</th><th>DAILY USE</th><th>STOCK COVER</th><th>EXPIRY DATE</th><th>STATUS</th></tr></thead><tbody>{filtered.map(row => <tr key={`${row.facilityId}-${row.medicineId}-${row.batch}`}><td><div className="primary-cell">{row.facility}</div><div className="secondary-cell mono">{row.code} · {row.batch}</div></td><td>{row.medicine}</td><td className="mono tabular">{row.onHand.toLocaleString()}</td><td className="mono tabular">{row.dailyUse}</td><td><div className="cover-cell"><div className="cover-meter"><i className={row.cover < 3 ? "meter-red" : row.cover < 14 ? "meter-amber" : "meter-green"} style={{ width: `${Math.min(100, row.cover / 30 * 100)}%` }} /></div><b className={`mono ${row.cover < 3 ? "text-red" : ""}`}>{row.cover.toFixed(1)} d</b></div></td><td className="mono">{row.expiry}</td><td><Badge tone={row.status === "Healthy" ? "green" : row.status === "Watch" ? "amber" : "red"}>{row.status}</Badge></td></tr>)}{filtered.length === 0 && <tr><td colSpan={7} className="empty-state">{data.stock.length ? "No inventory matches these filters." : "No live inventory records are available."}</td></tr>}</tbody></table></div><div className="table-bottom"><span>Showing <b>{filtered.length}</b> of {rows.length} batch rows</span><span>{filtered.length ? "Live stockcard and batch records" : "Clear search or facility filters to see records"}</span></div></Card>
    <div className="inventory-bottom"><Card className="cycle-card slide-up delay-100"><div className="card-topline"><div><div className="eyebrow">FIELD OPERATIONS</div><h3>Three-lane cycle count</h3></div><Button variant="outline" size="sm" onClick={runCount} disabled={countLoading || !data.stock.length}>{countLoading ? "Checking…" : "Run integrity check"}</Button></div>{countError && <p className="error-message" role="alert">{countError}</p>}<div className="lane-tabs">{["All counts", "To count", "In review", "Verified"].map((value, index) => <button key={value} className={lane === value ? "lane-active" : ""} onClick={() => setLane(value)}>{value}<span>{index === 0 ? issues.length : issues.filter(item => item.lane === counts[index - 1]).length}</span></button>)}</div><div className="count-lanes">{counts.map((kind, index) => { const label = ["TO COUNT", "IN REVIEW", "AUTO-ADJUSTED"][index]; const visible = laneItems.filter(item => lane === "All counts" ? item.lane === kind : true); return <div className="count-lane" key={kind}><div className="lane-title"><span className={`lane-dot ${index === 0 ? "lane-blue" : index === 1 ? "lane-amber" : "lane-green"}`} />{label}<b>{visible.length.toString().padStart(2, "0")}</b></div>{visible.map(item => <div className="count-card" key={item.id}><strong>{facilityMap.get(item.facility_id) ?? `Facility ${item.facility_id}`}</strong><span>{medicineMap.get(item.medicine_id) ?? `Medicine ${item.medicine_id}`} · IRI {item.iri > 0 ? "+" : ""}{item.iri}</span><small>Risk {Math.round(item.risk_score * 100)}%</small></div>)}</div>; })}</div>{issues.length === 0 && <div className="empty-state">Run an integrity check to populate the count lanes from physical-count records.</div>}</Card><Card className="sync-card slide-up delay-150"><div className="card-topline"><div><div className="eyebrow">LOCAL-FIRST SYNC</div><h3>Offline event queue</h3></div><div className={`sync-status ${offline ? "sync-offline" : ""}`}><span className="live-dot" />{offline ? "Offline" : "Online"}</div></div><div className="sync-illustration"><div className="sync-cloud"><Database size={22} /></div><div className="sync-path"><span /><span /><span /></div><div className="sync-device"><Package size={20} /></div></div><p>{offline ? `${queue.length} events are queued on this device.` : queue.length > 0 ? `${queue.length} locally stored events are ready to sync.` : "No offline events are pending."}</p><Button variant="outline" className="full-button" onClick={offline ? queueScan : syncQueue} disabled={syncing || (!offline && queue.length === 0)}>{offline ? <><Plus size={14} /> Simulate scan event</> : <><History size={14} /> {syncing ? "Synchronizing…" : "Sync queued events"}</>}</Button>{syncError && <p className="error-message" role="alert">{syncError}</p>}<small className="storage-note">Queued events persist locally and use event-key idempotency on sync.</small></Card></div></>;
}

function Forecasts({ notify, user, data }: { notify: (s: string) => void; user: ApiUser; data: NetworkData }) {
  const [range, setRange] = useState("14 days");
  const [forecast, setForecast] = useState<ForecasterResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const chartData = forecast?.series[0]?.points.map((point, index) => {
    const all = forecast.series.map(series => series.points[index]).filter(Boolean);
    return { day: point.period.slice(5), low: all.reduce((sum, row) => sum + row.p10, 0), p50: all.reduce((sum, row) => sum + row.p50, 0), high: all.reduce((sum, row) => sum + row.p99, 0) };
  }) ?? [];
  const runForecast = async () => { setLoading(true); setError(""); try { const result = await api.forecasterRun({ horizon_days: Number.parseInt(range, 10) }, user); setForecast(result); notify(`Forecast loaded from /api/v1/forecaster/run (${result.fallback_source}).`); } catch (cause) { const message = cause instanceof Error ? cause.message : "Forecast request failed."; setError(message); } finally { setLoading(false); } };
  const regimes = forecast?.series ?? [];
  const expiryWaste = regimes.reduce((sum, row) => sum + row.fefo_waste_units_14d, 0);
  return <><div className="metric-grid slide-up"><Metric label="Forecast series" value={forecast ? String(forecast.series.length) : "—"} detail={forecast ? `${forecast.horizon_days}-day horizon` : "Run a live forecast"} icon={<Gauge size={17} />} tone="green" /><Metric label="Demand regimes" value={forecast ? String(new Set(regimes.map(r => r.model)).size) : "—"} detail="ADI / CV² classifier" icon={<Activity size={17} />} tone="blue" /><Metric label="14-day expiry exposure" value={forecast ? `${expiryWaste} units` : "—"} detail={forecast ? "FEFO waste estimate" : "Run a live forecast"} icon={<Timer size={17} />} tone="amber" /><Metric label="Near-expiry batches" value={String(data.batches.filter(b => !b.is_expired && (new Date(b.expiry_date).getTime() - Date.now()) / 86400000 < 14).length)} detail="From live batch ledger" icon={<Truck size={17} />} tone="blue" /></div>
    <Card className="forecast-card slide-up"><div className="chart-header"><div><div className="eyebrow">NETWORK DEMAND</div><h3>{range} demand forecast</h3><p className="card-subtitle">Units per day · P10–P99 interval{forecast ? ` · ${forecast.fallback_used ? `fallback: ${forecast.fallback_source}` : "live model"} · refreshed ${new Date(forecast.generated_at).toLocaleTimeString()}` : " · no live result loaded"}</p></div><div className="chart-controls"><div className="segmented">{["14 days", "30 days", "90 days"].map(value => <button className={range === value ? "selected" : ""} key={value} onClick={() => setRange(value)}>{value}</button>)}</div><Button onClick={runForecast} disabled={loading}><Zap size={14} />{loading ? "Running…" : "Run forecast"}</Button></div></div>{error && <p className="error-message" role="alert">{error}</p>}<div className="forecast-legend"><span><i className="legend-dot blue" />P50 median</span><span><i className="legend-band" />P10–P99 confidence interval</span></div><div className="recharts-wrap">{chartData.length ? <ResponsiveContainer width="100%" height={300}><ComposedChart data={chartData} margin={{ top: 16, right: 16, left: -14, bottom: 0 }}><defs><linearGradient id="confidence" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#38bdf8" stopOpacity={0.15} /><stop offset="100%" stopColor="#38bdf8" stopOpacity={0.015} /></linearGradient></defs><CartesianGrid stroke="#ffffff0d" vertical={false} /><XAxis dataKey="day" stroke="#5f6d80" tickLine={false} axisLine={false} tick={{ fontSize: 11 }} /><YAxis stroke="#5f6d80" tickLine={false} axisLine={false} tick={{ fontSize: 11 }} /><Tooltip contentStyle={{ background: "#101a29", border: "1px solid #28364a", borderRadius: 10, color: "#e5edf6", fontSize: 12 }} /><Area dataKey="high" type="monotone" stroke="none" fill="url(#confidence)" /><Area dataKey="low" type="monotone" stroke="none" fill="#080d16" /><Line dataKey="p50" name="P50" type="monotone" stroke="#38bdf8" strokeWidth={2.5} dot={false} /></ComposedChart></ResponsiveContainer> : <div className="empty-state">Run the forecaster to load live quantiles. No sample curve is substituted.</div>}</div><div className="forecast-footer"><span>Canonical forecast endpoint <code>/api/v1/forecaster/run</code></span><span>{forecast ? `${forecast.series.length} series · ${forecast.fallback_source}` : "Waiting for request"}</span></div></Card>
    <div className="forecast-lower"><Card className="regime-card slide-up delay-100"><div className="card-topline"><div><div className="eyebrow">DEMAND CLASSIFICATION</div><h3>SKU regime map</h3></div></div><div className="regime-table"><div className="regime-row regime-head"><span>MEDICINE / FACILITY</span><span>ADI</span><span>CV²</span><span>MODEL</span><span>HISTORY</span></div>{regimes.map(row=><div className="regime-row" key={`${row.facility_id}-${row.medicine_id}`}><strong>{row.medicine_code} · {row.facility_code}</strong><span className="mono">{row.adi.toFixed(2)}</span><span className="mono">{row.cv2.toFixed(2)}</span><Badge tone={row.model.includes("intermittent") ? "amber" : row.model === "district_prior" ? "blue" : "green"}>{row.model.replaceAll("_", " ")}</Badge><span>{row.history_days} d</span></div>)}{regimes.length === 0 && <div className="empty-state">Run a forecast to populate regimes.</div>}</div></Card><Card className="expiry-risk-card slide-up delay-150"><div className="card-topline"><div><div className="eyebrow">FEFO RISK · NEXT 14 DAYS</div><h3>Expiry exposure</h3></div><Badge tone="amber">{data.batches.length} batches</Badge></div><div className="risk-total"><strong className="mono">{forecast ? `${expiryWaste} units` : "—"}</strong><span>forecast at-risk units</span></div><div className="risk-meter"><i style={{ width: `${forecast ? Math.min(100, expiryWaste) : 0}%` }} /></div><div className="risk-caption"><span>{data.batches.length} batch records</span><span>FEFO estimate from model</span></div></Card></div></>;
}

function Transfers({ data, search, setSearch, setModal, setProposal, setBlocked, notify, refresh }: { data: NetworkData; search: string; setSearch: (s: string) => void; setModal: (v: "signoff" | "confirm" | null) => void; setProposal: (proposal: TransferProposal | null) => void; setBlocked: (transfer: TransferRecord | null) => void; notify: (s: string) => void; refresh: () => Promise<void> }) {
  const [status, setStatus] = useState("All proposals");
  const facilities = new Map(data.facilities.map(f => [f.id, f.name]));
  const medicines = new Map(data.medicines.map(m => [m.id, m.name]));
  const proposals = data.optimizer?.transfers ?? [];
  const candidates = proposals.filter(p => (status === "All proposals" || p.status === status) && `${p.transfer_id} ${p.medicine_code} ${p.to_code}`.toLowerCase().includes(search.toLowerCase()));
  const whyNot = data.optimizer?.why_not_log ?? [];
  const critical = proposals.find(p => (data.stock.find(s => s.facility_id === p.to_id && s.medicine_id === p.medicine_id)?.cover_days ?? 99) < 3);
  const statusTone = (value: string): "green" | "amber" | "red" | "blue" | "neutral" => value === "ready" ? "green" : value === "blocked" ? "red" : value === "proposed" ? "blue" : "amber";
  return <><div className="transfer-summary slide-up"><div><span className="summary-icon icon-red"><AlertTriangle size={17} /></span><span><small>{critical ? "URGENT · PROPOSAL" : "OPTIMIZER STATUS"}</small><strong>{critical ? `${critical.medicine_code} · ${facilities.get(critical.to_id) ?? critical.to_code}` : `${proposals.length} eligible proposals`}</strong><em>{data.optimizer ? `14-day plan · ${data.optimizer.solver}` : "No optimizer response loaded"}</em></span></div><Button onClick={() => void refresh()} disabled={!data.facilities.length}><Zap size={14} /> Re-run optimizer</Button></div>
    <div className="table-card glass-card slide-up"><div className="table-toolbar"><div><h3>MILP transfer proposals</h3><p>Whole-pack allocations · snapshot <span className="mono">{data.optimizer?.snapshot_id ?? "—"}</span></p></div><div className="toolbar-actions"><label className="search-field"><Search size={15} /><input placeholder="Search proposals…" value={search} onChange={e => setSearch(e.target.value)} /></label><select className="filter-select" value={status} onChange={e => setStatus(e.target.value)}>{["All proposals", "proposed", "ready", "needs_review", "blocked"].map(value => <option key={value}>{value}</option>)}</select></div></div><div className="table-scroll"><table className="transfers-table"><thead><tr><th>PROPOSAL</th><th>ROUTE</th><th>MEDICINE</th><th>PACKS</th><th>TRANSIT</th><th>BATCH</th><th>STATUS</th><th /></tr></thead><tbody>{candidates.map(p=><tr key={p.transfer_id}><td className="mono">{p.transfer_id}</td><td><div className="route-cell"><span>{facilities.get(p.from_id) ?? p.from_code}</span><ArrowRight size={13} /><strong>{facilities.get(p.to_id) ?? p.to_code}</strong></div></td><td>{medicines.get(p.medicine_id) ?? p.medicine_code}</td><td className="mono tabular">{p.packs} <span className="muted">({p.qty_units})</span></td><td className="mono">{p.transit_days} d</td><td className="mono">{p.batch_id ?? "—"}</td><td><Badge tone={statusTone(p.status)}>{p.status.replaceAll("_", " ")}</Badge></td><td><button className="text-button" onClick={() => { setProposal(p); setBlocked(null); setModal("confirm"); }}>Review <ArrowRight size={13} /></button></td></tr>)}{candidates.length === 0 && <tr><td colSpan={8} className="empty-state">{proposals.length ? "No proposals match these filters." : "No eligible whole-pack proposals were returned."}</td></tr>}</tbody></table></div><div className="table-bottom"><span>{candidates.length} of {proposals.length} proposals · run <span className="mono">{data.optimizer?.milp_run_timestamp ?? "—"}</span></span><span>{data.optimizer?.solver ?? "Optimizer unavailable"}</span></div></div>
    <div className="transfer-lower"><Card className="whynot-card slide-up delay-100"><div className="card-topline"><div><div className="eyebrow">EXPLAINABILITY</div><h3>Why not allocated?</h3></div><Badge tone="neutral">WhyNotLog · {whyNot.length}</Badge></div><p className="card-subtitle">Structured policy and optimization rejections from the latest run.</p><div className="whynot-list">{whyNot.slice(0, 8).map(item=><div className="whynot-row" key={item.candidate_id}><span className="whynot-id mono">{item.reason_code}</span><span><strong>{item.from_id} → {item.to_id} · {medicines.get(item.medicine_id) ?? `Medicine ${item.medicine_id}`}</strong><small>{item.explanation}</small></span><Badge tone={item.reason_code.includes("cold_chain") || item.reason_code.includes("license") ? "red" : "amber"}>{item.constraint.replaceAll("_", " ")}</Badge></div>)}{whyNot.length === 0 && <div className="empty-state">No rejected candidate routes in the latest optimizer run.</div>}</div></Card><Card className="approval-card slide-up delay-150"><div className="card-topline"><div><div className="eyebrow">CONTROLLED OVERRIDE</div><h3>Two-person sign-off</h3></div><span className="approval-lock"><Shield size={16} /></span></div><p>Policy-blocked transfers need two distinct officer or admin approvals. Persisted blocked proposals are listed here.</p>{data.transfers.filter(t => t.state === "blocked").length ? data.transfers.filter(t => t.state === "blocked").map(t => <div className="approver-row" key={t.transfer_id}><span>{t.transfer_id}</span><strong>Awaiting two approvals</strong><Button variant="outline" size="sm" onClick={() => { setBlocked(t); setProposal(null); setModal("signoff"); }}>Review</Button></div>) : <div className="empty-state">No persisted policy-blocked transfers.</div>}</Card></div></>;
}

function Governance({ data, notify, refresh }: { data: NetworkData; notify: (s: string) => void; refresh: () => Promise<void> }) {
  const facilityNames = new Map(data.facilities.map(f => [f.id, f.name]));
  const pending = data.transfers.filter(t => ["pending", "needs_review", "blocked"].includes(t.state)).length;
  const creditTotal = data.credits.reduce((sum, row) => sum + row.amount, 0);
  return <><div className="metric-grid slide-up"><Metric label="Audit events loaded" value={String(data.audit.length)} detail="Latest 500 immutable records" icon={<FileClock size={17} />} tone="blue" /><Metric label="Donor credit ledger" value={`₹${creditTotal.toLocaleString("en-IN")}`} detail={`${data.credits.length} persisted entries`} icon={<Database size={17} />} tone="green" /><Metric label="Pending approvals" value={String(pending).padStart(2, "0")} detail="From persisted transfers" icon={<Users size={17} />} tone="amber" /><Metric label="Policy compliance" value="—" detail="No compliance ratio endpoint" icon={<ShieldCheck size={17} />} tone="green" /></div>
    <div className="governance-grid"><Card className="donor-card slide-up"><div className="card-topline"><div><div className="eyebrow">REPLENISHMENT BACKSTOP</div><h3>Donor credit ledger</h3></div><Button variant="outline" size="sm" onClick={() => void refresh()}><History size={14} /> Refresh</Button></div><p className="card-subtitle">Persisted replenishment credits and obligations.</p><div className="donor-balance"><div><small>NETWORK CREDIT ENTRIES</small><strong className="mono">₹{creditTotal.toLocaleString("en-IN")}</strong></div><span>{data.credits.length} ledger rows</span></div><div className="donor-ledger"><div className="ledger-head"><span>FACILITY / PROGRAM</span><span>ENTRY</span><span>BALANCE AFTER</span><span>TYPE</span></div>{data.credits.map(row=><div className="ledger-row" key={row.id}><span><strong>{facilityNames.get(row.facility_id ?? -1) ?? `Facility ${row.facility_id ?? "—"}`}</strong><small>{row.reason}</small></span><span className="mono">₹{row.amount.toLocaleString("en-IN")}</span><span className="mono">₹{row.balance_after.toLocaleString("en-IN")}</span><Badge tone="green">{row.entry_type}</Badge></div>)}{data.credits.length === 0 && <div className="empty-state">No replenishment credit entries have been recorded.</div>}</div></Card>
      <Card className="audit-card slide-up delay-100"><div className="card-topline"><div><div className="eyebrow">IMMUTABLE RECORD</div><h3>Audit log</h3></div><button className="icon-plain" onClick={() => void refresh()} aria-label="Refresh audit records"><Filter size={15} /></button></div><div className="audit-summary"><span><i className="live-dot" />Append-only records</span><span className="mono">{data.audit.length} EVENTS</span></div><div className="audit-list">{data.audit.slice(0, 10).map(item=><div className="audit-event" key={item.id}><div className="audit-icon audit-blue"><FileClock size={14} /></div><div className="audit-copy"><strong>{item.action.replaceAll("_", " ")}</strong><span>{item.target_type ?? "system"} {item.target_id ?? ""} · {item.reason_code ?? "No reason code"}</span><small className="mono">{item.actor_id} · {item.actor_role}</small></div><time className="mono">{new Date(item.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time></div>)}{data.audit.length === 0 && <div className="empty-state">No audit entries are available.</div>}</div></Card></div><Card className="execution-gate"><div className="gate-mark"><ShieldCheck size={20} /></div><div className="gate-copy"><div className="eyebrow">SAFE EXECUTION GATE</div><h3>Confirmed actions are recorded with context</h3><p>Live Copilot actions require explicit confirmation and retain their snapshot and MILP run timestamp.</p><div className="gate-tags"><span><Check size={13} /> Role-checked</span><span><Check size={13} /> Snapshot-stamped</span><span><Check size={13} /> Audit-logged</span></div></div><Button variant="outline" onClick={() => notify("Use the Ask Pulse drawer to submit a confirmed action.")}>Review execution policy <ArrowRight size={14} /></Button></Card></>;
}

function Simulation({ notify, user, backendOnline }: { notify: (s: string) => void; user: ApiUser; backendOnline: boolean }) {
  const [running, setRunning] = useState(false);
  const [scenario, setScenario] = useState<"monsoon" | "supplier_delay" | "demand_surge" | "cold_chain_loss">("monsoon");
  const [routeReduction, setRouteReduction] = useState(35);
  const [demandSurge, setDemandSurge] = useState(20);
  const [report, setReport] = useState<ChaosReplayResult | null>(null);
  const [error, setError] = useState("");
  const authorized = user.role === "district_officer" || user.role === "admin";
  const runReplay = async () => {
    if (!backendOnline || !authorized) return;
    setRunning(true);
    setError("");
    try {
      const result = await api.chaosReplay({
        seed: 42,
        scenario,
        route_capacity_reduction: routeReduction,
        demand_surge_percent: demandSurge,
      }, user);
      setReport(result);
      notify(`30-day replay ${result.run_id.slice(0, 8)} completed; timeout fallback was ${result.forecast.timeout_fallback_used ? "served" : "not needed"}.`);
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
    const blob = new Blob([contents], { type: kind === "json" ? "application/json" : "text/markdown" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `chaos-30d-${report.run_id}.${kind === "json" ? "json" : "md"}`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  const avoided = report ? Object.values(report.benchmark.stockout_days_avoided_by_ven).reduce((sum, count) => sum + count, 0) : null;
  const policyTransfers = report?.benchmark.policy.whole_pack_transfers;
  const benchmarkChart = report
    ? report.benchmark.policy.service_level_by_day.map((value, index) => ({ day: String(index + 1).padStart(2, "0"), high: value, x: report.benchmark.naive.service_level_by_day[index] ?? 0 }))
    : [];
  return <>
    <div className="simulation-banner slide-up">
      <div className="simulation-symbol"><FlaskConical size={20} /></div>
      <div><Badge tone="blue">SILENT SHADOW MODE</Badge><h3>Decisions are simulated, never dispatched</h3>
        <p>Run the seeded 30-day replay against a zero-stock reorder baseline. The simulation uses a shared seed and never changes stock ledger balances.</p></div>
      <Button disabled={running || !backendOnline || !authorized} onClick={runReplay}><Zap size={15} />{running ? "Replaying…" : "Run 30-day replay"}</Button>
    </div>
    <div className="metric-grid slide-up">
      <Metric label="Stockout days avoided" value={avoided === null ? "—" : `${avoided >= 0 ? "+" : ""}${avoided}`} detail={report ? "Policy minus naive, all VEN tiers" : "Run replay for measured result"} icon={<ShieldCheck size={17} />} tone="green" />
      <Metric label="Whole-pack transfers" value={policyTransfers === undefined ? "—" : String(policyTransfers)} detail={report ? "Policy replay dispatches" : "No live transfers are made"} icon={<ArrowLeftRight size={17} />} tone="blue" />
      <Metric label="Expiry waste prevented" value={report ? `${report.expiry_waste_prevented_units} units` : "—"} detail={report ? "FEFO policy vs. naive baseline" : "Run replay for measured result"} icon={<Timer size={17} />} tone="green" />
      <Metric label="Unapproved policy breaches" value={report ? String(report.policy_breaches.unapproved) : "—"} detail={report ? "Replay gate result" : "Expected to remain zero"} icon={<HeartPulse size={17} />} tone="green" />
    </div>
    <div className="simulation-grid">
      <Card className="simulation-chart-card slide-up">
        <div className="card-topline"><div><div className="eyebrow">BENCHMARK · 30 DAYS</div><h3>Network service level</h3></div>
          <div className="chart-legend"><span><i className="legend-dot blue" />MILP policy</span><span><i className="legend-dot red" />Naive baseline</span></div></div>
        <p className="card-subtitle">The paired replay compares the same daily demand sequence and random seed.</p>
        <div className="recharts-wrap"><ResponsiveContainer width="100%" height={286}><LineChart data={benchmarkChart} margin={{ top: 16, right: 12, left: -14, bottom: 0 }}>
          <CartesianGrid stroke="#ffffff0d" vertical={false} /><XAxis dataKey="day" stroke="#5f6d80" tickLine={false} axisLine={false} tick={{ fontSize: 11 }} />
          <YAxis domain={[60, 100]} stroke="#5f6d80" tickLine={false} axisLine={false} tick={{ fontSize: 11 }} />
          <Tooltip contentStyle={{ background: "#101a29", border: "1px solid #28364a", borderRadius: 10, color: "#e5edf6", fontSize: 12 }} />
          <Line dataKey="high" name="MILP policy" type="monotone" stroke="#38bdf8" strokeWidth={2.3} dot={false} />
          <Line dataKey="x" name="Naive baseline" type="monotone" stroke="#fb7185" strokeWidth={1.8} strokeDasharray="4 5" dot={false} />
        </LineChart></ResponsiveContainer></div>
        {report && <div className="replay-summary"><span>Replay <code>{report.run_id.slice(0, 12)}</code></span><span>Period <code>{report.period.start} — {report.period.end}</code></span><span>Forecast fallback <b>{report.forecast.fallback_source}</b></span></div>}
      </Card>
      <Card className="scenario-card slide-up delay-100">
        <div className="card-topline"><div><div className="eyebrow">DISRUPTION SCENARIOS</div><h3>What-if controls</h3></div><Settings2 size={17} className="muted-icon" /></div>
        <label className="field-label">Scenario<select value={scenario} onChange={e => setScenario(e.target.value as typeof scenario)}>
          <option value="monsoon">Monsoon route disruption</option><option value="supplier_delay">Supplier delay · 14 days</option>
          <option value="demand_surge">Demand surge</option><option value="cold_chain_loss">Cold-chain capacity loss</option>
        </select></label>
        <div className="scenario-control"><div><span>Route capacity reduction</span><b className="mono">{routeReduction}%</b></div>
          <input aria-label="Route capacity reduction" type="range" value={routeReduction} onChange={e => setRouteReduction(Number(e.target.value))} min="0" max="80" /></div>
        <div className="scenario-control"><div><span>Demand surge</span><b className="mono">{demandSurge}%</b></div>
          <input aria-label="Demand surge" type="range" value={demandSurge} onChange={e => setDemandSurge(Number(e.target.value))} min="0" max="100" /></div>
        <div className="scenario-callout"><AlertTriangle size={15} /><span>One seed is shared by policy and baseline; route and demand sliders are applied to this replay.</span></div>
        {!authorized && <small className="warning-text">Choose a District Officer or Admin role to run a replay.</small>}
        {!backendOnline && <small className="warning-text">Connect the backend to run the benchmark.</small>}
        {error && <p className="error-message" role="alert">{error}</p>}
        <Button variant="outline" className="full-button" disabled={running || !backendOnline || !authorized} onClick={runReplay}>
          <FlaskConical size={14} />{running ? "Running benchmark…" : "Run seeded what-if replay"}
        </Button>
        {report && <div className="replay-downloads"><Button variant="ghost" size="sm" onClick={() => download("json")}><Download size={14} /> JSON report</Button>
          <Button variant="ghost" size="sm" onClick={() => download("markdown")}><Download size={14} /> Markdown report</Button></div>}
      </Card>
    </div>
    {report && <Card className="replay-report slide-up">
      <div className="card-topline"><div><div className="eyebrow">REPRODUCIBLE BENCHMARK · SEED {report.seed}</div><h3>30-day chaos replay results</h3></div><Badge tone={report.policy_breaches.unapproved === 0 ? "green" : "red"}>{report.policy_breaches.unapproved} unapproved breaches</Badge></div>
      <div className="replay-summary"><span>Audit completeness <b>{report.audit_log_completeness.percent}%</b></span><span>Expiry waste prevented <b>{report.expiry_waste_prevented_units} units</b></span><span>Alerts generated <b>{Object.values(report.alert_disposition_funnel).reduce((sum, entry) => sum + entry.generated, 0)}</b></span></div>
      <div className="ven-results">{(["V", "E", "N"] as const).map(tier => <div key={tier}><span>{tier === "V" ? "Vital" : tier === "E" ? "Essential" : "Non-essential"}</span><b className="mono">{report.benchmark.stockout_days_avoided_by_ven[tier] ?? 0} days avoided</b></div>)}</div>
    </Card>}
  </>;
}
function Copilot({ onClose, notify, user, runId, snapshotId, milpTimestamp }: { onClose: () => void; notify: (s: string) => void; user: ApiUser; runId: string; snapshotId: string; milpTimestamp: string }) {
  const [question, setQuestion] = useState("");
  const [action, setAction] = useState<"query" | "what_if">("query");
  const [scenario, setScenario] = useState<"monsoon" | "supplier_delay" | "demand_surge" | "cold_chain_loss">("monsoon");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim() || busy) return;
    if (!runId || !snapshotId || !milpTimestamp) { setError("A live optimizer run is required before asking the Copilot."); return; }
    if (action !== "query" && !confirmed) { setError("Check the confirmation box before running a what-if action."); return; }
    setBusy(true); setError(""); setAnswer("");
    try {
      const result = await api.copilotQuery({ query: question.trim(), action, run_id: runId,
        confirmed, ...(action === "what_if" ? { scenario } : {}) }, user);
      setAnswer(result.answer);
      notify(action === "query" ? "Copilot response loaded." : "Confirmed what-if completed and audited.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Copilot request failed."); }
    finally { setBusy(false); }
  };
  return <aside className="copilot-drawer"><div className="copilot-header"><div className="copilot-brand"><div className="copilot-spark"><Sparkles size={16} /></div><span><strong>Pulse assistant</strong><small>API connected · snapshot locked</small></span></div><button className="icon-plain" aria-label="Close assistant" onClick={onClose}><PanelRightClose size={18} /></button></div>
    <div className="copilot-context"><Database size={14} /><span>Snapshot <b className="mono">{snapshotId || "Not available"}</b><small className="mono">MILP run {milpTimestamp || "Not available"}</small></span></div>
    <div className="copilot-messages"><div className="suggested-questions"><small>QUICK QUESTIONS</small>{["Summarize network risk", "Which forecast fallback was used?", "Explain the current proposal"].map(q=><button key={q} onClick={() => setQuestion(q)}>{q}<ArrowUpRight size={13} /></button>)}</div>{answer && <div className="assistant-reply"><Sparkles size={13} />{answer}</div>}{error && <p className="error-message" role="alert">{error}</p>}</div>
    <form className="copilot-input" onSubmit={submit}><label className="field-label">Request type<select value={action} onChange={event => setAction(event.target.value as typeof action)}><option value="query">Read-only query</option><option value="what_if">What-if simulation</option></select></label>{action === "what_if" && <><label className="field-label">Scenario<select value={scenario} onChange={event => setScenario(event.target.value as typeof scenario)}><option value="monsoon">Monsoon</option><option value="supplier_delay">Supplier delay</option><option value="demand_surge">Demand surge</option><option value="cold_chain_loss">Cold-chain loss</option></select></label><label className="confirm-checkbox"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /><span>I confirm this snapshot-stamped what-if action.</span></label></>}<input placeholder="Ask about this snapshot…" value={question} onChange={event => setQuestion(event.target.value)} /><Button type="submit" disabled={busy || !question.trim() || (action !== "query" && !confirmed)}>{busy ? "Working…" : action === "query" ? "Ask" : "Confirm & run"}<ArrowRight size={14} /></Button></form>
  </aside>;
}

function Dialog({ type, proposal, blockedTransfer, optimizerRunId, user, demoMode, onClose, onDone }: { type: "signoff" | "confirm"; proposal: TransferProposal | null; blockedTransfer: TransferRecord | null; optimizerRunId: string; user: ApiUser; demoMode: boolean; onClose: () => void; onDone: (message: string) => Promise<void> }) {
  const [checked, setChecked] = useState(false);
  const [approverA, setApproverA] = useState("user_dist_1");
  const [approverB, setApproverB] = useState("user_admin_1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const distinct = approverA !== approverB;
  const canOverride = user.role === "district_officer" || user.role === "admin";
  const reasonCode = (() => { try { return JSON.parse(blockedTransfer?.reason ?? "{}").reason_code ?? ""; } catch { return ""; } })();
  const run = async () => {
    if (!checked) return;
    setBusy(true); setError("");
    try {
      if (type === "confirm") {
        if (!proposal) throw new Error("Choose a live optimizer proposal before confirming a transfer.");
        if (!optimizerRunId) throw new Error("The optimizer run is missing; refresh proposals before confirming.");
        const transfer = await api.createTransfer({ from_facility_id: proposal.from_id, to_facility_id: proposal.to_id,
          medicine_id: proposal.medicine_id, quantity: proposal.qty_units, packs: proposal.packs,
          batch_id: proposal.batch_id, optimizer_run_id: optimizerRunId, proposal_id: proposal.transfer_id,
          reason: `Confirmed optimizer proposal ${proposal.transfer_id}` }, user);
        await api.approveTransfer(transfer.transfer_id, "confirmed_optimizer_proposal", user);
        await onDone(`Transfer ${transfer.transfer_id} created and approved.`);
      } else {
        if (!blockedTransfer) throw new Error("Choose a persisted policy-blocked transfer.");
        if (!demoMode && !canOverride) throw new Error("A District Officer or Admin account is required to approve this policy override.");
        if (demoMode && !distinct) throw new Error("Two different users must sign off.");
        if (!["cold_chain_route", "recipient_cold_chain", "controlled_license"].includes(reasonCode)) throw new Error("The transfer has no recognized policy reason to override.");
        if (demoMode) {
          const first = roleOptions.find(option => option.id === approverA);
          const second = roleOptions.find(option => option.id === approverB);
          if (!first || !second) throw new Error("Both authorized approver identities must be selected.");
          const waiting = await api.overridePolicy(blockedTransfer.transfer_id, reasonCode, first);
          if (waiting.status !== "awaiting_second_approval") throw new Error("First approval did not enter the expected pending state.");
          const completed = await api.overridePolicy(blockedTransfer.transfer_id, reasonCode, second);
          await onDone(completed.status === "approved" ? `Transfer ${blockedTransfer.transfer_id} approved with two distinct sign-offs.` : "Second sign-off was not completed.");
        } else {
          const result = await api.overridePolicy(blockedTransfer.transfer_id, reasonCode, user);
          await onDone(result.status === "approved"
            ? `Transfer ${blockedTransfer.transfer_id} approved with two distinct sign-offs.`
            : `Approval recorded. A second authorized user must sign in and review transfer ${blockedTransfer.transfer_id}.`);
        }
      }
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Action failed."); }
    finally { setBusy(false); }
  };
  return <div className="dialog-overlay" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <button className="dialog-close" onClick={onClose} aria-label="Close"><X size={17} /></button>
      <div className={`dialog-icon ${type === "signoff" ? "dialog-amber" : "dialog-blue"}`}>{type === "signoff" ? <ShieldAlert size={20} /> : <ArrowLeftRight size={20} />}</div>
      <div className="eyebrow">{type === "signoff" ? "DUAL AUTHORIZATION" : "TRANSFER CONFIRMATION"}</div>
      <h2 id="dialog-title">{type === "signoff" ? "Review policy override" : "Confirm whole-pack transfer"}</h2>
      <p>{type === "signoff"
        ? demoMode
          ? "Two distinct demo identities will approve this recorded policy exception."
          : "This records one approval from your signed-in account. A second authorized user must sign in and review separately."
        : proposal
          ? `Confirm ${proposal.packs} packs (${proposal.qty_units} units) from ${proposal.from_code} to ${proposal.to_code}.`
          : "Select a current optimizer proposal before confirming a transfer."}</p>
      <div className="dialog-detail">
        <div><span>PROPOSAL</span><b className="mono">{type === "signoff" ? blockedTransfer?.transfer_id ?? "—" : proposal?.transfer_id ?? "—"}</b></div>
        <div><span>SNAPSHOT ID</span><b className="mono">{proposal?.snapshot_id ?? blockedTransfer?.snapshot_id ?? "—"}</b></div>
        <div><span>MILP RUN</span><b className="mono">{proposal?.milp_run_timestamp ?? blockedTransfer?.milp_run_id ?? "—"}</b></div>
        <div><span>POLICY REASON / QUANTITY</span><b className="mono">{type === "signoff" ? reasonCode || "No reason code" : proposal ? `${proposal.packs} packs · ${proposal.qty_units} units` : "No proposal"}</b></div>
      </div>
      {type === "signoff" && demoMode && <div className="signoff-approvers">
        <label>APPROVER 1<select value={approverA} onChange={event => setApproverA(event.target.value)}>{roleOptions.filter(option => option.role !== "pharmacist").map(option => <option key={option.id} value={option.id}>{option.id} · {option.label}</option>)}</select></label>
        <label>APPROVER 2<select value={approverB} onChange={event => setApproverB(event.target.value)}>{roleOptions.filter(option => option.role !== "pharmacist").map(option => <option key={option.id} value={option.id}>{option.id} · {option.label}</option>)}</select></label>
        {!distinct && <small>Approvers must be two different users.</small>}
      </div>}
      {type === "signoff" && !demoMode && !canOverride && <p className="warning-text">A District Officer or Admin account is required to sign off.</p>}
      <label className="confirm-checkbox"><input type="checkbox" checked={checked} onChange={event => setChecked(event.target.checked)} /><span>{type === "signoff" ? "I reviewed this policy exception and authorize this approval." : "I reviewed the route, batch, and whole-pack quantity; proceed with the API action."}</span></label>
      {error && <p className="error-message" role="alert">{error}</p>}
      <div className="dialog-actions">
        <Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button disabled={!checked || busy || (type === "confirm" && !proposal) || (type === "signoff" && (!blockedTransfer || (demoMode && !distinct) || (!demoMode && !canOverride)))} onClick={run}>{busy ? "Submitting…" : type === "signoff" ? demoMode ? "Record two approvals" : "Record approval" : "Confirm & approve"} <ArrowRight size={14} /></Button>
      </div>
      <div className="dialog-foot mono">confirmed=True · live backend request · {user.id}</div>
    </section>
  </div>;
}
