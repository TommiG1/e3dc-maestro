import type { Hass } from "./entities";

export type TariffKind = "fixed" | "dynamic";

export interface TariffReplayCandidate {
  key: string;
  name: string;
  kind: TariffKind;
  energy_price_eur_kwh?: number;
  markup_eur_kwh?: number;
  base_fee_eur_month: number;
  modul3: boolean;
  feed_in_price_eur_kwh?: number;
}

export interface TariffReplayCurrent extends TariffReplayCandidate {
  price_sensor?: string | null;
  use_actual_prices?: boolean;
}

export interface TariffReplayTariffResult {
  key: string;
  name: string;
  kind: TariffKind;
  cost_real_flows_eur: number;
  cost_maestro_eur: number;
  monthly_real_flows_eur: number[];
  monthly_maestro_eur: number[];
  grid_charge_kwh: number;
  extra_cycles: number;
  missing_price_hours?: number;
  feed_in_price_eur_kwh?: number;
  import_real_eur?: number;
  feed_in_real_eur?: number;
  base_fee_eur?: number;
  import_maestro_eur?: number;
  feed_in_maestro_eur?: number;
  monthly_import_real_eur?: number[];
  monthly_feed_in_real_eur?: number[];
  monthly_import_maestro_eur?: number[];
  monthly_feed_in_maestro_eur?: number[];
  savings_real_flows_vs_current_eur: number;
  savings_maestro_vs_current_eur: number;
}

export interface BillParts {
  imported: number;
  credited: number;
  base: number;
  net: number;
}

const finite = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);

/** Annual receipt for one tariff. Missing on results saved before the split existed. */
export function billParts(row: TariffReplayTariffResult, simulated: boolean): BillParts | undefined {
  const imported = simulated ? row.import_maestro_eur : row.import_real_eur;
  const credited = simulated ? row.feed_in_maestro_eur : row.feed_in_real_eur;
  const base = row.base_fee_eur;
  const net = simulated ? row.cost_maestro_eur : row.cost_real_flows_eur;
  if (![imported, credited, base, net].every(finite)) return;
  return { imported: imported!, credited: credited!, base: base!, net };
}

export function monthParts(
  row: TariffReplayTariffResult,
  simulated: boolean,
  month: number,
): { imported: number; credited: number } | undefined {
  const imported = (simulated ? row.monthly_import_maestro_eur : row.monthly_import_real_eur)?.[month];
  const credited = (simulated ? row.monthly_feed_in_maestro_eur : row.monthly_feed_in_real_eur)?.[month];
  if (!finite(imported) || !finite(credited)) return;
  return { imported, credited };
}

export interface TariffReplayResult {
  status: string;
  days_covered?: number;
  scaled_to_year?: boolean;
  calibration_pct?: number | null;
  resolution?: string;
  tariffs?: TariffReplayTariffResult[];
}

export interface ReplaySelection {
  simulated: boolean;
  tariff?: string;
  month?: number;
}

/** Both scenarios use today's bill for measured flows as their reference.
 * Subtract the displayed cents so the figures always reconcile, even for credits. */
export function replayComparison(tariffs: TariffReplayTariffResult[], selection: ReplaySelection) {
  const current = tariffs.find((row) => row.key === "current");
  if (!current || !Number.isFinite(current.cost_real_flows_eur)) return;
  const cents = (value: number) => Math.round(value * 100);
  const reference = cents(current.cost_real_flows_eur);
  const rows = tariffs
    .filter((row) => selection.simulated || row !== current)
    .map((row) => {
      const cost = cents(selection.simulated ? row.cost_maestro_eur : row.cost_real_flows_eur);
      return { row, cost, difference: cost - reference };
    })
    .filter(({ cost }) => Number.isFinite(cost))
    .sort((a, b) => a.cost - b.cost);
  const selected = rows.find(({ row }) => row.key === selection.tariff) ?? rows[0];
  if (!selected) return;
  const values = selection.simulated ? selected.row.monthly_maestro_eur : selected.row.monthly_real_flows_eur;
  const actual = current.monthly_real_flows_eur;
  const months = [values, actual].every((data) => data?.length === 12 && data.every(Number.isFinite))
    ? values.map((value, index) => ({
        cost: cents(value),
        reference: cents(actual[index]),
        difference: cents(value) - cents(actual[index]),
      }))
    : [];
  const largest = months.reduce((best, m, i) =>
    Math.abs(m.difference) > Math.abs(months[best].difference) ? i : best, 0);
  const saved = { count: 0, cents: 0 };
  const extra = { count: 0, cents: 0 };
  for (const { difference } of months) {
    if (!difference) continue;
    const total = difference < 0 ? saved : extra;
    total.count++;
    total.cents += Math.abs(difference);
  }
  return { current, reference, rows, selected, months, saved, extra, largest, month: selection.month ?? largest };
}

export interface TariffReplayPayload {
  result: TariffReplayResult | null;
  candidates: TariffReplayCandidate[];
  current: TariffReplayCurrent;
  base_fee_current: number;
  markup_current_eur_kwh: number;
  running: boolean;
  progress: { phase: string; percent: number } | null;
  error: string | null;
  spot_cache_days: number;
  modul3_configured: boolean;
}

export interface TariffReplayRunBody {
  candidates: TariffReplayCandidate[];
  base_fee_current: number;
  markup_current_eur_kwh: number;
  fetch_spot: boolean;
}

/** €/kWh to ct/kWh for number inputs. */
export function eurKwhToCt(value: number): number {
  return Math.round(value * 1000) / 10;
}

export function ctToEurKwh(ct: number): number {
  return ct / 100;
}

export function normalizeCandidate(raw: TariffReplayCandidate): TariffReplayCandidate {
  const kind = raw.kind === "dynamic" ? "dynamic" : "fixed";
  return {
    key: raw.key,
    name: String(raw.name || "").slice(0, 40),
    kind,
    base_fee_eur_month: clamp(raw.base_fee_eur_month ?? 0, 0, 100),
    modul3: !!raw.modul3,
    feed_in_price_eur_kwh: raw.feed_in_price_eur_kwh,
    ...(kind === "fixed"
      ? { energy_price_eur_kwh: clamp(raw.energy_price_eur_kwh ?? 0, 0, 2) }
      : { markup_eur_kwh: clamp(raw.markup_eur_kwh ?? 0, 0, 2) }),
  };
}

export function runBodyFromEditor(
  candidates: TariffReplayCandidate[],
  baseFee: number,
  markupCurrent: number,
  fetchSpot: boolean,
): TariffReplayRunBody {
  return {
    candidates: candidates.map(normalizeCandidate).slice(0, 3).map((item, index) => ({
      ...item,
      name: item.name.trim() || `Tarif ${index + 1}`,
    })),
    base_fee_current: clamp(baseFee, 0, 100),
    markup_current_eur_kwh: clamp(markupCurrent, 0, 2),
    fetch_spot: fetchSpot,
  };
}

export function tariffReplayErrorText(
  error: string,
  t: (key: "tariffReplaySpotBusy" | "tariffReplayFailed" | "tariffReplayNoHistory") => string,
): string {
  if (error.includes("HTTP 429") || error.includes("HTTP 503")) return t("tariffReplaySpotBusy");
  if (error === "no_history") return t("tariffReplayNoHistory");
  return t("tariffReplayFailed");
}

export function needsSpotConfirm(
  payload: TariffReplayPayload | undefined,
  candidates: TariffReplayCandidate[],
): boolean {
  if (!payload || (payload.spot_cache_days >= 300 && payload.result?.status !== "spot_needed")) return false;
  const candidateDyn = candidates.some((c) => c.kind === "dynamic");
  const currentDyn = payload.current.kind === "dynamic";
  return candidateDyn || currentDyn;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function newCandidateKey(existing: TariffReplayCandidate[]): string {
  const used = new Set(existing.map((c) => c.key));
  for (let i = 1; i < 10; i += 1) {
    const key = `c${i}`;
    if (!used.has(key)) return key;
  }
  return `c${Date.now()}`;
}

export function defaultCandidate(feedIn: number, modul3: boolean): TariffReplayCandidate {
  return {
    key: "c1",
    name: "",
    kind: "fixed",
    energy_price_eur_kwh: 0.3,
    base_fee_eur_month: 0,
    modul3,
    feed_in_price_eur_kwh: feedIn,
  };
}

export async function fetchTariffReplay(hass: Hass): Promise<TariffReplayPayload> {
  return hass.callWS<TariffReplayPayload>({ type: "e3dc_maestro/tariff_replay_get" });
}

export async function runTariffReplay(hass: Hass, body: TariffReplayRunBody): Promise<TariffReplayPayload> {
  return hass.callWS<TariffReplayPayload>({ type: "e3dc_maestro/tariff_replay_run", ...body });
}