import type { Hass } from "./entities";
import type { Key } from "./i18n";

export type AuditStatus = "ok" | "change" | "tidy" | "choose" | "info" | "skipped";

export interface AuditNumbers {
  net: number;
  import: number;
  export: number;
  autarky: number;
  cycles: number;
  curtailed: number;
}

/** Yearly price of each reserve level, winter and summer separately. Both parts add up. */
export interface AuditReserve {
  levels: number[];
  winter: number[];
  summer: number[];
  winter_hours: number[];
  summer_hours: number[];
  now: [number, number];
}

export interface AuditStep {
  id: string;
  wish: boolean;
  title: string;
  text: string;
  gain: string;
  changes: { key: string; label: string; value: string }[];
}

export interface AuditResult {
  created: string;
  days: number;
  full_year: boolean;
  euro: boolean;
  headline: string;
  lead: string;
  notes: string[];
  now?: AuditNumbers | null;
  combined?: AuditNumbers | null;
  steps: AuditStep[];
  reserve: AuditReserve | null;
  areas: { id: string; title: string; checks: { id: string; title: string; status: AuditStatus; text: string }[] }[];
  method: string;
}

export interface AuditPayload {
  running: boolean;
  progress: number;
  error: string | null;
  result: AuditResult | null;
}

export const STATUS_LABEL: Record<AuditStatus, Key> = {
  ok: "auditOk",
  change: "auditChange",
  tidy: "auditTidy",
  choose: "auditChoose",
  info: "auditInfo",
  skipped: "auditSkipped",
};

/** Slider position closest to a reserve in percent. */
export const nearestLevel = (levels: readonly number[], percent: number): number =>
  levels.reduce((best, level, i) => (Math.abs(level - percent) < Math.abs(levels[best] - percent) ? i : best), 0);

export const reservePrice = (r: AuditReserve, winter: number, summer: number): number =>
  Math.max(0, r.winter[winter] + r.summer[summer]);

const auditLang = (hass: Hass): "de" | "en" => ((hass.language || "de").startsWith("de") ? "de" : "en");

export const fetchAudit = (hass: Hass): Promise<AuditPayload> =>
  hass.callWS<AuditPayload>({ type: "e3dc_maestro/audit_get", lang: auditLang(hass) });

export const runAudit = (hass: Hass): Promise<AuditPayload> =>
  hass.callWS<AuditPayload>({ type: "e3dc_maestro/audit_run", lang: auditLang(hass) });
