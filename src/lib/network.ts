import type {
  AlertRecord,
  AuditLogRecord,
  BatchRecord,
  CreditLedgerRecord,
  Facility,
  Medicine,
  OptimizerResult,
  StockRecord,
  TransferRecord,
} from "@/lib/api";
import { coverStatus, type StockStatus } from "@/lib/constants";

export type NetworkData = {
  facilities: Facility[];
  medicines: Medicine[];
  stock: StockRecord[];
  batches: BatchRecord[];
  transfers: TransferRecord[];
  alerts: AlertRecord[];
  audit: AuditLogRecord[];
  credits: CreditLedgerRecord[];
  optimizer: OptimizerResult | null;
};

export function createEmptyNetwork(): NetworkData {
  return {
    facilities: [],
    medicines: [],
    stock: [],
    batches: [],
    transfers: [],
    alerts: [],
    audit: [],
    credits: [],
    optimizer: null,
  };
}

export type StockView = {
  facility: string;
  facilityId: number;
  code: string;
  medicine: string;
  medicineId: number;
  onHand: number;
  dailyUse: number;
  cover: number;
  expiry: string;
  batch: string;
  status: StockStatus;
};

/** Flatten stockcards into one row per unexpired batch (FEFO order). */
export function buildStockViews(data: NetworkData): StockView[] {
  const rows: StockView[] = [];
  const facilities = new Map(data.facilities.map((row) => [row.id, row]));
  const medicines = new Map(data.medicines.map((row) => [row.id, row]));

  for (const stock of data.stock) {
    const facility = facilities.get(stock.facility_id);
    const medicine = medicines.get(stock.medicine_id);
    if (!facility || !medicine) continue;

    const batches = data.batches
      .filter(
        (row) =>
          row.facility_id === stock.facility_id &&
          row.medicine_id === stock.medicine_id &&
          !row.is_expired,
      )
      .sort((a, b) => a.expiry_date.localeCompare(b.expiry_date));
    const entries = batches.length ? batches : [null];

    for (const batch of entries) {
      const onHand = batch ? (batch.qty_units ?? batch.quantity) : stock.on_hand;
      const cover = stock.daily_use > 0 ? onHand / stock.daily_use : 0;
      rows.push({
        facility: facility.name,
        facilityId: facility.id,
        code: facility.facility_code,
        medicine: medicine.name,
        medicineId: medicine.id,
        onHand,
        dailyUse: stock.daily_use,
        cover,
        expiry: batch?.expiry_date.slice(0, 10) ?? "—",
        batch: batch?.batch_id ?? batch?.batch_number ?? "No batch",
        status: coverStatus(cover),
      });
    }
  }

  return rows;
}

export type BadgeTone = "green" | "amber" | "red" | "blue" | "neutral";

export function proposalStatusTone(value: string): BadgeTone {
  if (value === "ready") return "green";
  if (value === "blocked") return "red";
  if (value === "proposed") return "blue";
  return "amber";
}

export function stockStatusTone(status: StockStatus): BadgeTone {
  if (status === "Healthy") return "green";
  if (status === "Watch") return "amber";
  return "red";
}
