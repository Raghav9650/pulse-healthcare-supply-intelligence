"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowUpRight,
  Bell,
  CheckCircle2,
  ChevronRight,
  CircleHelp,
  Database,
  Download,
  Factory,
  HeartPulse,
  Menu,
  MoreHorizontal,
  Plus,
  Shield,
  Sparkles,
  X,
} from "lucide-react";
import { Button, Skeleton } from "@/components/ui/primitives";
import { IdentityMenu } from "@/components/dashboard/IdentityMenu";
import { Overview } from "@/components/dashboard/Overview";
import { Copilot } from "@/components/dashboard/Copilot";
import { Dialog } from "@/components/dashboard/Dialog";
import { Forecasts } from "@/components/dashboard/Forecasts";
import { Governance } from "@/components/dashboard/Governance";
import { Inventory } from "@/components/dashboard/Inventory";
import { Simulation } from "@/components/dashboard/Simulation";
import { Transfers } from "@/components/dashboard/Transfers";
import { NAV_ITEMS, PAGE_META, type PageKey } from "@/lib/constants";
import type { TransferProposal, TransferRecord } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import { useAuthSession } from "@/hooks/useAuthSession";
import { useNetwork } from "@/hooks/useNetwork";

export default function CommandCenter() {
  const pathname = usePathname();
  const router = useRouter();
  const page: PageKey = NAV_ITEMS.find((n) => n.href === pathname)?.key ?? "overview";
  const [role, setRole] = useState(0);
  const {
    demoMode,
    authReady,
    authConfigured,
    authenticatedUser,
    accountEmail,
    authError,
    activeRole,
    activeName,
  } = useAuthSession(role);
  const [offline, setOffline] = useState(false);
  const [copilot, setCopilot] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All facilities");
  const [modal, setModal] = useState<"signoff" | "confirm" | null>(null);
  const [selectedProposal, setSelectedProposal] = useState<TransferProposal | null>(null);
  const [selectedBlocked, setSelectedBlocked] = useState<TransferRecord | null>(null);
  const noticeTimer = useRef<number | null>(null);
  const {
    network,
    networkLoading,
    networkError,
    lastRefreshAt,
    backendOnline,
    streamStatus,
    snapshotId,
    refreshNetwork,
  } = useNetwork({ activeRole, authReady, authenticatedUser, demoMode, offline });
  const pageInfo = PAGE_META[page];
  const notify = (message: string) => {
    setNotice(message);
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current);
    noticeTimer.current = window.setTimeout(() => {
      setNotice("");
      noticeTimer.current = null;
    }, 3200);
  };

  const signOut = async () => {
    const client = getSupabaseClient();
    if (!client) return;
    const { error } = await client.auth.signOut({ scope: "local" });
    if (error) notify(`Could not sign out: ${error.message}`);
    else router.replace("/login");
  };

  useEffect(
    () => () => {
      if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current);
    },
    [],
  );

  if (!authReady) return <main className="auth-message">Checking your sign-in…</main>;
  if (!demoMode && !authConfigured) {
    return (
      <main className="auth-message">
        <h1>Sign-in is not configured</h1>
        <p>Set the Supabase project URL and publishable key, then reload Pulse.</p>
        <Link href="/login">Open sign-in</Link>
      </main>
    );
  }
  if (!demoMode && !authenticatedUser)
    return <main className="auth-message">{authError || "Redirecting to sign-in…"}</main>;

  return (
    <div className="app-shell">
      <div className="bg-mesh" />
      <aside className={`sidebar ${mobileNav ? "sidebar-open" : ""}`}>
        <Link className="brand" href="/" onClick={() => setMobileNav(false)}>
          <span className="brand-mark">
            <HeartPulse size={19} strokeWidth={2.2} />
          </span>
          <span className="brand-copy">
            <strong>
              pulse<span>.</span>
            </strong>
            <small>PUBLIC HEALTH LOGISTICS</small>
          </span>
        </Link>
        <div
          className="network-switch"
          title="Connected network: Karnataka regional command (single-network demo)"
        >
          <span className="network-icon">
            <Factory size={16} />
          </span>
          <span>
            <strong>Karnataka Network</strong>
            <small>Regional command</small>
          </span>
          <span className="network-status" aria-label="Live network">
            <span className="live-dot" />
            Live
          </span>
        </div>
        <nav className="side-nav" aria-label="Main navigation">
          {["Workspace", "Operations"].map((group) => (
            <div className="nav-group" key={group}>
              <div className="nav-label">{group}</div>
              {NAV_ITEMS.filter((n) => n.group === group).map(
                ({ key, label, href, icon: Icon }) => (
                  <Link
                    key={key}
                    href={href}
                    onClick={() => setMobileNav(false)}
                    className={`nav-link ${page === key ? "active" : ""}`}
                  >
                    <Icon size={17} strokeWidth={1.8} />
                    <span>{label}</span>
                    {key === "transfers" && <span className="nav-count">3</span>}
                  </Link>
                ),
              )}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-divider" />
          <Link href="/governance" className="nav-link">
            <CircleHelp size={17} />
            <span>Help & documentation</span>
            <ArrowUpRight size={14} className="link-end" />
          </Link>
          <div className="profile-mini">
            <div className="avatar">{activeRole.initials}</div>
            <div className="profile-copy">
              <strong>{activeName}</strong>
              <span>{activeRole.label}</span>
            </div>
            <MoreHorizontal size={18} />
          </div>
          <div className="sidebar-version">
            <span
              className={`live-dot ${backendOnline === false ? "offline-dot" : backendOnline === null ? "status-pending" : ""}`}
            />{" "}
            {backendOnline === true
              ? "API connected"
              : backendOnline === false
                ? "API offline"
                : "Checking API"}{" "}
            <span className="mono">v0.9.4</span>
          </div>
        </div>
      </aside>
      {mobileNav && (
        <button
          className="mobile-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileNav(false)}
        />
      )}
      <main className="main-shell">
        <header className="topbar">
          <div className="topbar-left">
            <Button
              variant="ghost"
              size="icon"
              className="mobile-menu"
              aria-expanded={mobileNav}
              aria-label={mobileNav ? "Close navigation" : "Open navigation"}
              onClick={() => setMobileNav(!mobileNav)}
            >
              <Menu size={18} />
            </Button>
            <div className="breadcrumb">
              <span>Workspace</span>
              <ChevronRight size={14} />
              <strong>{pageInfo.title}</strong>
            </div>
          </div>
          <div className="topbar-actions">
            <div className="telemetry">
              <span
                className={`live-dot ${streamStatus === "live" ? "" : streamStatus === "connecting" ? "status-pending" : "offline-dot"}`}
              />
              <span>
                {streamStatus === "live"
                  ? "Live stream"
                  : streamStatus === "paused"
                    ? "Offline simulation"
                    : streamStatus === "connecting"
                      ? "Connecting stream"
                      : streamStatus === "reconnecting"
                        ? "Reconnecting stream"
                        : "Stream offline"}
              </span>
            </div>
            <div className="topbar-separator" />
            <Button
              variant={offline ? "danger" : "outline"}
              size="sm"
              className="offline-toggle"
              aria-pressed={offline}
              onClick={() => setOffline(!offline)}
            >
              <span className={offline ? "offline-dot" : ""} />
              {offline ? "Offline mode" : "Simulate offline"}
            </Button>
            <div className="topbar-separator" />
            <div className="snapshot-pill">
              <Database size={14} />
              <span className="mono">{snapshotId}</span>
              <span className="snapshot-run mono">
                {network.optimizer?.milp_run_timestamp ?? "Optimizer not run"}
              </span>
            </div>
            <div className="topbar-separator" />
            <div className="backend-status">
              <span
                className={`live-dot ${backendOnline === false ? "offline-dot" : backendOnline === null ? "status-pending" : ""}`}
              />
              <span
                style={{
                  color:
                    backendOnline === true
                      ? "#4ade80"
                      : backendOnline === false
                        ? "#ef4444"
                        : "#94a3b8",
                  fontSize: "10px",
                }}
              >
                {backendOnline === true
                  ? "API connected"
                  : backendOnline === false
                    ? "API offline"
                    : "Checking API…"}
              </span>
            </div>
            <div className="topbar-separator" />
            <IdentityMenu
              demoMode={demoMode}
              role={role}
              activeRole={activeRole}
              accountEmail={accountEmail}
              onRoleChange={setRole}
              onSignOut={() => void signOut()}
            />
            <Button
              variant="ghost"
              size="icon"
              className="notification-button"
              aria-label="Notifications"
              onClick={() => notify("You’re all caught up.")}
            >
              <Bell size={17} />
              <i />
            </Button>
          </div>
        </header>
        <div className="content-wrap">
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                <span className="eyebrow-line" />
                {pageInfo.kicker}
              </div>
              <h1>{pageInfo.title}</h1>
              <p>{pageInfo.subtitle}</p>
            </div>
            <div className="heading-actions">
              {page === "overview" && (
                <>
                  <Button
                    variant="outline"
                    onClick={() =>
                      notify("Choose a facility and medicine to export a ledger snapshot.")
                    }
                  >
                    <Download size={15} /> Export report
                  </Button>
                  <Button
                    onClick={() => {
                      setSelectedProposal(network.optimizer?.transfers[0] ?? null);
                      setSelectedBlocked(null);
                      setModal("confirm");
                    }}
                  >
                    <Plus size={16} /> New transfer
                  </Button>
                </>
              )}
            </div>
          </div>
          {networkLoading && (
            <div className="data-state" role="status">
              <Skeleton className="data-skeleton" /> Loading live network data…
            </div>
          )}
          {backendOnline === false && (
            <div className="data-state" role="status">
              Backend unavailable. Live data is not shown; reconnect the API to load this view.
            </div>
          )}
          {networkError && (
            <div className="error-message data-error" role="alert">
              Some live data could not be loaded: {networkError}
              <button onClick={() => void refreshNetwork()}>Retry</button>
            </div>
          )}
          {page === "overview" && (
            <Overview
              data={network}
              setModal={setModal}
              setProposal={setSelectedProposal}
              notify={notify}
            />
          )}
          {page === "inventory" && (
            <Inventory
              data={network}
              search={search}
              setSearch={setSearch}
              filter={filter}
              setFilter={setFilter}
              offline={offline}
              notify={notify}
              user={activeRole}
              refresh={refreshNetwork}
            />
          )}
          {page === "forecasts" && <Forecasts notify={notify} user={activeRole} data={network} />}
          {page === "transfers" && (
            <Transfers
              data={network}
              search={search}
              setSearch={setSearch}
              setModal={setModal}
              setProposal={setSelectedProposal}
              setBlocked={setSelectedBlocked}
              refresh={refreshNetwork}
            />
          )}
          {page === "governance" && (
            <Governance data={network} notify={notify} refresh={refreshNetwork} />
          )}
          {page === "simulation" && (
            <Simulation
              notify={notify}
              user={activeRole}
              backendOnline={backendOnline === true && !offline}
            />
          )}
          <footer className="page-footer">
            <span>
              <Shield size={13} /> Live API data ·{" "}
              {demoMode ? "simulated demo identity" : "authenticated account"}
            </span>
            <span>
              {lastRefreshAt
                ? `Last refreshed ${lastRefreshAt.toLocaleTimeString()}`
                : "Not synchronized"}{" "}
              <span className="footer-separator">·</span>{" "}
              <button onClick={() => void refreshNetwork()} disabled={networkLoading}>
                Refresh now
              </button>
            </span>
          </footer>
        </div>
      </main>
      <button
        className={`copilot-trigger ${copilot ? "copilot-trigger-open" : ""}`}
        onClick={() => setCopilot(!copilot)}
        aria-label={copilot ? "Close Pulse assistant" : "Open Pulse assistant"}
      >
        {copilot ? (
          <X size={19} />
        ) : (
          <>
            <Sparkles size={17} />
            <span>Ask Pulse</span>
          </>
        )}
      </button>
      {copilot && (
        <Copilot
          onClose={() => setCopilot(false)}
          notify={notify}
          user={activeRole}
          runId={network.optimizer?.run_id ?? ""}
          snapshotId={snapshotId}
          milpTimestamp={network.optimizer?.milp_run_timestamp ?? ""}
        />
      )}
      {notice && (
        <div className="toast">
          <CheckCircle2 size={16} />
          {notice}
        </div>
      )}
      {modal && (
        <Dialog
          type={modal}
          proposal={selectedProposal}
          blockedTransfer={selectedBlocked}
          optimizerRunId={network.optimizer?.run_id ?? ""}
          user={activeRole}
          demoMode={demoMode}
          onClose={() => setModal(null)}
          onDone={async (message) => {
            setModal(null);
            notify(message);
            await refreshNetwork();
          }}
        />
      )}
    </div>
  );
}
