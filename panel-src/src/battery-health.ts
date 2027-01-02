import { css, html, nothing, svg, type TemplateResult } from "lit";
import type { Hass } from "./entities";
import type { Fmt } from "./format";
import type { I18n, Key } from "./i18n";

export interface HealthMeasurement {
  id: string;
  start: string;
  end: string;
  start_soc: number;
  end_soc: number;
  energy_kwh: number;
  capacity_kwh: number;
  avg_w: number;
  kind: "full" | "partial";
  source: "live" | "statistics";
  uncertain: boolean;
  excluded: boolean;
  temp_min?: number;
  temp_max?: number;
}

export interface HealthSettings {
  rated_kwh: number | null;
  warranty_pct: number;
  warranty_until: string | null;
}

export type HealthState = "no_rating" | "collecting" | "above" | "borderline" | "below";

export interface HealthPayload {
  scanning: boolean;
  scan_failed: boolean;
  settings: HealthSettings;
  measurements: HealthMeasurement[];
  result: {
    state: HealthState;
    missing: number;
    samples: number;
    from_full: boolean;
    capacity_kwh: number | null;
    percent: number | null;
    limit_kwh: number | null;
    tolerance_kwh: number | null;
  };
}

export interface HealthUi {
  payload?: HealthPayload;
  /** State of health as the device reported it, month by month. */
  soh?: SohMonth[];
  notice?: string;
  saved: boolean;
  busy: boolean;
  isAdmin: boolean;
  onSave: (settings: HealthSettings) => void;
  onExclude: (id: string, excluded: boolean) => void;
  onScan: () => void;
}

export interface SohMonth {
  time: number;
  pct: number;
}

/** What the device says itself, shown next to the measurement. */
export interface DeviceSoh {
  pct: number;
  reported: boolean;
}

const WS = "e3dc_maestro/battery_health_";

export const fetchHealth = (hass: Hass): Promise<HealthPayload> => hass.callWS<HealthPayload>({ type: `${WS}get` });
export const scanHealth = (hass: Hass): Promise<HealthPayload> => hass.callWS<HealthPayload>({ type: `${WS}scan` });
export const saveHealth = (hass: Hass, settings: HealthSettings): Promise<HealthPayload> =>
  hass.callWS<HealthPayload>({ type: `${WS}set`, ...settings });
export const excludeHealth = (hass: Hass, measurement: string, excluded: boolean): Promise<HealthPayload> =>
  hass.callWS<HealthPayload>({ type: `${WS}exclude`, measurement, excluded });

type StatRows = Record<string, { start: number | string; mean?: number | null }[]>;

/** Weakest module of each month, placed in the middle of the month. */
export function sohMonths(raw: StatRows, now: number): SohMonth[] {
  const months = new Map<number, number>();
  for (const row of Object.values(raw).flat()) {
    const start = new Date(row.start).getTime();
    if (typeof row.mean !== "number" || !(row.mean > 0 && row.mean <= 100)) continue;
    months.set(start, Math.min(months.get(start) ?? 100, row.mean));
  }
  return [...months].sort((a, b) => a[0] - b[0]).map(([start, pct]) => ({ time: Math.min(start + 15 * 86_400_000, now), pct }));
}

export async function fetchSohMonths(hass: Hass, ids: string[]): Promise<SohMonth[]> {
  const raw = await hass.callWS<StatRows>({
    type: "recorder/statistics_during_period",
    start_time: "2015-01-01T00:00:00.000Z",
    statistic_ids: ids,
    period: "month",
    types: ["mean"],
  });
  return sohMonths(raw, Date.now());
}

/** Number from a form field. Accepts a decimal comma; empty or out of range gives null. */
export function parseField(text: string, min: number, max: number): number | null {
  const value = Number(text.trim().replace(",", "."));
  return text.trim() && Number.isFinite(value) && value >= min && value <= max ? value : null;
}

/** Position in percent of the plot area, so the chart can take any width without scaling text. */
export interface ChartPoint {
  x: number;
  y: number;
  time: number;
  value: number;
}

export interface HealthChart {
  /** One median per month over all measurements. */
  months: ChartPoint[];
  /** Full live measurements one by one. */
  full: ChartPoint[];
  /** Reported state of health in kWh of the rated capacity. Empty without a rated value. */
  soh: (ChartPoint & { pct: number })[];
  ticks: { y: number; value: number }[];
  years: { x: number; year: number }[];
  limitY?: number;
  band?: { top: number; bottom: number };
}

const median = (values: number[]): number => {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
};

/** Measurements over time, with the warranty limit and its tolerance. */
export function healthChart(payload: HealthPayload, sohRows: SohMonth[] = []): HealthChart | undefined {
  const shown = payload.measurements.filter((m) => !m.excluded);
  if (!shown.length) return undefined;
  const byMonth = new Map<string, HealthMeasurement[]>();
  for (const m of shown) byMonth.set(m.start.slice(0, 7), [...(byMonth.get(m.start.slice(0, 7)) ?? []), m]);
  const months = [...byMonth.values()]
    .map((rows) => ({ time: median(rows.map((m) => Date.parse(m.start))), value: median(rows.map((m) => m.capacity_kwh)) }))
    .sort((a, b) => a.time - b.time);
  const full = shown
    .filter((m) => m.kind === "full" && m.source === "live")
    .map((m) => ({ time: Date.parse(m.start), value: m.capacity_kwh }));

  const { limit_kwh: limit, tolerance_kwh: tolerance } = payload.result;
  const rated = payload.settings.rated_kwh;
  const soh = rated === null ? [] : sohRows.map((row) => ({ ...row, value: (row.pct * rated) / 100 }));
  const all = [...months, ...full, ...soh];
  const values = all.map((p) => p.value);
  if (limit !== null) values.push(limit - (tolerance ?? 0), limit + (tolerance ?? 0));
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const pad = Math.max(0.3, (high - low) * 0.12);
  const [min, max] = [Math.max(0, low - pad), high + pad];
  const y = (value: number) => ((max - value) / (max - min)) * 100;
  const times = all.map((p) => p.time);
  const [first, last] = [Math.min(...times), Math.max(...times)];
  const x = (time: number) => (last > first ? 1 + ((time - first) / (last - first)) * 98 : 50);
  const place = (p: { time: number; value: number }): ChartPoint => ({ ...p, x: x(p.time), y: y(p.value) });

  const step = [0.5, 1, 2, 5, 10, 20, 50, 100].find((s) => (max - min) / s <= 5) ?? 200;
  const ticks: HealthChart["ticks"] = [];
  for (let value = Math.ceil(min / step) * step; value <= max; value += step) ticks.push({ y: y(value), value });
  const years: HealthChart["years"] = [];
  for (let year = new Date(first).getFullYear() + 1; year <= new Date(last).getFullYear(); year++) {
    years.push({ x: x(new Date(year, 0, 1).getTime()), year });
  }
  return {
    months: months.map(place),
    full: full.map(place),
    soh: soh.map((p) => ({ ...place(p), pct: p.pct })),
    ticks,
    years,
    limitY: limit === null ? undefined : y(limit),
    band: limit === null || tolerance === null ? undefined : { top: y(limit + tolerance), bottom: y(limit - tolerance) },
  };
}

const STATE_TEXT: Record<HealthState, Key> = {
  no_rating: "healthNoRating",
  collecting: "healthCollecting",
  above: "healthAbove",
  borderline: "healthBorderline",
  below: "healthBelow",
};

/** Rows in the list. Older ones still count in the chart. */
const LIST_MAX = 30;

const date = (iso: string | number, fmt: Fmt): string =>
  new Date(iso).toLocaleDateString(fmt.loc, { day: "2-digit", month: "2-digit", year: "numeric" });

function chartView(payload: HealthPayload, soh: SohMonth[] | undefined, t: I18n["t"], fmt: Fmt): TemplateResult | typeof nothing {
  const chart = healthChart(payload, soh);
  if (!chart) return nothing;
  const { months, full, soh: reported, ticks, years, limitY, band } = chart;
  const month = (time: number) => new Date(time).toLocaleDateString(fmt.loc, { month: "short", year: "numeric" });
  const kwh = (value: number) => `${fmt.n(value, 1)} kWh`;
  const label = `${t("healthHistory")}: ${months.map((p) => `${month(p.time)} ${kwh(p.value)}`).join(", ")}${
    reported.length ? `. ${t("healthSohLine")}: ${reported.map((p) => `${month(p.time)} ${fmt.n(p.pct, 1)} %`).join(", ")}` : ""}`;
  const times = [...months, ...full, ...reported].map((p) => p.time);
  const [first, last] = [Math.min(...times), Math.max(...times)];
  const line = (points: ChartPoint[], kind: string) =>
    svg`<polyline class=${kind} points=${points.map((p) => `${p.x},${p.y}`).join(" ")}></polyline>`;
  const dot = (p: ChartPoint, kind: string, title: string) =>
    html`<i class="point ${kind}" style="left:${p.x}%;top:${p.y}%" title=${title}></i>`;
  return html`<div class="health-chart">
    <div class="plot" role="img" aria-label=${label}>
      ${band ? html`<div class="band" style="top:${band.top}%;height:${band.bottom - band.top}%"></div>` : nothing}
      ${ticks.map((tick) => html`<div class="grid" style="top:${tick.y}%"><span>${fmt.n(tick.value, 1)}</span></div>`)}
      ${limitY === undefined ? nothing : html`<div class="limit" style="top:${limitY}%"></div>`}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        ${line(reported, "soh")}${line(months, "month")}
      </svg>
      ${reported.map((p) => dot(p, "soh", `${t("healthSohLine")}, ${month(p.time)}: ${fmt.n(p.pct, 1)} % = ${kwh(p.value)}`))}
      ${months.map((p) => dot(p, "month", `${month(p.time)}: ${kwh(p.value)}`))}
      ${full.map((p) => dot(p, "full", `${date(p.time, fmt)}: ${kwh(p.value)}`))}
    </div>
    <div class="axis" aria-hidden="true">
      <span class="first">${month(first)}</span>
      ${years.filter((mark) => mark.x > 30 && mark.x < 78).map((mark) => html`<span style="left:${mark.x}%">${mark.year}</span>`)}
      ${last > first ? html`<span class="last">${month(last)}</span>` : nothing}
    </div>
    <div class="health-legend">
      <span><i class="month"></i>${t("healthMonthly")}</span>
      ${reported.length ? html`<span><i class="soh"></i>${t("healthSohLine")}</span>` : nothing}
      ${full.length ? html`<span><i class="full"></i>${t("healthFull")}</span>` : nothing}
      ${limitY === undefined ? nothing : html`<span><i class="limit"></i>${t("healthLimit")}</span>`}
    </div>
  </div>`;
}

function rowView(m: HealthMeasurement, ui: HealthUi, t: I18n["t"], fmt: Fmt): TemplateResult {
  const details = [
    t(m.kind === "full" ? "healthFull" : "healthPartial"),
    `${fmt.n(m.start_soc, 0)} → ${fmt.n(m.end_soc, 0)} %`,
    `Ø ${fmt.w(m.avg_w)}`,
    m.temp_min !== undefined && m.temp_max !== undefined ? `${fmt.n(m.temp_min, 0)} – ${fmt.n(m.temp_max, 0)} °C` : "",
    m.source === "statistics" ? t("healthFromHours") : "",
    m.uncertain ? t("healthUncertain") : "",
  ].filter(Boolean);
  return html`<li class=${m.excluded ? "off" : ""}>
    <div><b>${date(m.start, fmt)}</b><span>${details.join(" · ")}</span></div>
    <strong>${fmt.n(m.capacity_kwh, 1)} kWh</strong>
    ${ui.isAdmin
      ? html`<button type="button" class="btn" ?disabled=${ui.busy}
          aria-label="${t(m.excluded ? "healthInclude" : "healthExclude")}: ${date(m.start, fmt)}"
          @click=${() => ui.onExclude(m.id, !m.excluded)}>${t(m.excluded ? "healthInclude" : "healthExclude")}</button>`
      : nothing}
  </li>`;
}

function settingsForm(settings: HealthSettings, ui: HealthUi, t: I18n["t"], fmt: Fmt): TemplateResult {
  const submit = (e: Event) => {
    e.preventDefault();
    const form = e.currentTarget as HTMLFormElement;
    const field = (name: string) => form.elements.namedItem(name) as HTMLInputElement;
    const rated = parseField(field("rated").value, 1, 500);
    const pct = parseField(field("pct").value, 1, 100);
    field("rated").setCustomValidity(field("rated").value.trim() && rated === null ? t("healthRatedInvalid") : "");
    field("pct").setCustomValidity(pct === null ? t("healthPctInvalid") : "");
    if (!form.reportValidity() || pct === null) return;
    ui.onSave({ rated_kwh: rated, warranty_pct: pct, warranty_until: field("until").value || null });
  };
  const clear = (e: Event) => (e.target as HTMLInputElement).setCustomValidity("");
  const text = (value: number | null) => (value === null ? "" : value.toLocaleString(fmt.loc, { maximumFractionDigits: 2, useGrouping: false }));
  return html`<details class="health-settings" ?open=${settings.rated_kwh === null}>
    <summary>${t("healthWarranty")}</summary>
    <form novalidate @submit=${submit} @input=${clear}>
      <label><span>${t("healthRated")}</span><input name="rated" inputmode="decimal" autocomplete="off" .value=${text(settings.rated_kwh)} /></label>
      <label><span>${t("healthPct")}</span><input name="pct" inputmode="decimal" autocomplete="off" .value=${text(settings.warranty_pct)} /></label>
      <label><span>${t("healthUntil")}</span><input name="until" type="date" .value=${settings.warranty_until ?? ""} /></label>
      <button class="btn" ?disabled=${ui.busy}>${t("healthSave")}</button>
    </form>
    <p>${t("healthRatedHint")}</p>
    ${ui.saved ? html`<p role="status">${t("healthSaved")}</p>` : nothing}
  </details>`;
}

export function healthCard(ui: HealthUi, i18n: I18n, fmt: Fmt, device?: DeviceSoh): TemplateResult {
  const { t } = i18n;
  const notice = ui.notice ? html`<p class="warn" role="alert">${ui.notice}</p>` : nothing;
  const payload = ui.payload;
  if (!payload) {
    return html`<section class="card health"><h3>${t("healthTitle")}</h3>${ui.notice ? notice : html`<p role="status">${t("loading")}</p>`}</section>`;
  }
  const { result, settings, measurements } = payload;
  const kwh = (value: number | null) => `${fmt.n(value ?? undefined, 1)} kWh`;
  const facts = [
    settings.rated_kwh !== null ? { label: t("healthNew"), value: kwh(settings.rated_kwh) } : null,
    result.limit_kwh !== null ? { label: t("healthLimit"), value: kwh(result.limit_kwh) } : null,
    settings.warranty_until ? { label: t("healthUntil"), value: date(`${settings.warranty_until}T12:00:00`, fmt) } : null,
    device ? { label: t(device.reported ? "healthDevice" : "healthCalculated"), value: `${fmt.n(device.pct, 0)} %` } : null,
  ].filter((row) => row !== null);
  return html`<section class="card health">
    <h3>${t("healthTitle")}</h3>
    ${notice}
    ${result.capacity_kwh === null
      ? html`<p>${t(payload.scanning ? "healthScanning" : "healthNone")}</p>`
      : html`<div class="health-main">
            <b>${result.percent === null ? kwh(result.capacity_kwh) : `${fmt.n(result.percent, 1)} %`}</b>
            <span>${t(result.from_full ? "healthMeanFull" : "healthMeanRough", { n: String(result.samples), kwh: kwh(result.capacity_kwh) })}</span>
          </div>`}
    <p class="health-state is-${result.state}">${t(STATE_TEXT[result.state], { n: String(result.missing) })}</p>
    ${facts.length ? html`<div class="health-facts">${facts.map((fact) => html`<div><span>${fact.label}</span><b>${fact.value}</b></div>`)}</div>` : nothing}
    ${chartView(payload, ui.soh, t, fmt)}
    ${measurements.length
      ? html`<details><summary>${t("healthList", { n: String(measurements.length) })}</summary>
          <ul>${[...measurements].reverse().slice(0, LIST_MAX).map((m) => rowView(m, ui, t, fmt))}</ul>
          ${measurements.length > LIST_MAX ? html`<p>${t("healthListMax", { n: String(LIST_MAX) })}</p>` : nothing}</details>`
      : nothing}
    ${ui.isAdmin ? settingsForm(settings, ui, t, fmt) : nothing}
    <p class="health-note">${t("healthNote")}</p>
    ${ui.isAdmin
      ? html`<div><button type="button" class="btn" ?disabled=${ui.busy || payload.scanning} @click=${ui.onScan}>${t(payload.scanning ? "healthScanning" : "healthScan")}</button></div>`
      : nothing}
    ${payload.scan_failed ? html`<p class="warn" role="alert">${t("healthScanFailed")}</p>` : nothing}
  </section>`;
}

export const healthStyles = css`
  .health { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; font-size: 14px; line-height: 1.5; }
  .health :is(h3, p, ul) { margin: 0; }
  .health p, .health span { color: color-mix(in srgb, var(--muted) 74%, var(--text)); }
  .health p.warn { color: var(--warn); }
  .health-main { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
  .health-main b { font-size: 34px; line-height: 1.1; font-weight: 650; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .health p.health-state { color: var(--text); font-weight: 600; padding-inline-start: 12px; border-inline-start: 3px solid var(--stroke); }
  .health-state.is-above { border-color: var(--ok); }
  .health-state:is(.is-borderline, .is-below) { border-color: var(--warn); }
  .health-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px 16px; }
  .health-facts div { display: grid; }
  .health-facts span { font-size: 12px; }
  .health-facts b { font-weight: 600; font-variant-numeric: tabular-nums; }
  .health-chart .plot { position: relative; height: 190px; margin-inline-start: 40px; }
  .health-chart .plot > :is(.band, .grid, .limit) { position: absolute; inset-inline: 0; }
  .health-chart .grid { border-top: 1px solid color-mix(in srgb, var(--stroke) 55%, transparent); }
  .health-chart .grid span { position: absolute; right: 100%; margin-right: 10px; transform: translateY(-50%); white-space: nowrap; }
  .health-chart :is(.grid, .axis) span { color: var(--muted); font-size: 11px; line-height: 1; font-variant-numeric: tabular-nums; }
  .health-chart .band { background: color-mix(in srgb, var(--warn) 7%, transparent); }
  .health-chart .plot > .limit { border-top: 1px dashed color-mix(in srgb, var(--warn) 75%, transparent); }
  .health-chart svg { position: absolute; inset: 0; width: 100%; height: 100%; }
  .health-chart polyline { fill: none; stroke: var(--accent); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
  .health-chart polyline.soh { stroke: color-mix(in srgb, var(--text) 62%, transparent); }
  .health-chart .point { position: absolute; width: 14px; height: 14px; transform: translate(-50%, -50%); display: grid; place-items: center; }
  .health-chart .point::after { content: ""; width: 5px; height: 5px; border-radius: 50%; background: var(--accent); }
  .health-chart .point.soh::after { background: color-mix(in srgb, var(--text) 62%, var(--bg)); }
  .health-chart .point.full::after { width: 9px; height: 9px; background: var(--text); border: 2px solid var(--accent); box-sizing: border-box; }
  .health-chart .axis { position: relative; height: 12px; margin: 10px 0 14px 40px; }
  .health-chart .axis span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
  .health-chart .axis .first { left: 0; transform: none; }
  .health-chart .axis .last { right: 0; transform: none; }
  .health-legend { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12px; }
  .health-legend span { display: inline-flex; align-items: center; gap: 6px; }
  .health-legend i.month { width: 16px; border-top: 2px solid var(--accent); }
  .health-legend i.soh { width: 16px; border-top: 2px solid color-mix(in srgb, var(--text) 62%, transparent); }
  .health-legend i.full { width: 9px; height: 9px; border-radius: 50%; background: var(--text); border: 2px solid var(--accent); box-sizing: border-box; }
  .health-legend i.limit { width: 16px; border-top: 1px dashed var(--warn); }
  .health summary { cursor: pointer; font-weight: 600; padding: 6px 0; }
  .health :is(summary, input, button):focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .health ul { padding: 0; list-style: none; }
  .health li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; padding: 10px 0; border-top: 1px solid var(--stroke); }
  .health li div { display: grid; flex: 1 1 200px; min-width: 0; }
  .health li span { font-size: 12px; }
  .health li strong { font-weight: 600; font-variant-numeric: tabular-nums; }
  .health li.off :is(b, strong) { text-decoration: line-through; opacity: 0.6; }
  .health form { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; align-items: end; padding: 6px 0 10px; }
  .health form .btn { justify-self: start; }
  .health label { display: grid; gap: 4px; font-size: 13px; }
  .health input { min-height: 40px; min-width: 0; box-sizing: border-box; padding: 6px 12px; border-radius: var(--radius-sm); border: 1px solid var(--stroke); background: var(--glass); color: var(--text); font: inherit; }
  .health .health-note { font-size: 12px; }
`;
