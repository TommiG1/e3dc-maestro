import { html, nothing, type TemplateResult } from "lit";
import { ref } from "lit/directives/ref.js";
import "./maestro-chart";
import { wallboxDayOptions, wallboxDaysOptions } from "./charts";
import { E, isOn, num, plant, S } from "./entities";
import type { Fmt } from "./format";
import { calendarDay, energyPeriodSums, type EnergyDay } from "./history";
import type { Key, Translate } from "./i18n";
import { memo } from "./memo";
import { plantWallboxBody } from "./plant";
import type { Point } from "./transform";
import type { Ctx } from "./views";
import { modeSwitch, type ModeSwitch } from "./wallbox-mode";
import { vehicleCard, type VehicleInfo } from "./vehicle";

export const WALLBOX_ICON =
  '<rect x="3" y="3" width="11" height="18" rx="2"/><path d="M9.5 7 7 11.5h3.5L8 16"/><path d="M14 9h2a2 2 0 0 1 2 2v5.5a1.5 1.5 0 0 0 3 0V8l-2-2"/>';

export type WallboxMode = "charging" | "unplugged" | "full" | "waiting" | "ready" | "idle";
const MODES: readonly WallboxMode[] = ["charging", "unplugged", "full", "waiting", "ready", "idle"];

export interface WallboxEvent {
  ts: number;
  kind: "start" | "current" | "stop" | "error" | "plug" | "unplug" | "mode_reset";
  current?: number;
  surplusW?: number;
  reason?: string;
  fromGrid?: boolean;
}

export type WallboxChargeMode = "solar" | "solar_grid" | "now" | "off";

export interface SourceSplit {
  sun: number;
  battery: number;
  grid: number;
}

/** Ladevorgang vom Anstecken bis zum Abstecken, für openWB und E3DC gleich berechnet. */
export interface WallboxSession {
  start: number;
  startKnown: boolean;
  end?: number;
  kwh: number;
  chargingMin: number;
  /** kWh je Quelle; fehlt, solange noch nichts geladen wurde. */
  sources?: SourceSplit;
}

export const EXTERNAL_MODES = ["solar", "solar_grid", "now", "eco", "target", "time", "standby", "off", "mixed"] as const;
export type ExternalModeId = (typeof EXTERNAL_MODES)[number];

export interface WallboxStatus {
  session?: WallboxSession;
  /** Ladeleistung je Quelle in W, nur beim Laden. */
  sources?: SourceSplit;
  externalMode?: { id?: ExternalModeId; raw: string };
  mode: WallboxMode;
  chargeMode: WallboxChargeMode;
  controlEnabled: boolean;
  surplusW: number;
  startW: number;
  minW: number;
  maxW: number;
  minCurrent: number;
  maxCurrent: number;
  phases: number;
  phasesSource?: "sensor" | "config";
  phasesEntity?: string;
  setCurrent?: number;
  fromGrid: boolean;
  explanation?: string;
  priorityActive: boolean;
  guardActive: boolean;
  controller: string;
  history: WallboxEvent[];
}

/** Panel-side facts the wallbox tab needs besides the status attributes. */
export interface WallboxData {
  configured: boolean;
  surplus?: Point[];
  power?: Point[];
  days?: EnergyDay[];
  soc?: number;
  plugged?: boolean;
  vehicle?: VehicleInfo;
  /** Entity-Präfix der openWB, wenn sie die Ladeleistung liefert. */
  openwb?: string;
}

const fin = (v: unknown): number | undefined => (typeof v === "number" && Number.isFinite(v) ? v : undefined);
const CHARGE_MODES = new Set<WallboxChargeMode>(["solar", "solar_grid", "now", "off"]);
const KINDS = new Set(["start", "current", "stop", "error", "plug", "unplug", "mode_reset"]);

/** Attributes of the Maestro wallbox power sensor → typed status (undefined before the first cycle). */
export function parseWallboxStatus(attrs: Record<string, unknown> | undefined): WallboxStatus | undefined {
  if (!attrs || !MODES.includes(attrs.mode as WallboxMode)) return undefined;
  const history = (Array.isArray(attrs.history) ? attrs.history : []).flatMap((raw): WallboxEvent[] => {
    const row = raw as Record<string, unknown>;
    const ts = typeof row.timestamp === "string" ? Date.parse(row.timestamp) : Number.NaN;
    if (!Number.isFinite(ts) || !KINDS.has(row.kind as string)) return [];
    return [
      {
        ts,
        kind: row.kind as WallboxEvent["kind"],
        current: fin(row.current),
        surplusW: fin(row.surplus_w),
        reason: typeof row.reason === "string" ? row.reason : undefined,
        fromGrid: row.from_grid === true,
      },
    ];
  });
  const setCurrent = fin(attrs.set_current);
  const rawMode = attrs.wallbox_mode;
  const chargeMode = typeof rawMode === "string" && CHARGE_MODES.has(rawMode as WallboxChargeMode) ? (rawMode as WallboxChargeMode) : "solar";
  const phasesSource = attrs.phases_source === "sensor" || attrs.phases_source === "config" ? attrs.phases_source : undefined;
  return {
    mode: attrs.mode as WallboxMode,
    chargeMode,
    controlEnabled: attrs.control_enabled === true,
    surplusW: fin(attrs.surplus_w) ?? 0,
    startW: fin(attrs.start_w) ?? 0,
    minW: fin(attrs.min_w) ?? 0,
    maxW: fin(attrs.max_w) ?? 0,
    minCurrent: fin(attrs.min_current) ?? 6,
    maxCurrent: fin(attrs.max_current) ?? 16,
    phases: fin(attrs.phases) ?? 1,
    phasesSource,
    phasesEntity: typeof attrs.phases_entity === "string" ? attrs.phases_entity : undefined,
    setCurrent: setCurrent && setCurrent > 0 ? setCurrent : undefined,
    fromGrid: attrs.from_grid === true,
    explanation: typeof attrs.explanation === "string" && attrs.explanation ? attrs.explanation : undefined,
    priorityActive: attrs.priority_active === true,
    guardActive: attrs.guard_active === true,
    controller: typeof attrs.controller === "string" ? attrs.controller : "e3dc",
    session: parseSession(attrs.session),
    sources: parseSplit(record(attrs.sources)),
    externalMode: parseExternalMode(attrs.external_mode),
    history,
  };
}

const record = (v: unknown): Record<string, unknown> | undefined =>
  typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : undefined;

function parseSplit(raw: Record<string, unknown> | undefined, suffix = ""): SourceSplit | undefined {
  const [sun, battery, grid] = ["sun", "battery", "grid"].map((key) => fin(raw?.[key + suffix]));
  return sun === undefined || battery === undefined || grid === undefined ? undefined : { sun, battery, grid };
}

export function parseSession(value: unknown): WallboxSession | undefined {
  const raw = record(value);
  const start = Date.parse(String(raw?.start));
  const kwh = fin(raw?.kwh);
  if (!raw || Number.isNaN(start) || kwh === undefined) return undefined;
  const end = typeof raw.end === "string" ? Date.parse(raw.end) : Number.NaN;
  return {
    start,
    startKnown: raw.start_known === true,
    end: Number.isNaN(end) ? undefined : end,
    kwh,
    chargingMin: fin(raw.charging_min) ?? 0,
    sources: parseSplit(raw, "_kwh"),
  };
}

function parseExternalMode(value: unknown): WallboxStatus["externalMode"] {
  const raw = record(value);
  if (!raw || typeof raw.raw !== "string") return undefined;
  return { id: EXTERNAL_MODES.find((id) => id === raw.id), raw: raw.raw };
}

/** Anteile in ganzen Prozent, die zusammen immer 100 ergeben. */
export function sourceShares(s: SourceSplit): SourceSplit | undefined {
  const total = s.sun + s.battery + s.grid;
  if (total <= 0) return undefined;
  const battery = Math.round((s.battery / total) * 100);
  const grid = Math.round((s.grid / total) * 100);
  return { sun: Math.max(0, 100 - battery - grid), battery, grid };
}

/** Wallbox surplus like the control loop: PV − house − battery charge (W, never negative), holding each series' last value between samples. */
export function surplusPoints(pv: readonly Point[], house: readonly Point[], battery: readonly Point[] = []): Point[] {
  const times = [...new Set([...pv, ...house, ...battery].map((p) => p[0]))].sort((a, b) => a - b);
  const out: Point[] = [];
  let i = 0;
  let j = 0;
  let k = 0;
  let pvNow: number | undefined;
  let houseNow: number | undefined;
  let batNow = 0;
  for (const ts of times) {
    while (i < pv.length && pv[i]![0] <= ts) pvNow = pv[i++]![1];
    while (j < house.length && house[j]![0] <= ts) houseNow = house[j++]![1];
    while (k < battery.length && battery[k]![0] <= ts) batNow = battery[k++]![1];
    if (pvNow !== undefined && houseNow !== undefined) out.push([ts, Math.max(0, pvNow - houseNow - Math.max(0, batNow))]);
  }
  return out;
}

const MODE_LABEL: Record<WallboxMode, Key> = {
  charging: "wbModeCharging",
  unplugged: "wbModeUnplugged",
  full: "wbModeFull",
  waiting: "wbModeWaiting",
  ready: "wbModeReady",
  idle: "wbModeIdle",
};

export const wallboxModeLabel = (mode: WallboxMode, t: Translate): string => t(MODE_LABEL[mode]);

/** One or two plain sentences: what the wallbox does right now and why. */
export function wallboxSentence(s: WallboxStatus, t: Translate, fmt: Fmt): string {
  const vars = { surplus: fmt.w(Math.max(0, s.surplusW)), start: fmt.w(s.startW), gap: fmt.w(Math.max(0, s.startW - s.surplusW)), a: s.setCurrent ?? 0 };
  let main: string;
  if (s.explanation) main = s.explanation;
  else if (s.mode === "charging") main = !s.controlEnabled ? t("wbSayChargingManual") : s.setCurrent ? t("wbSayCharging", vars) : t("wbSayChargingNoSet");
  else if (!s.controlEnabled) main = t("wbSayOff");
  else if (s.mode === "waiting") main = t("wbSayWaiting", vars);
  else if (s.mode === "ready") main = t("wbSayReady", vars);
  else if (s.mode === "full") main = t("wbSayFull");
  else if (s.mode === "unplugged") main = t("wbSayUnplugged");
  else main = s.surplusW < s.startW ? t("wbSayIdleLow", vars) : t("wbSayIdleOk", vars);
  const extra = [s.priorityActive ? t("wbSayPriority") : "", s.guardActive ? t("wbSayGuard") : ""].filter(Boolean);
  return [main, ...extra].join(" ");
}

const withReason = (base: string, reason?: string) => (reason ? `${base} ${reason}` : base);

export function wallboxEventText(e: WallboxEvent, t: Translate, fmt: Fmt): string {
  const surplus = e.surplusW !== undefined ? fmt.w(Math.max(0, e.surplusW)) : "";
  switch (e.kind) {
    case "start":
      return withReason(t("wbEvStart", { a: e.current ?? "?", surplus }), e.reason);
    case "current":
      return withReason(t("wbEvCurrent", { a: e.current ?? "?", surplus }), e.reason);
    case "stop":
      return withReason(t("wbEvStop", { surplus }), e.reason);
    case "error":
      return t("wbEvError");
    case "plug":
      return t("wbEvPlug");
    case "unplug":
      return t("wbEvUnplug");
    case "mode_reset":
      return t("wbEvModeReset");
  }
}

/** E3DC wallbox switches (e3dc_rscp); undefined when the entity is missing. */
export interface E3dcWallboxSwitches {
  sun?: boolean;
  batteryFirst?: boolean;
  batteryToCar?: boolean;
  mixedLock?: boolean;
}

/** E3DC settings that work against the Maestro wallbox control. */
export function e3dcConflicts(
  sw: E3dcWallboxSwitches,
  on: { control: boolean; priority: boolean; guard: boolean; mode?: string },
): Key[] {
  if (!on.control) return [];
  const out: Key[] = [];
  if (sw.sun) {
    if (on.mode === "now" || on.mode === "solar_grid") out.push("wbConflictSunGrid");
    else out.push("wbConflictSun");
  }
  if (on.priority && sw.batteryFirst) out.push("wbConflictBatteryFirst");
  if (on.guard && (sw.sun ? sw.batteryToCar === false : sw.mixedLock)) out.push("wbConflictDischarge");
  return out;
}

function e3dcSwitches(c: Ctx): E3dcWallboxSwitches {
  const state = (id: string | undefined) => {
    const s = id ? c.hass.states[id]?.state : undefined;
    return s === "on" ? true : s === "off" ? false : undefined;
  };
  const sys = plant.controls?.wallbox ?? {};
  const sun = plant.wallboxes.map((box) => state(box.controls?.sunMode)).find((v) => v !== undefined);
  return { sun, batteryFirst: state(sys.batteryBeforeCar), batteryToCar: state(sys.batteryToCar), mixedLock: state(sys.enforcePower) };
}

const pct = (v: number, max: number) => Math.max(0, Math.min(100, (v / max) * 100));

const QUICK = [
  { key: "wallbox_enabled", label: "wbSwControl", hint: "wbSwControlHint" },
  { key: "wallbox_priority_enabled", label: "wbSwPriority", hint: "wbSwPriorityHint" },
  { key: "wallbox_discharge_guard_enabled", label: "wbSwGuard", hint: "wbSwGuardHint" },
  { key: "wallbox_battery_to_car", label: "wbSwBatteryToCar", hint: "wbSwBatteryToCarHint" },
  { key: "wallbox_mode_reset", label: "wbSwModeReset", hint: "wbSwModeResetHint" },
] as const;

const wbInputFocused = (el: HTMLInputElement): boolean => {
  const root = el.getRootNode();
  const active = root instanceof ShadowRoot ? root.activeElement : document.activeElement;
  return active === el;
};

type RecCase = "e3dc" | "generic" | "self";

const REC_CASES: readonly { id: RecCase; title: Key; steps: readonly Key[] }[] = [
  { id: "e3dc", title: "wbRecE3dcTitle", steps: ["wbRecE3dc1", "wbRecE3dc2", "wbRecE3dc3", "wbRecE3dc4", "wbRecE3dc5"] },
  { id: "generic", title: "wbRecGenericTitle", steps: ["wbRecGeneric1", "wbRecGeneric2", "wbRecGeneric3", "wbRecGeneric4", "wbRecGeneric5", "wbRecGeneric6"] },
  { id: "self", title: "wbRecSelfTitle", steps: ["wbRecSelf1", "wbRecSelf2", "wbRecSelf3", "wbRecSelf4"] },
];

/** Welcher Fall zur Einrichtung passt: Maestro regelt nicht, E3DC-Box oder generische Box. */
export function recommendedCase(controlEnabled: boolean, controller: string): RecCase {
  if (!controlEnabled) return "self";
  return controller === "generic" ? "generic" : "e3dc";
}

/** Jeder Schritt heißt "Ort|Text": der Ort steht fett vor der Anweisung. */
function recommendations(c: Ctx, current: RecCase): TemplateResult {
  const { t } = c.i18n;
  return html`<section class="card wb-rec">
    <h3>${t("wbRecTitle")}</h3>
    <div class="sub">${t("wbRecSub")}</div>
    ${REC_CASES.map(
      ({ id, title, steps }) => html`<details class="wb-rec-case" ?open=${id === current}>
        <summary>${t(title)}</summary>
        <ol>
          ${steps.map((key) => {
            const [where, ...rest] = t(key).split("|");
            return html`<li><b>${where}</b><span>${rest.join("|")}</span></li>`;
          })}
        </ol>
      </details>`,
    )}
  </section>`;
}

function numberRow(
  c: Ctx,
  id: string | undefined,
  label: Key,
  hint: Key,
  unit: string,
  fallback: { min: number; max: number; step: number },
): TemplateResult | typeof nothing {
  const entity = id ? c.hass.states[id] : undefined;
  if (!id || !entity) return nothing;
  const { t } = c.i18n;
  const attr = (k: "min" | "max" | "step") => (typeof entity.attributes[k] === "number" ? (entity.attributes[k] as number) : fallback[k]);
  const shown = num(entity);
  const text = shown === undefined ? "" : String(shown);
  return html`<div class="ctrl setting-row stack">
    <div class="txt"><span class="name"><b>${t(label)}</b></span><span>${t(hint)}</span></div>
    <label class="setting-num">
      <input
        type="number"
        inputmode="decimal"
        aria-label=${t(label)}
        min=${attr("min")}
        max=${attr("max")}
        step=${attr("step")}
        ?disabled=${entity.state === "unavailable" || c.pending.has(id)}
        ${ref((el) => {
          if (el instanceof HTMLInputElement && !wbInputFocused(el) && el.value !== text) el.value = text;
        })}
        @change=${(e: Event) => {
          const value = Number.parseFloat((e.target as HTMLInputElement).value);
          if (Number.isFinite(value)) c.onNumber(id, value);
        }}
      />
      <span>${unit}</span>
    </label>
  </div>`;
}

export function wallboxView(c: Ctx): TemplateResult {
  const { t } = c.i18n;
  const { fmt } = c;
  const data: WallboxData = c.wallbox ?? { configured: false };
  const status = parseWallboxStatus(c.hass.states[E.wallboxPower]?.attributes);
  const power = Math.max(0, num(c.hass.states[E.wallboxPower]) ?? 0);
  const todayKwh = num(c.hass.states[E.wallboxEnergy]);

  const setup = data.configured
    ? nothing
    : html`<section class="card wb-setup">
        <div class="wb-setup-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" .innerHTML=${WALLBOX_ICON}></svg></div>
        <div>
          <h2>${t("wbSetupTitle")}</h2>
          <p class="sub">${t("wbSetupText")}</p>
        </div>
        <button type="button" class="btn primary" @click=${() => c.onOpenGroup("loads")}>${t("wbSetupBtn")}</button>
      </section>`;

  const mode = status
    ? modeSwitch(c.hass, {
        controlEnabled: status.controlEnabled,
        controller: status.controller,
        maestroModeId: S.wallbox_mode,
        openwb: data.openwb,
        sunModeIds: plant.wallboxes.map((box) => box.controls?.sunMode),
      })
    : undefined;
  const hero = status ? heroCard(c, status, power, data, mode) : nothing;

  const chargeMode = c.hass.states[S.wallbox_mode ?? ""]?.state;
  const conflicts = e3dcConflicts(e3dcSwitches(c), {
    control: isOn(c.hass.states[S.wallbox_enabled ?? ""]),
    priority: isOn(c.hass.states[S.wallbox_priority_enabled ?? ""]),
    guard: isOn(c.hass.states[S.wallbox_discharge_guard_enabled ?? ""]),
    mode: chargeMode,
  });
  const conflict = conflicts.length
    ? html`<section class="card wb-setup wb-conflict" role="note">
        <div class="wb-setup-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 2 20h20L12 3z"/><path d="M12 10v4"/><path d="M12 17h.01"/></svg></div>
        <div>
          <h2>${t("wbConflictTitle")}</h2>
          ${conflicts.map((key) => html`<p class="sub">${t(key)}</p>`)}
        </div>
      </section>`
    : nothing;

  const modeId = S.wallbox_mode;
  const modeEntity = modeId ? c.hass.states[modeId] : undefined;
  const modeOptions = Array.isArray(modeEntity?.attributes.options) ? (modeEntity.attributes.options as string[]) : [];
  const showPrice = chargeMode === "solar_grid" || status?.chargeMode === "solar_grid";

  const switches = html`<div class="card wb-switches">
    <div class="card-head">
      <div><h3>${t("wbSwitches")}</h3><div class="sub">${t("wbSwitchesSub")}</div></div>
      <button type="button" class="btn ghost" @click=${() => c.onOpenGroup("loads")}>${t("wbAllSettings")}</button>
    </div>
    ${!mode && modeId && modeEntity
      ? html`<div class="ctrl setting-row stack">
          <div class="txt"><span class="name"><b>${t("wbSwChargeMode")}</b></span><span>${t("wbSwChargeModeHint")}</span></div>
          <div class="seg wb-modes" role="group" aria-label=${t("wbSwChargeMode")}>
            ${modeOptions.map((option) => {
              const active = option === modeEntity.state;
              return html`<button
                type="button"
                class=${active ? "on" : ""}
                aria-pressed=${active}
                ?disabled=${modeEntity.state === "unavailable" || c.pending.has(modeId)}
                @click=${() => active || c.onSelect(modeId, option)}
              >${c.i18n.option(option)}</button>`;
            })}
          </div>
        </div>`
      : nothing}
    ${showPrice ? numberRow(c, S.wallbox_max_price, "wbSwMaxPrice", "wbSwMaxPriceHint", "€/kWh", { min: 0, max: 1, step: 0.0001 }) : nothing}
    ${QUICK.map(({ key, label, hint }) => {
      const id = S[key];
      const entity = id ? c.hass.states[id] : undefined;
      if (!id || !entity) return nothing;
      const locked = entity.state === "unavailable" || c.pending.has(id);
      return html`<div class="ctrl setting-row">
          <div class="txt"><span class="name"><b>${t(label)}</b></span><span>${t(hint)}</span></div>
          <button class="switch ${isOn(entity) ? "on" : ""}" role="switch" aria-checked=${isOn(entity)} aria-label=${t(label)} ?disabled=${locked} @click=${() => c.onToggle(id)}></button>
        </div>
        ${key === "wallbox_priority_enabled" && isOn(entity)
          ? numberRow(c, S.wallbox_priority_min_soc, "wbSwPrioritySoc", "wbSwPrioritySocHint", "%", { min: 0, max: 100, step: 5 })
          : nothing}`;
    })}
  </div>`;

  const surplus = data.surplus ?? [];
  const powerPts = data.power ?? [];
  const startW = status?.controlEnabled ? status.startW : undefined;
  const dayChart = html`<div class="card wb-day">
    <h3>${t("wbDayTitle")}</h3>
    <div class="sub">${t("wbDaySub")}</div>
    ${surplus.length || powerPts.length
      ? html`<maestro-chart
          .options=${memo("wb-day", [c.theme, surplus, powerPts, startW], () =>
            wallboxDayOptions({ surplus, wallbox: powerPts, startW, names: [t("wbSurplus"), t("wbPower"), t("wbStartLine")], fmt }),
          )}
        ></maestro-chart>`
      : html`<p class="empty">${t("wbNoHistory")}</p>`}
  </div>`;

  const sums = energyPeriodSums(data.days ?? [], todayKwh);
  const kpi = (label: Key, value: number | undefined) =>
    html`<div class="card kpi"><h3>${t(label)}</h3><div class="v">${fmt.n(value)}<small>kWh</small></div></div>`;
  const today = calendarDay();
  const monthStart = new Date();
  monthStart.setDate(1);
  monthStart.setHours(0, 0, 0, 0);
  const bars = (data.days ?? [])
    .filter((d) => d.ts >= monthStart.getTime() && d.day !== today)
    .concat(todayKwh !== undefined ? [{ day: today, ts: new Date().setHours(0, 0, 0, 0), kwh: todayKwh }] : []);
  const energy = html`<section class="wb-energy">
    <div class="grid kpis">
      ${kpi("wbKpiToday", todayKwh)}${kpi("wbKpiWeek", data.days ? sums.week : undefined)}${kpi("wbKpiMonth", data.days ? sums.month : undefined)}${kpi("wbKpiYear", data.days ? sums.year : undefined)}
    </div>
    ${bars.length > 1
      ? html`<div class="card"><h3>${t("wbDaysTitle")}</h3><maestro-chart .options=${memo("wb-days", [c.theme, data.days, todayKwh], () => wallboxDaysOptions(bars, t("wbEnergy"), fmt))}></maestro-chart></div>`
      : nothing}
  </section>`;

  const events = status?.history ?? [];
  const log = html`<div class="card wb-log">
    <h3>${t("wbLogTitle")}</h3>
    <div class="sub">${t("wbLogSub")}</div>
    ${events.length
      ? html`<div class="timeline">${events.map(
          (e) => html`<div class="tl-item" data-kind=${e.kind}>
            <div class="tl-time">${calendarDay(new Date(e.ts)) === today ? fmt.time(e.ts) : fmt.dayTime(e.ts)}</div>
            <div class="tl-reason">${wallboxEventText(e, t, fmt)}</div>
          </div>`,
        )}</div>`
      : html`<p class="empty">${t("wbLogEmpty")}</p>`}
  </div>`;

  const devices = plantWallboxBody(c);
  const rec = data.configured ? recommendations(c, recommendedCase(status?.controlEnabled ?? false, status?.controller ?? "e3dc")) : nothing;
  return html`${setup}${hero}${conflict}${status
    ? vehicleCard({
        t,
        fmt,
        info: data.vehicle ?? { extras: [] },
        mode: status.mode,
        plugged: data.plugged,
        soc: data.soc,
        powerW: power,
        shares: status.sources ? sourceShares(status.sources) : undefined,
        onStyle: c.isAdmin ? c.onCarStyle : undefined,
      })
    : nothing}${status ? sessionCard(c, status) : nothing}
    <div class="grid wb-row">${dayChart}${switches}</div>
    ${rec}
    ${energy}
    <div class="grid wb-row">${log}${devices === nothing
      ? nothing
      : html`<div class="wb-devices"><h3 class="wb-devices-title">${t("wbDevices")}</h3><div class="plant-body">${devices}</div></div>`}</div>`;
}

export function externalModeText(mode: NonNullable<WallboxStatus["externalMode"]>, t: Translate): string {
  return t("wbExtMode", { mode: mode.id ? t(`wbExt_${mode.id}`) : mode.raw });
}

const SOURCES = [
  { key: "sun", cls: "pvi", bar: "sun", label: "wbSrcSun" },
  { key: "battery", cls: "bat", bar: "bat", label: "wbSrcBattery" },
  { key: "grid", cls: "grid", bar: "net", label: "wbSrcGrid" },
] as const;

function sourceBar(title: string, split: SourceSplit, value: (v: number) => string, t: Translate): TemplateResult | typeof nothing {
  const shares = sourceShares(split);
  if (!shares) return nothing;
  const text = SOURCES.map(({ key, label }) => `${t(label)} ${value(split[key])} (${shares[key]} %)`);
  return html`<div class="wb-source">
    <span class="wb-amps-label">${title}</span>
    <div class="mix" role="img" aria-label=${`${title}: ${text.join(", ")}`}>
      ${SOURCES.map(({ key, bar }) => html`<i class=${bar} style="width:${shares[key]}%"></i>`)}
    </div>
    <div class="phase-legend">${SOURCES.map(({ cls }, i) => html`<span><i class=${cls}></i>${text[i]}</span>`)}</div>
  </div>`;
}

function sessionCard(c: Ctx, s: WallboxStatus): TemplateResult | typeof nothing {
  const { t } = c.i18n;
  const { fmt } = c;
  const { session, sources } = s;
  if (!session && !sources) return nothing;
  const stamp = (ts: number) => (calendarDay(new Date(ts)) === calendarDay() ? fmt.time(ts) : fmt.dayTime(ts));
  const when = !session
    ? ""
    : session.end !== undefined
      ? t("wbSessionRange", { from: stamp(session.start), to: stamp(session.end) })
      : t(session.startKnown ? "wbSessionSince" : "wbSessionTracked", { from: stamp(session.start) });
  const min = Math.round(session?.chargingMin ?? 0);
  const duration = min >= 60 ? `${Math.floor(min / 60)} h ${min % 60} min` : `${min} min`;
  return html`<section class="card wb-session">
    <div class="card-head">
      <div>
        <h3>${session ? t(session.end !== undefined ? "wbSessionLast" : "wbSessionTitle") : t("wbSourceTitle")}</h3>
        ${session ? html`<div class="sub">${when} · ${t("wbSessionCharging", { d: duration })}</div>` : nothing}
      </div>
      ${session ? html`<div class="v">${fmt.n(session.kwh)}<small>kWh</small></div>` : nothing}
    </div>
    ${sources ? sourceBar(t("wbSourceNow"), sources, (v) => fmt.w(v), t) : nothing}
    ${session?.sources ? sourceBar(t("wbSourceSession"), session.sources, (v) => `${fmt.n(v)} kWh`, t) : nothing}
    <p class="sub">${t("wbSourceHint")}</p>
  </section>`;
}

/**
 * Ladestrom für den Balken. Gibt Maestro keinen vor (z. B. weil die openWB regelt),
 * ergibt er sich aus Leistung und Phasenzahl. Nur mit Phasensensor: Mit der festen
 * Einstellung läge der Wert bei einphasigem Laden um den Faktor 3 daneben.
 */
export function chargeCurrent(s: WallboxStatus, powerW: number): { amps: number; measured: boolean } | undefined {
  if (s.mode !== "charging") return undefined;
  if (s.setCurrent !== undefined) return { amps: s.setCurrent, measured: false };
  if (s.phasesSource !== "sensor" || s.phases < 1 || powerW <= 0) return undefined;
  return { amps: Math.round(powerW / (230 * s.phases)), measured: true };
}

/** Phasen-Chip: nur ein Sensorwert beim Laden ist gemessen und damit farbig. */
export function phaseChip(s: WallboxStatus, t: Translate): { label: string; live: boolean } {
  const n = s.phases;
  if (s.phasesSource === "sensor" && s.mode === "charging") return { label: t("wbPhasesCharging", { n }), live: true };
  if (s.phasesSource === "sensor") return { label: n === 1 ? t("wbPhaseOneSensor") : t("wbPhasesSensor", { n }), live: false };
  if (s.phasesSource === "config") return { label: n === 1 ? t("wbPhaseOneFixed") : t("wbPhasesFixed", { n }), live: false };
  return { label: t("wbPhases", { n }), live: false };
}

function modeRow(c: Ctx, m: ModeSwitch): TemplateResult {
  const { t } = c.i18n;
  const locked = !m.available || c.pending.has(m.entityId);
  const label = ({ value, mode }: ModeSwitch["options"][number]) =>
    m.owner === "maestro" ? c.i18n.option(value) : mode === "mixed" ? t("wbModeMixed") : mode ? t(`wbExt_${mode}`) : value;
  const choose = (value: string) => (m.owner === "e3dc" ? c.onToggle(m.entityId) : c.onSelect(m.entityId, value));
  return html`<div class="wb-mode-row">
    <div><span class="wb-amps-label">${t("wbSwChargeMode")}</span><span class="sub">${t(`wbModeOwner_${m.owner}`)}</span></div>
    <div class="seg wb-modes" role="group" aria-label=${t("wbSwChargeMode")}>
      ${m.options.map((option) => {
        const active = option.value === m.active;
        return html`<button
          type="button"
          class=${active ? "on" : ""}
          aria-pressed=${active ? "true" : "false"}
          ?disabled=${locked}
          @click=${() => active || choose(option.value)}
        >${label(option)}</button>`;
      })}
    </div>
  </div>`;
}

function heroCard(c: Ctx, s: WallboxStatus, power: number, data: WallboxData, mode: ModeSwitch | undefined): TemplateResult {
  const { t } = c.i18n;
  const { fmt } = c;
  const plugged = data.plugged;
  const scaleMax = Math.max(s.maxW, s.startW, s.surplusW, power, 1000) * 1.1;
  const amps = Array.from({ length: Math.max(0, Math.round(s.maxCurrent - s.minCurrent) + 1) }, (_, i) => s.minCurrent + i);
  const current = chargeCurrent(s, power);
  const currentText = !current ? t("wbCurrentOff") : current.measured ? t("wbCurrentApprox", { a: current.amps }) : `${current.amps} A`;
  const phases = phaseChip(s, t);
  const chips: [string, boolean, "on" | "warn" | ""][] = [
    [plugged === undefined ? t("wbPlugUnknown") : plugged ? t("wbPlugged") : t("wbUnplugged"), plugged === true, plugged ? "on" : ""],
    [phases.label, phases.live, "on"],
    [s.controller === "generic" ? t("wbCtrlGeneric") : t("wbCtrlE3dc"), false, ""],
    [t("wbChipFromGrid"), s.fromGrid, "warn"],
    [t("wbChipPriority"), s.priorityActive, "on"],
    [t("wbChipGuard"), s.guardActive, "warn"],
  ];
  return html`<section class="card hero wb-hero" data-mode=${s.mode}>
    <div class="wb-hero-main">
      <div class="wb-state">
        <span class="wb-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" .innerHTML=${WALLBOX_ICON}></svg></span>
        <div class="hero-mode">
          <span>${s.controlEnabled ? t("wbControlOn") : t("wbControlOff")}</span>
          <b>${wallboxModeLabel(s.mode, t)}</b>
          <p class="wb-sentence">${wallboxSentence(s, t, fmt)}</p>
        </div>
      </div>
      <div class="wb-power">
        <div><span>${t("wbPower")}</span><b>${fmt.w(power)}</b></div>
      </div>
    </div>
    ${mode ? modeRow(c, mode) : nothing}
    <div class="wb-scale-wrap">
      <div class="wb-scale" role="img" aria-label=${`${t("wbSurplus")} ${fmt.w(s.surplusW)}, ${t("wbStartLine")} ${fmt.w(s.startW)}`}>
        <i class="band" style="left:${pct(s.minW, scaleMax)}%;width:${pct(s.maxW - s.minW, scaleMax)}%"></i>
        <i class="surplus" style="width:${pct(s.surplusW, scaleMax)}%"></i>
        <i class="power" style="width:${pct(power, scaleMax)}%"></i>
        <b class="start" style="left:${pct(s.startW, scaleMax)}%"><span>${t("wbStartLine")} ${fmt.w(s.startW)}</span></b>
      </div>
      <div class="phase-legend">
        <span><i class="pvi"></i>${t("wbSurplus")} ${fmt.w(Math.max(0, s.surplusW))}</span>
        <span><i class="wb"></i>${t("wbPower")} ${fmt.w(power)}</span>
        <span><i class="band"></i>${t("wbWindow", { min: fmt.w(s.minW), max: fmt.w(s.maxW) })}</span>
      </div>
    </div>
    <div class="wb-amps">
      <span class="wb-amps-label">${t("wbCurrent")}</span>
      <div class="wb-amp-row" role="img" aria-label=${currentText}>
        ${amps.map((a) => html`<i class=${current && a <= current.amps ? "on" : ""}></i>`)}
      </div>
      <b>${currentText}</b>
      <span class="sub">${current?.measured ? t("wbCurrentMeasured") : t("wbCurrentRange", { min: s.minCurrent, max: s.maxCurrent })}</span>
    </div>
    <div class="plant-flags">
      ${chips
        .filter(([, on, tone], i) => i < 3 || (on && tone))
        .map(([label, on, tone]) => html`<span class="chip ${on ? tone : ""}"><i></i>${label}</span>`)}
      ${s.externalMode && (!mode || mode.owner === "maestro") ? html`<span class="chip"><i></i>${externalModeText(s.externalMode, t)}</span>` : nothing}
    </div>
  </section>`;
}
