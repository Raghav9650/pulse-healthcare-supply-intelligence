export const medicines = ["Medicine X", "Medicine Y", "Medicine Z"] as const;
export const facilities = [
  { id: "FAC-001", name: "Central Medical Store", area: "Bengaluru Urban", code: "A" },
  { id: "FAC-014", name: "North District Hospital", area: "Yelahanka", code: "B" },
  { id: "FAC-027", name: "Community Health Centre", area: "Devanahalli", code: "C" },
];
export type StockRow = { facility: string; code: string; medicine: string; onHand: number; dailyUse: number; cover: number; expiry: string; batch: string; status: "Healthy" | "Watch" | "Critical" };
export const stock: StockRow[] = [
  { facility: "Central Medical Store", code: "FAC-001", medicine: "Medicine X", onHand: 1840, dailyUse: 92, cover: 20, expiry: "2027-08-14", batch: "BN-24-0081", status: "Healthy" },
  { facility: "Central Medical Store", code: "FAC-001", medicine: "Medicine Y", onHand: 620, dailyUse: 74, cover: 8, expiry: "2027-02-19", batch: "BN-24-0116", status: "Watch" },
  { facility: "Central Medical Store", code: "FAC-001", medicine: "Medicine Z", onHand: 980, dailyUse: 48, cover: 20, expiry: "2027-06-02", batch: "BN-24-0139", status: "Healthy" },
  { facility: "North District Hospital", code: "FAC-014", medicine: "Medicine X", onHand: 218, dailyUse: 82, cover: 2.7, expiry: "2027-01-28", batch: "BN-24-0092", status: "Critical" },
  { facility: "North District Hospital", code: "FAC-014", medicine: "Medicine Y", onHand: 710, dailyUse: 42, cover: 17, expiry: "2027-03-22", batch: "BN-24-0141", status: "Healthy" },
  { facility: "North District Hospital", code: "FAC-014", medicine: "Medicine Z", onHand: 304, dailyUse: 38, cover: 8, expiry: "2026-12-17", batch: "BN-24-0074", status: "Watch" },
  { facility: "Community Health Centre", code: "FAC-027", medicine: "Medicine X", onHand: 940, dailyUse: 52, cover: 18, expiry: "2027-07-09", batch: "BN-24-0150", status: "Healthy" },
  { facility: "Community Health Centre", code: "FAC-027", medicine: "Medicine Y", onHand: 186, dailyUse: 63, cover: 3, expiry: "2026-12-12", batch: "BN-24-0068", status: "Critical" },
  { facility: "Community Health Centre", code: "FAC-027", medicine: "Medicine Z", onHand: 520, dailyUse: 35, cover: 15, expiry: "2027-04-28", batch: "BN-24-0122", status: "Healthy" },
];
export const trend = [
  { day: "01", x: 85, y: 64, z: 75, low: 42, high: 98 }, { day: "03", x: 79, y: 61, z: 74, low: 40, high: 96 },
  { day: "05", x: 71, y: 60, z: 71, low: 38, high: 94 }, { day: "07", x: 67, y: 55, z: 70, low: 36, high: 92 },
  { day: "09", x: 58, y: 53, z: 67, low: 34, high: 90 }, { day: "11", x: 52, y: 49, z: 64, low: 31, high: 88 },
  { day: "13", x: 47, y: 46, z: 62, low: 30, high: 86 }, { day: "15", x: 41, y: 42, z: 59, low: 27, high: 84 },
  { day: "17", x: 36, y: 39, z: 55, low: 24, high: 82 }, { day: "19", x: 31, y: 36, z: 53, low: 22, high: 79 },
  { day: "21", x: 27, y: 33, z: 50, low: 19, high: 77 }, { day: "23", x: 22, y: 30, z: 48, low: 17, high: 74 },
];
export const proposals = [
  { id: "TR-2026-0418", from: "Central Medical Store", to: "North District Hospital", medicine: "Medicine X", quantity: 480, packs: 4, cover: "2.7 → 8.5 days", score: "0.94", state: "Ready" },
  { id: "TR-2026-0417", from: "Central Medical Store", to: "Community Health Centre", medicine: "Medicine Y", quantity: 360, packs: 3, cover: "3.0 → 8.7 days", score: "0.89", state: "Needs review" },
  { id: "TR-2026-0413", from: "North District Hospital", to: "Community Health Centre", medicine: "Medicine Z", quantity: 120, packs: 1, cover: "8.0 → 11.4 days", score: "0.72", state: "Blocked" },
];
export const activity = [
  { icon: "check", title: "Cycle count verified", detail: "Medicine X · North District Hospital", time: "09:42", color: "green" },
  { icon: "arrow", title: "Transfer proposal generated", detail: "TR-2026-0418 · 4 whole packs", time: "09:18", color: "blue" },
  { icon: "alert", title: "Expiry risk identified", detail: "Medicine Y · Batch BN-24-0068", time: "08:56", color: "amber" },
  { icon: "upload", title: "Offline events synchronized", detail: "12 events · 0 conflicts", time: "08:14", color: "green" },
];
