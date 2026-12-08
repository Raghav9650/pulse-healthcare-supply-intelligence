import {
  ArrowLeftRight,
  BarChart3,
  Boxes,
  FlaskConical,
  LayoutDashboard,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import type { ApiUser, UserRole } from "@/lib/api";

export type PageKey =
  "overview" | "inventory" | "forecasts" | "transfers" | "governance" | "simulation";

export type DisplayRole = ApiUser & { label: string; initials: string };
export type StockStatus = "Healthy" | "Watch" | "Critical";

export const NAV_ITEMS: {
  key: PageKey;
  label: string;
  href: string;
  icon: LucideIcon;
  group: "Workspace" | "Operations";
}[] = [
  {
    key: "overview",
    label: "Command overview",
    href: "/",
    icon: LayoutDashboard,
    group: "Workspace",
  },
  { key: "inventory", label: "Inventory", href: "/inventory", icon: Boxes, group: "Workspace" },
  { key: "forecasts", label: "Forecasts", href: "/forecasts", icon: BarChart3, group: "Workspace" },
  {
    key: "transfers",
    label: "Transfers",
    href: "/transfers",
    icon: ArrowLeftRight,
    group: "Operations",
  },
  {
    key: "governance",
    label: "Governance",
    href: "/governance",
    icon: ShieldCheck,
    group: "Operations",
  },
  {
    key: "simulation",
    label: "Chaos replay",
    href: "/simulation",
    icon: FlaskConical,
    group: "Operations",
  },
];

export const ROLE_OPTIONS: DisplayRole[] = [
  { id: "user_pharma_1", role: "pharmacist", label: "Pharmacist", initials: "PH" },
  { id: "user_dist_1", role: "district_officer", label: "District officer", initials: "DO" },
  { id: "user_admin_1", role: "admin", label: "Admin · Regional", initials: "AD" },
  { id: "user_admin_2", role: "admin", label: "Admin · National", initials: "AN" },
];

export const PAGE_META: Record<PageKey, { title: string; subtitle: string; kicker: string }> = {
  overview: {
    title: "Command overview",
    subtitle: "A clear view of medicine availability across your network.",
    kicker: "Tuesday, 08 December 2026",
  },
  inventory: {
    title: "Inventory ledger",
    subtitle: "Trace stock, batches and cycle counts across every facility.",
    kicker: "STOCK INTELLIGENCE",
  },
  forecasts: {
    title: "Demand forecasts",
    subtitle: "Signals for the next 30 days, with uncertainty made visible.",
    kicker: "PLANNING & REPLENISHMENT",
  },
  transfers: {
    title: "Transfer workspace",
    subtitle: "Whole-pack recommendations, ranked by urgency and impact.",
    kicker: "NETWORK BALANCING",
  },
  governance: {
    title: "Governance & audit",
    subtitle: "Transparent decisions, verified approvals and donor obligations.",
    kicker: "TRUST & ACCOUNTABILITY",
  },
  simulation: {
    title: "Resilience replay",
    subtitle: "Stress-test distribution plans against realistic disruptions.",
    kicker: "SHADOW MODE · 30 DAYS",
  },
};

/** Stock-cover bands shared by every dashboard view. */
export const COVER_THRESHOLDS = { critical: 3, watch: 14 } as const;
export const DEFAULT_COVER_WINDOW = 30;
export const DEFAULT_REPLAY_SEED = 42;
export const FORECAST_EXPIRY_WINDOW_DAYS = 14;
export const HEALTH_POLL_INTERVAL_MS = 10_000;
export const NEAR_EXPIRY_WINDOW_DAYS = 30;
export const NETWORK_REQUEST_CONCURRENCY = 2;

export const APPROVER_ROLES: ReadonlySet<UserRole> = new Set(["district_officer", "admin"]);
export const POLICY_REASON_CODES = [
  "cold_chain_route",
  "recipient_cold_chain",
  "controlled_license",
] as const;

export function coverStatus(coverDays: number): StockStatus {
  if (coverDays < COVER_THRESHOLDS.critical) return "Critical";
  if (coverDays < COVER_THRESHOLDS.watch) return "Watch";
  return "Healthy";
}

export function facilityRiskLabel(rows: { cover: number }[]): "Action" | "Watch" | "Healthy" {
  if (rows.some((row) => row.cover < COVER_THRESHOLDS.critical)) return "Action";
  if (rows.some((row) => row.cover < COVER_THRESHOLDS.watch)) return "Watch";
  return "Healthy";
}

export function isAuthorizedApprover(role: UserRole): boolean {
  return APPROVER_ROLES.has(role);
}
