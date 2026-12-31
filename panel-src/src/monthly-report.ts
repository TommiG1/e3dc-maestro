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
}

export interface MonthlyReportPayload {
  months: string[];
  reports: Record<string, MonthlyReport>;
}

type Unit = "eur" | "kwh" | "pct" | "signedPct" | "ct";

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
  return running ? "monthlyReportFailed" : "monthlyReportLoadFailed";
}

export const fetchMonthlyReport = (hass: Hass): Promise<MonthlyReportPayload> =>
  hass.callWS<MonthlyReportPayload>({ type: "e3dc_maestro/monthly_report_get", lang: reportLang(hass) });

export const runMonthlyReport = (hass: Hass, month: string): Promise<MonthlyReportPayload> =>
  hass.callWS<MonthlyReportPayload>({ type: "e3dc_maestro/monthly_report_run", month, lang: reportLang(hass) });

const reportLang = (hass: Hass): "de" | "en" => ((hass.language || "de").startsWith("de") ? "de" : "en");
