import { html, nothing, svg, type TemplateResult } from "lit";
import { num, type Hass } from "./entities";
import { CAR_STYLES, cablePath, carBody, carStyle, packBox, portOf, type CarStyleId } from "./vehicle-styles";
import type { Fmt } from "./format";
import type { Translate } from "./i18n";
import type { ExternalModeId, SourceSplit, WallboxMode } from "./wallbox";

/** Werte rund ums Auto. Fehlt ein Wert, zeigt die Karte ihn nicht. */
export interface VehicleInfo {
  name?: string;
  range?: { value: number; unit: string };
  capacityKwh?: number;
  /** Ladeziel der Wallbox in %, nur wenn dort eines aktiv ist. */
  targetSoc?: number;
  extras: { id: string; label: string; value: string }[];
  /** Gewählte Optik. */
  style?: CarStyleId;
}

export type VehicleScene = "charging" | "full" | "plugged" | "parked";

/** Vom Netz bis in den Akku gehen beim AC-Laden rund 10 % verloren. */
const CHARGE_EFFICIENCY = 0.9;
const MIN_ETA_W = 500;
const MAX_EXTRAS = 4;
const PARTICLES = 6;
const OPENWB_POWER = /^sensor\.(openwb_chargepoint_\d+)_ladeleistung$/;

const text = (options: Record<string, unknown>, key: string): string | undefined =>
  typeof options[key] === "string" && options[key] ? (options[key] as string) : undefined;

const known = (state: string | undefined): string | undefined =>
  state === undefined || ["", "unknown", "unavailable", "none"].includes(state.toLowerCase()) ? undefined : state;

export function openwbPrefix(options: Record<string, unknown>): string | undefined {
  return text(options, "wallbox_power_sensor")?.match(OPENWB_POWER)?.[1];
}

function extraIds(options: Record<string, unknown>): string[] {
  const raw = options.wallbox_car_extra_sensors;
  return Array.isArray(raw) ? raw.filter((id): id is string => typeof id === "string").slice(0, MAX_EXTRAS) : [];
}

/** Entities, deren Änderung die Fahrzeugkarte neu zeichnen muss. */
export function vehicleEntityIds(options: Record<string, unknown>): string[] {
  const prefix = openwbPrefix(options);
  return [
    text(options, "wallbox_soc_sensor"),
    text(options, "wallbox_plug_entity"),
    text(options, "wallbox_range_sensor"),
    text(options, "wallbox_car_capacity_sensor"),
    ...extraIds(options),
    ...(prefix ? [`sensor.${prefix}_ladung`, `binary_sensor.${prefix}_ladekabel`, `sensor.${prefix}_fahrzeug`, `select.${prefix}_lademodus`] : []),
  ].filter((id): id is string => id !== undefined);
}

function openwbTarget(hass: Hass, prefix: string, mode: ExternalModeId | undefined): number | undefined {
  const kind = mode === "solar" ? "pv_laden" : mode === "now" ? "sofortladen" : undefined;
  if (!kind || hass.states[`select.${prefix}_begrenzung_${kind}`]?.state !== "SoC") return undefined;
  const limit = num(hass.states[`number.${prefix}_soc_limit_${kind}`]);
  return limit !== undefined && limit > 0 && limit < 100 ? limit : undefined;
}

export function vehicleInfo(
  hass: Hass,
  options: Record<string, unknown>,
  mode: ExternalModeId | undefined,
  format: (v: number) => string,
): VehicleInfo {
  const prefix = openwbPrefix(options);
  const rangeEntity = hass.states[text(options, "wallbox_range_sensor") ?? ""];
  const range = num(rangeEntity);
  const capEntity = hass.states[text(options, "wallbox_car_capacity_sensor") ?? ""];
  const capRaw = num(capEntity);
  const capacity = capRaw !== undefined && capEntity?.attributes.unit_of_measurement === "Wh" ? capRaw / 1000 : capRaw;
  const registry = (hass as unknown as { entities?: Record<string, { name?: string | null } | undefined> }).entities;
  return {
    style: carStyle(options.wallbox_car_style),
    name: prefix ? known(hass.states[`sensor.${prefix}_fahrzeug`]?.state) : undefined,
    range: range !== undefined && range >= 0
      ? { value: range, unit: String(rangeEntity?.attributes.unit_of_measurement ?? "km") }
      : undefined,
    capacityKwh: capacity !== undefined && capacity > 0 ? capacity : undefined,
    targetSoc: prefix ? openwbTarget(hass, prefix, mode) : undefined,
    extras: extraIds(options).flatMap((id) => {
      const entity = hass.states[id];
      const state = known(entity?.state);
      if (!entity || state === undefined) return [];
      const unit = entity.attributes.unit_of_measurement;
      // Nur reine Zahlen formatieren; "2027-01-01" oder "12:30" bleibt Text.
      const shown = /^-?\d+(\.\d+)?$/.test(state) ? format(Number(state)) : state;
      return [{
        id,
        label: registry?.[id]?.name || String(entity.attributes.friendly_name ?? id),
        value: typeof unit === "string" ? `${shown} ${unit}` : shown,
      }];
    }),
  };
}

export function vehicleScene(mode: WallboxMode, plugged: boolean | undefined, soc: number | undefined): VehicleScene {
  if (mode === "charging") return "charging";
  if (!plugged) return "parked";
  return mode === "full" || (soc !== undefined && soc >= 100) ? "full" : "plugged";
}

/** Minuten bis zum Ladeziel bei gleichbleibender Leistung. */
export function minutesToTarget(
  soc: number | undefined, target: number, capacityKwh: number | undefined, powerW: number,
): number | undefined {
  if (soc === undefined || capacityKwh === undefined || powerW < MIN_ETA_W || soc >= target) return undefined;
  return Math.round(((((target - soc) / 100) * capacityKwh) / ((powerW / 1000) * CHARGE_EFFICIENCY)) * 60);
}

/** Farbe der Energiepunkte im Kabel nach Herkunft, gemischt statt in Blöcken. */
export function particleTones(shares: SourceSplit | undefined): ("sun" | "bat" | "net" | "wb")[] {
  if (!shares) return Array.from({ length: PARTICLES }, () => "wb" as const);
  const left = { sun: shares.sun, bat: shares.battery, net: shares.grid };
  const given = { sun: 0, bat: 0, net: 0 };
  const keys = ["sun", "bat", "net"] as const;
  return Array.from({ length: PARTICLES }, (_, i) => {
    const due = (k: (typeof keys)[number]) => (left[k] / 100) * (i + 1) - given[k];
    const next = keys.reduce((best, k) => (due(k) > due(best) ? k : best));
    given[next] += 1;
    return next;
  });
}

const CELLS = 12;

function carScene(style: CarStyleId, scene: VehicleScene, soc: number | undefined, target: number | undefined, shares: SourceSplit | undefined, powerW: number, label: string): TemplateResult {
  const PACK = packBox(style);
  const CABLE = cablePath(style);
  const [portX, portY] = portOf(style);
  const level = Math.max(0, Math.min(100, soc ?? 0));
  const fill = (PACK.w * level) / 100;
  // Mehr Leistung, schnellerer Fluss: 1,4 kW rund 4,5 s, ab 11 kW 1,8 s.
  const seconds = Math.max(1.8, 5 - (Math.min(11000, powerW) / 11000) * 3.2);
  const tones = particleTones(shares);
  return html`<svg class="car-svg" viewBox="0 20 730 262" role="img" aria-label=${label} style="--flow:${seconds.toFixed(1)}s">
    <defs>
      <linearGradient id="car-body" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" class="paint-hi"></stop><stop offset="0.48" class="paint-mid"></stop><stop offset="1" class="paint-lo"></stop>
      </linearGradient>
      <linearGradient id="car-glass" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" class="glass-hi"></stop><stop offset="1" class="glass-lo"></stop>
      </linearGradient>
      <linearGradient id="car-sheen"><stop offset="0" stop-color="#fff" stop-opacity="0"></stop><stop offset="0.5" stop-color="#fff" stop-opacity="0.55"></stop><stop offset="1" stop-color="#fff" stop-opacity="0"></stop></linearGradient>
      <radialGradient id="car-glow"><stop offset="0" class="glow-in"></stop><stop offset="1" class="glow-out"></stop></radialGradient>
      <clipPath id="car-level"><rect x=${PACK.x} y=${PACK.y} width=${fill} height=${PACK.h} rx="7"></rect></clipPath>
    </defs>

    <ellipse class="car-aura" cx="440" cy="250" rx="290" ry="30" fill="url(#car-glow)"></ellipse>
    <ellipse class="car-shadow" cx="446" cy="252" rx="244" ry="7"></ellipse>
    <path class="car-ground" d="M20 252 H710"></path>

    <g class="car-post">
      <rect class="post-body" x="56" y="84" width="56" height="168" rx="16"></rect>
      <rect class="post-light" x="70" y="100" width="28" height="5" rx="2.5"></rect>
      <path class="post-bolt" d="M87 118 L74 138 H83 L80 154 L94 133 H85 Z"></path>
      <circle class="post-socket" cx="84" cy="168" r="7"></circle>
    </g>

    <g class="car-vehicle">
      ${carBody(style, svg`
      <rect class="pack" x=${PACK.x} y=${PACK.y} width=${PACK.w} height=${PACK.h} rx="7"></rect>
      <g clip-path="url(#car-level)">
        <rect class="pack-fill" x=${PACK.x} y=${PACK.y} width=${PACK.w} height=${PACK.h}></rect>
        <rect class="pack-sheen" x=${PACK.x - 70} y=${PACK.y} width="70" height=${PACK.h} fill="url(#car-sheen)"></rect>
      </g>
      ${Array.from({ length: CELLS - 1 }, (_, i) => PACK.x + ((i + 1) * PACK.w) / CELLS).map((x) => svg`<path class="pack-cell" d=${`M${x} ${PACK.y + 3} V${PACK.y + PACK.h - 3}`}></path>`)}
      ${target !== undefined ? svg`<path class="pack-target" d=${`M${PACK.x + (PACK.w * target) / 100} ${PACK.y - 5} V${PACK.y + PACK.h + 5}`}></path>` : svg``}
      `)}
    </g>

    ${scene === "parked"
      ? svg`<path class="cable idle" d="M84 168 C70 214 72 236 92 236 C108 236 108 206 96 182"></path>`
      : svg`<path class="cable" d=${CABLE}></path>
          ${scene === "charging"
            ? tones.map((tone, i) => svg`<path class=${`spark ${tone}`} d=${CABLE} pathLength="100" style=${`animation-delay:calc(var(--flow) * ${(-i / PARTICLES).toFixed(3)})`}></path>`)
            : nothing}
          <circle class="port-ring" cx=${portX} cy=${portY} r="13"></circle>
          <circle class="port" cx=${portX} cy=${portY} r="6"></circle>`}
  </svg>`;
}

function stylePicker(current: CarStyleId, onStyle: (style: CarStyleId) => void, t: Translate): TemplateResult {
  return html`<details class="car-styles">
    <summary>${t("carStyle")}<b>${t(`carStyle_${current}`)}</b></summary>
    <div class="car-style-grid" role="radiogroup" aria-label=${t("carStyle")}>
      ${CAR_STYLES.map((id) => html`<button type="button" role="radio" aria-checked=${id === current ? "true" : "false"}
        @click=${() => id !== current && onStyle(id)}>
        <svg class="car-svg" viewBox="188 48 536 212" aria-hidden="true">${carBody(id)}</svg>
        <span>${t(`carStyle_${id}`)}</span>
      </button>`)}
    </div>
  </details>`;
}

const duration = (min: number): string => (min >= 60 ? `${Math.floor(min / 60)} h ${min % 60} min` : `${min} min`);

export function vehicleCard(opts: {
  t: Translate;
  fmt: Fmt;
  info: VehicleInfo;
  mode: WallboxMode;
  plugged?: boolean;
  soc?: number;
  powerW: number;
  shares?: SourceSplit;
  /** Fehlt ohne Adminrechte; dann gibt es keine Auswahl. */
  onStyle?: (style: CarStyleId) => void;
}): TemplateResult | typeof nothing {
  const { t, fmt, info, mode, plugged, soc, powerW, shares, onStyle } = opts;
  if (mode !== "charging" && plugged === undefined && soc === undefined) return nothing;
  const scene = vehicleScene(mode, plugged, soc);
  const status =
    scene === "charging" ? t("carCharging", { p: fmt.w(powerW) })
      : scene === "full" ? t("carFull")
        : scene === "plugged" ? t("carPlugged")
          : plugged === false ? t("carUnplugged") : t("wbPlugUnknown");
  const target = info.targetSoc;
  const eta = scene === "charging" ? minutesToTarget(soc, target ?? 100, info.capacityKwh, powerW) : undefined;
  const tiles: { label: string; value: string }[] = [];
  if (info.range) tiles.push({ label: t("carRange"), value: `${fmt.n(info.range.value, 0)} ${info.range.unit}` });
  if (soc !== undefined && info.capacityKwh !== undefined) {
    tiles.push({ label: t("carEnergy"), value: t("carApprox", { v: `${fmt.n((soc / 100) * info.capacityKwh)} kWh` }) });
  }
  if (eta !== undefined) {
    tiles.push({ label: target ? t("carEtaTarget", { n: target }) : t("carEtaFull"), value: t("carApprox", { v: duration(eta) }) });
  }
  tiles.push(...info.extras);
  const style = info.style ?? "hatch";
  const name = info.name ?? t("carTitle");
  return html`<section class="card car-card" data-scene=${scene}>
    <div class="car-head-row">
      <div>
        <h3>${name}</h3>
        <div class="car-status"><i></i>${status}</div>
      </div>
      ${soc !== undefined
        ? html`<div class="car-soc"><b>${fmt.n(soc, 0)}<small>%</small></b>${target ? html`<span>${t("carTarget", { n: target })}</span>` : nothing}</div>`
        : nothing}
    </div>
    ${carScene(style, scene, soc, target, shares, powerW, `${name}: ${status}${soc !== undefined ? `, ${fmt.n(soc, 0)} %` : ""}`)}
    ${tiles.length
      ? html`<div class="car-tiles">${tiles.map((tile) => html`<div><span title=${tile.label}>${tile.label}</span><b>${tile.value}</b></div>`)}</div>`
      : nothing}
    ${onStyle ? stylePicker(style, onStyle, t) : nothing}
  </section>`;
}
