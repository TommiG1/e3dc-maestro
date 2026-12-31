import type { Hass } from "./entities";
import type { Key } from "./i18n";

export type ReportValues = Record<string, number | null | undefined>;

export interface MonthlyReport {
  month: string;
  partial: boolean;
  created: string;
  days_covered: number;
  days_total: number;
  values: ReportValues;
  previous: { month: string; values: ReportValues } | null;
  year_ago: { month: string; values: ReportValues } | null;
  findings: { id: string; weight: number }[];
  text: { title: string; headline: string; summary: string[]; findings: string[] };
  analysis?: { facts: Record<string, number>; daily: ReportDay[] };
  /** Checked AI text with Maestro's figures filled in. */
  ai?: AiReport | null;
  /** Everything the AI service would receive for this month. */
  prompt?: string | null;
}

export interface ReportDay {
  day: string;
  cost: number;
  grid: number;
  car: number;
  soc: number | null;
}

export interface AiReport {
  lang: string;
  created: string;
  headline: string;
  intro: string;
  sections: { id: string; title: string; text: string }[];
  steps: string[];
  skips: string | null;
  outlook: string;
  question: string;
}

export interface MonthlyReportPayload {
  months: string[];
  ai?: { available: boolean; running: boolean; entities: { id: string; name: string }[] };
  reports: Record<string, MonthlyReport>;
}

type Unit = "eur" | "eur0" | "kwh" | "pct" | "signedPct" | "ct";

/** Table rows in display order. Rows without a value are left out. */
export const REPORT_ROWS: readonly { key: string; label: Key; unit: Unit }[] = [
  { key: "net", label: "monthlyReportNet", unit: "eur" },
  { key: "cost", label: "monthlyReportCost", unit: "eur" },
  { key: "revenue", label: "monthlyReportRevenue", unit: "eur" },
  { key: "avg_price", label: "monthlyReportAvgPrice", unit: "ct" },
  { key: "savings", label: "monthlyReportSavings", unit: "eur" },
  { key: "wear", label: "monthlyReportWear", unit: "eur" },
  { key: "autarky", label: "monthlyReportAutarky", unit: "pct" },
  { key: "consumption", label: "monthlyReportConsumption", unit: "kwh" },
  { key: "pv", label: "monthlyReportPv", unit: "kwh" },
  { key: "import", label: "monthlyReportImport", unit: "kwh" },
  { key: "export", label: "monthlyReportExport", unit: "kwh" },
  { key: "charge", label: "monthlyReportCharge", unit: "kwh" },
  { key: "discharge", label: "monthlyReportDischarge", unit: "kwh" },
  { key: "grid_to_battery", label: "monthlyReportGridToBattery", unit: "kwh" },
  { key: "wallbox", label: "monthlyReportWallbox", unit: "kwh" },
  { key: "forecast_deviation", label: "monthlyReportForecast", unit: "signedPct" },
];

export function formatReportValue(value: number | null | undefined, unit: Unit, lang: string): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "–";
  const n = (v: number, digits: number, signed = false) =>
    v.toLocaleString(lang || "de", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
      signDisplay: signed ? "exceptZero" : "auto",
    });
  switch (unit) {
    case "eur":
      return `${n(value, 2)} €`;
    case "eur0":
      return `${n(value, 0)} €`;
    case "ct":
      return `${n(value * 100, 1)} ct/kWh`;
    case "kwh":
      return `${n(value, Math.abs(value) < 10 ? 1 : 0)} kWh`;
    case "signedPct":
      return `${n(value, 0, true)} %`;
    default:
      return `${n(value, 0)} %`;
  }
}

/** The month picked by the user, else the newest finished report, else the last full month. */
export function shownMonth(payload: MonthlyReportPayload, picked?: string): string {
  if (picked && payload.months.includes(picked)) return picked;
  const finished = payload.months.find((month) => payload.reports[month] && !payload.reports[month].partial);
  return finished ?? payload.months[1] ?? payload.months[0];
}

export const monthName = (month: string, lang: string): string =>
  new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1, 1).toLocaleDateString(lang || "de", {
    month: "long",
    year: "numeric",
  });

export function monthlyReportError(err: unknown, running: boolean): Key {
  const code = (err as { code?: unknown } | null)?.code;
  if (code === "no_data") return "monthlyReportNoData";
  if (code === "unauthorized") return "monthlyReportForbidden";
  if (code === "ai_unavailable") return "aiReportUnavailable";
  if (code === "ai_busy") return "aiReportRunning";
  if (code === "ai_invalid") return "aiReportInvalid";
  if (code === "ai_failed" || code === "ai_disabled") return "aiReportFailed";
  return running ? "monthlyReportFailed" : "monthlyReportLoadFailed";
}

export const fetchMonthlyReport = (hass: Hass): Promise<MonthlyReportPayload> =>
  hass.callWS<MonthlyReportPayload>({ type: "e3dc_maestro/monthly_report_get", lang: reportLang(hass) });

export const runMonthlyReport = (hass: Hass, month: string): Promise<MonthlyReportPayload> =>
  hass.callWS<MonthlyReportPayload>({ type: "e3dc_maestro/monthly_report_run", month, lang: reportLang(hass) });

export const runAiReport = (hass: Hass, month: string): Promise<MonthlyReportPayload> =>
  hass.callWS<MonthlyReportPayload>({ type: "e3dc_maestro/monthly_report_ai", month, lang: reportLang(hass) });

/** From this much energy a day counts as a car day. Same limit as in energy_analysis.py. */
export const CAR_DAY_KWH = 5;

/** Points for the battery line in a 100 x 100 box. A missing day ends the line and starts a new one. */
export function socLines(daily: readonly ReportDay[]): string[] {
  const step = 100 / Math.max(1, daily.length - 1);
  const lines: string[][] = [[]];
  daily.forEach((d, i) => {
    if (d.soc === null) lines.push([]);
    else lines[lines.length - 1].push(`${(i * step).toFixed(2)},${(100 - d.soc).toFixed(2)}`);
  });
  return lines.filter((line) => line.length > 1).map((line) => line.join(" "));
}

const reportLang = (hass: Hass): "de" | "en" => ((hass.language || "de").startsWith("de") ? "de" : "en");
