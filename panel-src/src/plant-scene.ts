import { html, nothing, svg, type TemplateResult } from "lit";
import { batteryFlowFromWatts } from "./battery-glyph";
import { E, isOn, num, plant, type HassEntity } from "./entities";
import type { Key } from "./i18n";
import { memo } from "./memo";
import {
  currentError,
  formatPlant,
  formatSohEta,
  modeLabel,
  moduleSohEntity,
  plantKw,
  plantValue,
  plantView,
  sohPackForecast,
  type PlantCtx,
  type PlantRoom,
} from "./plant";
import {
  DEVICE_MODELS,
  DEVICE_NAMES,
  DEVICE_SHAPES,
  detectModel,
  deviceDrawing,
  resolveModel,
  SCENE_VIEWS,
  type DeviceChoice,
  type DeviceModel,
  type DeviceState,
  type Rect,
  type SceneView,
} from "./plant-devices";
import { ringPaths, ringPoint, ringSegment, ringSlots, RING, slotOf, type RingHistory } from "./plant-ring";
import { reserveFromStates } from "./reserve";
import type { HealthUi } from "./battery-health";
import { parseTrajectory } from "./transform";

/** Browser-local choices of the plant overview and the data of the day ring. */
export interface PlantSceneProps {
  sceneView: SceneView;
  onSceneView: (view: SceneView) => void;
  deviceChoice: DeviceChoice;
  onDeviceChoice: (choice: DeviceChoice) => void;
  devicePickerOpen: boolean;
  onDevicePicker: (open: boolean) => void;
  ringHistory?: RingHistory;
  /** Battery measurements of the battery room. */
  health?: HealthUi;
}

export interface PlantSceneCtx extends PlantCtx, PlantSceneProps {
  mobile: boolean;
  motion: boolean;
}

const ACTIVE_W = 30;

const entity = (c: PlantCtx, id: string | undefined): HassEntity | undefined => (id ? c.hass.states[id] : undefined);
const scalar = (c: PlantCtx, key: string): HassEntity | undefined => entity(c, plant.entities[key]);
const finite = (values: (number | undefined)[]): number[] => values.filter((v): v is number => v !== undefined && Number.isFinite(v));
const packValues = (c: PlantCtx, key: string): number[] => finite(plant.packs.map((pack) => plantValue(entity(c, pack.entities[key]))));

/** Health of the modules, as in the battery room and the aging forecast. Pack values only without modules. */
export function sohValues(c: PlantCtx): number[] {
  const modules = finite(plant.packs.flatMap((pack) => (pack.modules ?? []).map((mod) => plantValue(moduleSohEntity(mod.entities, (id) => entity(c, id))))));
  return modules.length ? modules : packValues(c, "soh");
}

interface Live {
  /** Total PV, additional producers included. */
  pv?: number;
  pvExtra: number;
  house?: number;
  grid?: number;
  battery?: number;
  wallbox: number;
  soc?: number;
  /** Usable energy in the packs, kWh. */
  energy?: number;
  reserve?: number;
  outage: boolean;
  reachable: boolean;
  fault?: string;
  flow: DeviceState["flow"];
}

function liveOf(c: PlantCtx): Live {
  const read = (id: string) => num(c.hass.states[id]);
  const energies = packValues(c, "energy");
  const battery = read(E.battery);
  const reachable = c.hass.states[E.reachable];
  return {
    pv: read(E.pv),
    pvExtra: Math.max(0, read(E.additionalPv) ?? 0),
    house: read(E.house),
    grid: read(E.grid),
    battery,
    wallbox: Math.max(0, read(E.wallboxPower) ?? 0),
    soc: read(E.soc),
    energy: energies.length ? energies.reduce((sum, v) => sum + v, 0) : undefined,
    reserve: reserveFromStates(c.hass.states)?.soc,
    outage: isOn(c.hass.states[E.gridOutage]) || isOn(scalar(c, "emergencyPower")) || scalar(c, "emergencyStatus")?.state === "active",
    reachable: !reachable || reachable.state !== "off",
    fault: currentError(scalar(c, "errors")),
    flow: batteryFlowFromWatts(battery, ACTIVE_W),
  };
}

/** Phase load as a share of a third of the AC rating, else of the strongest phase. */
export function phaseShares(kw: readonly (number | undefined)[], ratingKw: number | undefined): (number | undefined)[] {
  const abs = kw.map((v) => (v === undefined ? undefined : Math.abs(v)));
  const top = Math.max(0, ...abs.map((v) => v ?? 0));
  const scale = Math.max(ratingKw && ratingKw > 0 ? ratingKw / 3 : 0, top);
  return abs.map((v) => (v === undefined ? undefined : scale > 0 ? v / scale : 0));
}

const phaseKw = (c: PlantCtx, prefix: string): (number | undefined)[] => [1, 2, 3].map((n) => plantKw(scalar(c, `${prefix}L${n}`)));

const deviceState = (c: PlantCtx, live: Live): DeviceState => ({
  soc: live.soc,
  phases: phaseShares(phaseKw(c, "pvi"), plantKw(scalar(c, "acMax"))),
  flow: live.flow,
  modules: plant.packs.reduce((sum, pack) => sum + Math.max(1, pack.modules?.length ?? 0), 0) || undefined,
});

// ---------------------------------------------------------------- A: plant picture

interface SceneText {
  label: string;
  value: string;
  lines: string[];
}

const textBlock = (x: number, y: number, text: SceneText, end = false): TemplateResult => {
  const anchor = end ? "end" : "start";
  return svg`<text class="sc-label" x=${x} y=${y} text-anchor=${anchor}>${text.label}</text><text class="sc-value" x=${x} y=${y + 31} text-anchor=${anchor}>${text.value}</text>${text.lines.map((line, i) => svg`<text class="sc-sub" x=${x} y=${y + 52 + i * 19} text-anchor=${anchor}>${line}</text>`)}`;
};

const speed = (w: number): string => (Math.abs(w) >= 4000 ? "fast" : Math.abs(w) >= 800 ? "mid" : "slow");

const wire = (d: string, color: string, watts: number | undefined, reverse = false): TemplateResult => {
  const on = watts !== undefined && Math.abs(watts) >= ACTIVE_W;
  return svg`<path class="sc-wire" d=${d}></path>${on ? svg`<path class="sc-glow" d=${d} style="stroke:${color}"></path><path class="sc-flow ${speed(watts)} ${reverse ? "rev" : ""}" d=${d} style="stroke:${color}"></path>` : nothing}`;
};

const panels = (on: boolean): TemplateResult =>
  svg`<g class="sc-panels ${on ? "on" : ""}">${[0, 1].flatMap((row) =>
    [0, 1, 2, 3].map((col) => {
      const x = col * 50 - row * 16 + 16;
      const y = row * 42;
      return svg`<path d="M${x} ${y}h46l-14 38h-46z"></path><path class="grid-line" d="M${x + 23} ${y}l-14 38M${x - 7} ${y + 19}h46"></path>`;
    }),
  )}</g>`;

const houseIcon = svg`<g class="sc-house"><path d="M0 34l42-34 42 34v50h-84z"></path><path class="door" d="M34 84v-26h17v26"></path></g>`;

const mast = (color: string): TemplateResult =>
  svg`<path class="sc-mast" style="stroke:${color}" d="M18 88l16-88h12l16 88M4 22h72M12 44h56M31 22l23 22M49 22l-23 22M26 44l32 44M54 44l-32 44"></path>`;

const gridPhases = (shares: (number | undefined)[], color: string): TemplateResult | typeof nothing =>
  shares.every((v) => v === undefined)
    ? nothing
    : svg`${shares.map((share, i) => svg`<text class="sc-tiny" x="0" y=${i * 19 + 4}>L${i + 1}</text><rect class="sc-track" x="22" y=${i * 19 - 4} width="80" height="7" rx="3.5"></rect><rect x="22" y=${i * 19 - 4} width=${80 * (share ?? 0)} height="7" rx="3.5" style="fill:${color}"></rect>`)}`;

const hit = (label: string, area: Rect, open: () => void, body: unknown): TemplateResult =>
  svg`<g class="sc-hit" role="button" tabindex="0" aria-label=${label} @click=${open} @keydown=${(e: KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    open();
  }}><rect class="sc-area" x=${area.x} y=${area.y} width=${area.w} height=${area.h} rx="14"></rect>${body}</g>`;

const socBar = (x: number, y: number, w: number, live: Live): TemplateResult =>
  svg`<rect class="sc-track" x=${x} y=${y} width=${w} height="9" rx="4.5"></rect><rect class="sc-soc" x=${x} y=${y} width=${(w * Math.max(0, Math.min(100, live.soc ?? 0))) / 100} height="9" rx="4.5"></rect>${live.reserve ? svg`<rect class="sc-reserve" x=${x + (w * Math.min(100, live.reserve)) / 100 - 1} y=${y - 5} width="2.5" height="19"></rect>` : nothing}`;

function sceneA(c: PlantSceneCtx, live: Live, model: DeviceModel): TemplateResult {
  const { t } = c.i18n;
  const { fmt } = c;
  const day = (id: string): string[] => {
    const v = num(c.hass.states[id]);
    return v === undefined ? [] : [t("sceneToday", { v: fmt.n(v, 1) })];
  };
  const importing = (live.grid ?? 0) < 0;
  const gridIdle = live.grid === undefined || Math.abs(live.grid) < ACTIVE_W;
  const gridColor = live.outage || gridIdle ? "var(--muted)" : importing ? "var(--grid-in)" : "var(--grid-out)";
  const pvText: SceneText = { label: t("nodePv"), value: fmt.w(live.pv), lines: [...day(E.pvToday), ...(live.pvExtra >= ACTIVE_W ? [t("scenePvExtra", { v: fmt.w(live.pvExtra) })] : [])] };
  const houseText: SceneText = {
    label: t("plantHouse"),
    value: fmt.w(live.house),
    lines: [...day(E.houseToday), ...(live.wallbox >= ACTIVE_W ? [t("sceneWallbox", { v: fmt.w(live.wallbox) })] : [])],
  };
  const gridText: SceneText = {
    label: t("plantGrid"),
    value: live.outage ? t("sceneGridCut") : fmt.w(live.grid),
    lines: [live.outage ? t("sceneOutage") : gridIdle ? t("sceneGridIdle") : importing ? t("nodeImport") : t("nodeFeed")],
  };
  const flowLine = live.flow === "charge" ? t("sceneCharging", { v: fmt.w(live.battery) }) : live.flow === "discharge" ? t("sceneDischarging", { v: fmt.w(live.battery) }) : t("sceneIdle");
  const batText: SceneText = {
    label: t("plantStorage"),
    value: live.soc === undefined ? "–" : `${fmt.n(live.soc, 0)} %`,
    lines: live.energy === undefined ? [] : [t("sceneUsable", { v: fmt.n(live.energy, 1) })],
  };
  const reserveLine = live.reserve ? t("sceneReserve", { v: fmt.n(live.reserve, 0) }) : undefined;
  const shape = DEVICE_SHAPES[model];
  const device = deviceDrawing(model, deviceState(c, live));
  const shares = live.outage ? [undefined, undefined, undefined] : phaseShares(phaseKw(c, "grid"), undefined);
  const modeText = modeLabel(scalar(c, "mode")?.state, t);
  const open = (room: PlantRoom) => () => c.onOpenRoom(room);
  const xray = () => c.onSceneView("xray");
  const name = DEVICE_NAMES[model];

  if (c.mobile) {
    const k = 0.6;
    const cx = 200;
    const floor = 440;
    // The lead drops right of the panels, also for wide cabinets.
    const top = [Math.max(168, cx + shape.top[0] * k), floor + shape.top[1] * k];
    const side = [cx + shape.side[0] * k, floor + shape.side[1] * k];
    return html`<svg class="scene narrow ${c.motion ? "" : "still"}" viewBox="0 0 400 660" role="group" aria-label=${t("sceneAria")}>
      <ellipse class="sc-floor" cx=${cx} cy=${floor} rx="180" ry="13"></ellipse>
      ${wire(`M138 52H${top[0] - 24}Q${top[0]} 52 ${top[0]} 76V${top[1]}`, "var(--pv)", live.pv)}
      ${wire(`M${side[0]} ${side[1] - 8}H356Q376 ${side[1] - 8} 376 ${side[1] - 28}V206`, "var(--house)", live.house)}
      ${wire(`M${side[0]} ${side[1] + 8}H342Q362 ${side[1] + 8} 362 ${side[1] + 28}V498`, gridColor, live.outage ? undefined : live.grid, importing)}
      ${hit(t("plantRoomPv"), { x: 2, y: 8, w: 150, h: 172 }, open("pv"), svg`<g transform="translate(8 20) scale(.6)">${panels((live.pv ?? 0) >= ACTIVE_W)}</g>${textBlock(12, 102, pvText)}`)}
      ${hit(t("plantHouse"), { x: 262, y: 8, w: 136, h: 194 }, open("grid"), svg`<g transform="translate(336 20) scale(.62)">${houseIcon}</g>${textBlock(390, 102, houseText, true)}`)}
      <g transform="translate(${cx} ${floor}) scale(${k})">${hit(t("sceneOpenXray"), { x: -210, y: -350, w: 420, h: 356 }, xray, device)}</g>
      <text class="sc-name" x=${cx} y="474" text-anchor="middle">${name}</text>
      <text class="sc-sub" x=${cx} y="493" text-anchor="middle">${modeText}</text>
      ${hit(t("plantRoomBattery"), { x: 2, y: 506, w: 210, h: 150 }, open("battery"), svg`${textBlock(12, 528, batText)}${socBar(12, 592, 180, live)}<text class="sc-sub" x="12" y="622">${reserveLine ?? ""}</text><text class="sc-state ${live.flow}" x="12" y="645">${flowLine}</text>`)}
      ${hit(t("plantRoomGrid"), { x: 230, y: 506, w: 168, h: 150 }, open("grid"), svg`<g transform="translate(340 510) scale(.6)">${mast(gridColor)}</g>${textBlock(390, 590, gridText, true)}`)}
    </svg>`;
  }

  const cx = 540;
  const floor = 505;
  const top = [cx + shape.top[0], floor + shape.top[1]];
  const side = [cx + shape.side[0], floor + shape.side[1]];
  return html`<svg class="scene ${c.motion ? "" : "still"}" viewBox="0 0 1120 600" role="group" aria-label=${t("sceneAria")}>
    <ellipse class="sc-floor" cx=${cx} cy=${floor} rx="320" ry="22"></ellipse>
    ${wire(`M262 92H${top[0] - 30}Q${top[0]} 92 ${top[0]} 122V${top[1]}`, "var(--pv)", live.pv)}
    ${wire(`M${side[0]} ${side[1] - 12}H800Q830 ${side[1] - 12} 830 ${side[1] - 42}V180Q830 150 860 150H880`, "var(--house)", live.house)}
    ${wire(`M${side[0]} ${side[1] + 12}H800C850 ${side[1] + 12} 834 410 884 410`, gridColor, live.outage ? undefined : live.grid, importing)}
    ${hit(t("plantRoomPv"), { x: 34, y: 28, w: 236, h: 220 }, open("pv"), svg`<g transform="translate(50 42)">${panels((live.pv ?? 0) >= ACTIVE_W)}</g>${textBlock(50, 168, pvText)}`)}
    ${hit(t("plantHouse"), { x: 872, y: 74, w: 236, h: 214 }, open("grid"), svg`<g transform="translate(888 88)">${houseIcon}</g>${textBlock(888, 200, houseText)}`)}
    ${hit(t("plantRoomGrid"), { x: 872, y: 336, w: 236, h: 208 }, open("grid"), svg`<g transform="translate(892 348)">${mast(gridColor)}</g><g transform="translate(990 366)">${gridPhases(shares, gridColor)}</g>${textBlock(888, 466, gridText)}`)}
    ${hit(t("plantRoomBattery"), { x: 34, y: 322, w: 236, h: 196 }, open("battery"), svg`${textBlock(50, 350, batText)}${socBar(50, 418, 190, live)}<text class="sc-sub" x="50" y="452">${reserveLine ?? ""}</text><text class="sc-state ${live.flow}" x="50" y="480">${flowLine}</text>`)}
    <g transform="translate(${cx} ${floor})">${hit(t("sceneOpenXray"), { x: -212, y: -352, w: 424, h: 364 }, xray, device)}</g>
    <text class="sc-name" x=${cx} y="552" text-anchor="middle">${name}</text>
    <text class="sc-sub" x=${cx} y="573" text-anchor="middle">${modeText}</text>
  </svg>`;
}

// ---------------------------------------------------------------- B: x-ray

export interface XrayItem {
  label: string;
  value: string;
  sub?: string;
  warn?: boolean;
}

/** Readings of the inverter and the battery. Only what the integration reports. */
export function xrayItems(c: PlantCtx): { inverter: XrayItem[]; battery: XrayItem[] } {
  const { t } = c.i18n;
  const { fmt } = c;
  const kw = (v: number): string => `${fmt.n(v, 1)} kW`;
  const signed = (v: number, digits: number): string => `${Number(v.toFixed(digits)) < 0 ? "−" : ""}${fmt.n(Math.abs(v), digits)}`;
  const inverter: XrayItem[] = [];
  const battery: XrayItem[] = [];

  const phases = finite(phaseKw(c, "pvi"));
  if (phases.length) {
    inverter.push({
      label: t("plantInverter"),
      value: `${signed(phases.reduce((sum, v) => sum + v, 0), 1)} kW`,
      sub: phaseKw(c, "pvi").flatMap((v, i) => (v === undefined ? [] : [`L${i + 1} ${signed(v, 1)}`])).join(" · "),
    });
  }
  const strings = (plant.strings ?? []).flatMap((item) => {
    const power = plantKw(entity(c, item.entities.power));
    return power === undefined ? [] : [{ number: item.number, power }];
  });
  if (strings.length) {
    inverter.push({
      label: t("sceneStrings"),
      value: kw(strings.reduce((sum, item) => sum + item.power, 0)),
      sub: strings.slice(0, 4).map((item) => `S${item.number} ${fmt.n(item.power, 1)}`).join(" · "),
    });
  }
  const derated = scalar(c, "pvDerated");
  const limit = [plantValue(scalar(c, "deratePercent")) !== undefined ? formatPlant(scalar(c, "deratePercent"), fmt) : "", plantKw(scalar(c, "deratePower")) !== undefined ? kw(plantKw(scalar(c, "deratePower"))!) : ""].filter(Boolean);
  if (derated || limit.length) {
    const on = isOn(derated);
    inverter.push({ label: t("sceneDerate"), value: on ? t("sceneActive") : t("plantOff"), sub: limit.length ? t("sceneLimit", { v: limit.join(" · ") }) : undefined, warn: on });
  }
  // A sleeping inverter reports 0 °C on every probe.
  const temps = finite((plant.inverterTemps ?? []).map((id) => plantValue(entity(c, id))));
  if (temps.some((v) => v !== 0)) inverter.push({ label: t("sceneInverterTemp"), value: `${fmt.n(Math.max(...temps), 1)} °C`, sub: temps.length > 1 ? t("sceneHottest", { n: temps.length }) : undefined });
  const volts = [1, 2, 3].map((n) => plantValue(scalar(c, `gridVoltL${n}`)));
  if (finite(volts).length) inverter.push({ label: t("sceneGridVolt"), value: `${finite(volts).map((v) => fmt.n(v, 0)).join(" · ")} V`, sub: volts.flatMap((v, i) => (v === undefined ? [] : [`L${i + 1}`])).join(" · ") });

  const watts = num(c.hass.states[E.battery]);
  if (watts !== undefined) {
    const discharging = watts < -ACTIVE_W;
    const now = plantKw(scalar(c, discharging ? "limitDischarge" : "limitCharge"));
    const max = plantKw(scalar(c, discharging ? "dischargeMax" : "chargeMax"));
    battery.push({
      label: discharging ? t("sceneDischargePower") : t("sceneChargePower"),
      value: fmt.w(watts),
      sub: now !== undefined && max !== undefined ? t("sceneLimitOf", { v: fmt.n(now, 1), max: fmt.n(max, 1) }) : undefined,
    });
  }
  const soh = sohValues(c);
  const cycles = packValues(c, "cycles");
  const forecasts = plant.packs.flatMap((pack) => sohPackForecast(entity(c, E.sohForecast), pack.name || t("plantPack")) ?? []);
  const eta = forecasts.map((f) => f.eta_80_iso ?? "").filter(Boolean).sort()[0];
  const etaText = formatSohEta(eta, fmt.loc);
  if (soh.length) {
    battery.push({ label: t("plantSoh"), value: `${fmt.n(Math.min(...soh), 0)} %`, sub: etaText ? t("sceneEta", { v: etaText }) : soh.length > 1 ? t("sceneWeakest") : undefined, warn: Math.min(...soh) < 70 });
  }
  if (cycles.length) battery.push({ label: t("plantCycles"), value: fmt.n(Math.max(...cycles), 0), sub: cycles.length > 1 ? t("sceneHighest") : undefined });
  const cold = packValues(c, "tempMin");
  const hot = packValues(c, "tempMax");
  const cells = [...cold, ...hot];
  if (cells.length) battery.push({ label: t("plantTemp"), value: `${fmt.n(Math.min(...cells), 0)} – ${fmt.n(Math.max(...cells), 0)} °C` });
  // Packs sit at different voltages, so the spread only makes sense inside one pack.
  const spreads = plant.packs
    .flatMap((pack) => {
      const low = plantValue(entity(c, pack.entities.cellVoltMin));
      const high = plantValue(entity(c, pack.entities.cellVoltMax));
      return low !== undefined && high !== undefined && low > 0 && high >= low ? [{ low, high }] : [];
    })
    .sort((a, b) => b.high - b.low - (a.high - a.low));
  if (spreads.length) {
    const { low, high } = spreads[0];
    battery.push({ label: t("sceneCellSpread"), value: `${fmt.n((high - low) * 1000, 0)} mV`, sub: `${fmt.n(low, 3)} – ${fmt.n(high, 3)} V` });
  } else {
    const packVolts = packValues(c, "voltage");
    const amps = packValues(c, "current");
    if (packVolts.length) battery.push({ label: t("plantVoltage"), value: `${packVolts.slice(0, 2).map((v) => fmt.n(v, 1)).join(" · ")} V`, sub: amps.length ? `${amps.slice(0, 4).map((v) => signed(v, 1)).join(" · ")} A` : undefined });
  }
  return { inverter, battery };
}

const MAX_CALLOUTS = 5;

function sceneB(c: PlantSceneCtx, live: Live, model: DeviceModel): TemplateResult {
  const { t } = c.i18n;
  const items = xrayItems(c);
  const device = deviceDrawing(model, deviceState(c, live));
  if (c.mobile) {
    const list = (title: string, rows: XrayItem[]) =>
      rows.length
        ? html`<h3>${title}</h3><div class="xray-list">${rows.map((item) => html`<div class=${item.warn ? "warn" : ""}><span>${item.label}</span><b>${item.value}</b>${item.sub ? html`<small>${item.sub}</small>` : nothing}</div>`)}</div>`
        : nothing;
    return html`<svg class="scene narrow" viewBox="-215 -360 430 385" role="img" aria-label=${DEVICE_NAMES[model]}><ellipse class="sc-floor" cx="0" cy="0" rx="210" ry="15"></ellipse>${device}</svg>
      ${list(t("plantInverter"), items.inverter)}${list(t("plantStorage"), items.battery)}`;
  }
  const k = 1.3;
  const cx = 560;
  const floor = 545;
  const shape = DEVICE_SHAPES[model];
  // Stacked boxes count as one target, cabinets side by side use the outer one.
  const outer = shape.cells[shape.cells.length - 1];
  const stack = shape.cells.filter((r) => r.x === outer.x);
  const topEdge = Math.min(...stack.map((r) => r.y));
  const cellBox: Rect = { ...outer, y: topEdge, h: Math.max(...stack.map((r) => r.y + r.h)) - topEdge };
  const column = (rows: XrayItem[], box: Rect, right: boolean) =>
    rows.slice(0, MAX_CALLOUTS).map((item, i, all) => {
      const step = 540 / MAX_CALLOUTS;
      const y = 52 + (MAX_CALLOUTS - all.length) * (step / 2) + i * step;
      const x = right ? 884 : 36;
      const edge = right ? x - 12 : 250;
      const bend = right ? edge - 22 : edge + 22;
      const px = cx + (right ? box.x + box.w - 9 : box.x + 9) * k;
      const py = floor + (box.y + (box.h * (i + 0.5)) / all.length) * k;
      return svg`<path class="sc-lead" d="M${edge} ${y + 14}H${bend}L${px} ${py}"></path><circle class="sc-dot" cx=${px} cy=${py} r="4.5"></circle><text class="sc-label" x=${x} y=${y}>${item.label}</text><text class="sc-value small ${item.warn ? "warn" : ""}" x=${x} y=${y + 26}>${item.value}</text><text class="sc-sub" x=${x} y=${y + 46}>${item.sub ?? ""}</text>`;
    });
  // The leads must not cross, so the part that stands on the left gets the left column.
  const flip = cellBox.x < shape.inverter.x;
  return html`<svg class="scene" viewBox="0 0 1120 600" role="group" aria-label=${t("sceneXrayAria")}>
    <ellipse class="sc-floor" cx=${cx} cy=${floor} rx="300" ry="22"></ellipse>
    <g transform="translate(${cx} ${floor}) scale(${k})">${device}</g>
    ${column(items.inverter, shape.inverter, flip)}${column(items.battery, cellBox, !flip)}
  </svg>`;
}

// ---------------------------------------------------------------- C: day ring

function sceneC(c: PlantSceneCtx, live: Live): TemplateResult {
  const { t } = c.i18n;
  const { fmt } = c;
  const now = Date.now();
  const source = c.hass.states[E.trajectory];
  const { art, pvPeak, gridPeak, ahead } = memo("plant-ring", [c.ringHistory, source, slotOf(now), new Date(now).getDate(), fmt.loc], () => {
    const slots = ringSlots(c.ringHistory, parseTrajectory(source?.attributes), now);
    const paths = ringPaths(slots);
    const clock = (slot: number) => `${String(Math.floor(slot / 4)).padStart(2, "0")}:${String((slot % 4) * 15).padStart(2, "0")}`;
    const tip = (i: number): string | undefined => {
      const s = slots[i];
      const parts = [
        s.pv === undefined ? "" : `${t("nodePv")} ${fmt.w(s.pv)}`,
        s.soc === undefined ? "" : `${t("plantStorage")} ${fmt.n(s.soc, 0)} %`,
        s.grid === undefined ? "" : Math.abs(s.grid) < ACTIVE_W ? `${t("plantGrid")} 0 W` : `${s.grid < 0 ? t("nodeImport") : t("nodeFeed")} ${fmt.w(s.grid)}`,
      ].filter(Boolean);
      return parts.length ? `${clock(i)}${s.forecast ? ` (${t("sceneForecast")})` : ""}\n${parts.join("\n")}` : undefined;
    };
    const ringTrack = (inner: number, outer: number) => svg`<circle class="ring-track" cx="300" cy="300" r=${(inner + outer) / 2} stroke-width=${outer - inner}></circle>`;
    const drawn = svg`${ringTrack(RING.socIn, RING.socOut)}<circle class="ring-base" cx="300" cy="300" r=${RING.pvIn}></circle><circle class="ring-base" cx="300" cy="300" r=${RING.gridIn}></circle>
      <path class="ring-pv ahead" d=${paths.pvAhead}></path><path class="ring-pv" d=${paths.pv}></path>
      <path class="ring-soc ahead" d=${paths.socAhead}></path><path class="ring-soc" d=${paths.soc}></path>
      <path class="ring-feed ahead" d=${paths.feedAhead}></path><path class="ring-feed" d=${paths.feed}></path>
      <path class="ring-draw ahead" d=${paths.drawAhead}></path><path class="ring-draw" d=${paths.draw}></path>
      ${slots.map((_, i) => {
        const text = tip(i);
        return text ? svg`<path class="ring-hit" d=${ringSegment(RING.gridIn - 4, RING.pvOut + 6, i / 4, (i + 1) / 4)}><title>${text}</title></path>` : nothing;
      })}`;
    return { art: drawn, pvPeak: paths.pvPeak, gridPeak: paths.gridPeak, ahead: slots.some((s) => s.forecast && s.soc !== undefined) };
  });
  const clockNow = new Date(now);
  const hour = clockNow.getHours() + clockNow.getMinutes() / 60;
  const [x0, y0] = ringPoint(RING.gridIn - 6, hour);
  // No PV bars around midnight, so the lower edge of the drawing sits closer there.
  const night = hour < 4 || hour >= 20;
  const [x1, y1] = ringPoint(night ? RING.pvIn + 10 : RING.pvOut + 8, hour);
  const flowText = live.flow === "charge" ? t("sceneCharging", { v: fmt.w(live.battery) }) : live.flow === "discharge" ? t("sceneDischarging", { v: fmt.w(live.battery) }) : t("sceneIdle");
  const importing = (live.grid ?? 0) < -ACTIVE_W;
  const row = (cls: string, label: string, value: string, sub: string) => html`<div class="ring-key ${cls}"><i></i><span>${label}</span><b>${value}</b><small>${sub}</small></div>`;
  return html`<div class="ring-wrap">
    <svg class="scene ring" viewBox="-10 -10 620 568" role="img" aria-label=${t("sceneRingAria", { soc: fmt.n(live.soc, 0), pv: fmt.w(live.pv), grid: fmt.w(live.grid) })}>
      ${art}
      ${[0, 6, 12, 18].map((h) => {
        const [x, y] = ringPoint(h === 0 ? 234 : 294, h);
        return svg`<text class="ring-hour" x=${x} y=${y + 6} text-anchor="middle">${h}</text>`;
      })}
      <path class="ring-now" d="M${x0} ${y0}L${x1} ${y1}"></path>
      <text class="ring-soc-value" x="300" y="308" text-anchor="middle">${live.soc === undefined ? "–" : `${fmt.n(live.soc, 0)} %`}</text>
      <text class="sc-sub" x="300" y="334" text-anchor="middle">${flowText}</text>
    </svg>
    <div class="ring-keys">
      ${row("pv", t("sceneRingPv"), fmt.w(live.pv), t("scenePeak", { v: fmt.w(pvPeak) }))}
      ${row("soc", t("sceneRingSoc"), live.energy === undefined ? "–" : `${fmt.n(live.energy, 1)} kWh`, live.reserve ? t("sceneReserve", { v: fmt.n(live.reserve, 0) }) : "")}
      ${row(importing ? "draw" : "feed", t("sceneRingGrid"), live.outage ? t("sceneGridCut") : fmt.w(live.grid), t("scenePeak", { v: fmt.w(gridPeak) }))}
      <p class="hint">${!c.ringHistory ? t("loading") : ahead ? t("sceneRingHint") : t("sceneRingNoForecast")}</p>
    </div>
  </div>`;
}

// ---------------------------------------------------------------- frame

const VIEW_LABEL: Record<SceneView, Key> = { scene: "sceneViewPicture", xray: "sceneViewXray", ring: "sceneViewRing" };

const PREVIEW: DeviceState = { soc: 62, phases: [0.8, 0.5, 0.65], flow: "idle" };

function devicePicker(c: PlantSceneCtx): TemplateResult {
  const { t } = c.i18n;
  const reported = plant.identity?.model;
  const found = detectModel(reported);
  const option = (id: DeviceChoice, model: DeviceModel, title: string, sub: string) => html`<button
    type="button"
    class="device-option ${c.deviceChoice === id ? "on" : ""}"
    role="radio"
    aria-checked=${c.deviceChoice === id}
    @click=${() => c.onDeviceChoice(id)}
  >
    <svg viewBox="-215 -355 430 365" aria-hidden="true">${deviceDrawing(model, PREVIEW)}</svg>
    <b>${title}</b><span>${sub}</span>
  </button>`;
  return html`<div class="device-picker">
    <div class="device-options" role="radiogroup" aria-label=${t("sceneDevice")}>
      ${option("auto", resolveModel("auto", reported), t("sceneAuto"), found ? DEVICE_NAMES[found] : t("sceneAutoUnknown"))}
      ${DEVICE_MODELS.map((id) => option(id, id, DEVICE_NAMES[id], t(`sceneDev_${id}` as Key)))}
    </div>
    <p class="hint">${t("sceneDeviceHint")}</p>
  </div>`;
}

function tiles(c: PlantSceneCtx, live: Live): TemplateResult {
  const { t } = c.i18n;
  const { fmt } = c;
  const kwh = (id: string): string | undefined => {
    const v = num(c.hass.states[id]);
    return v === undefined ? undefined : `${fmt.n(v, 1)} kWh`;
  };
  const tile = (label: string, value: string | undefined, sub?: string, warn = false) =>
    value === undefined ? nothing : html`<div class="card scene-tile ${warn ? "warn" : ""}"><span>${label}</span><b>${value}</b>${sub ? html`<small>${sub}</small>` : nothing}</div>`;
  const pct = (key: string): string | undefined => (plantValue(scalar(c, key)) === undefined ? undefined : formatPlant(scalar(c, key), fmt));
  const own = pct("selfConsumption");
  const discharged = kwh(E.dischargedToday);
  const fed = kwh(E.feedToday);
  const autonomy = c.hass.states[E.autonomy]?.state;
  const soh = sohValues(c);
  const cycles = packValues(c, "cycles");
  const status = !live.reachable ? t("sceneOffline") : live.outage ? t("plantEmergency") : live.fault ? t("sceneCheck") : t("sceneOk");
  return html`<div class="scene-tiles">
    ${tile(t("plantAutarky"), pct("autarky"), own ? `${t("plantSelf")} ${own}` : undefined)}
    ${tile(t("sceneChargedToday"), kwh(E.chargedToday), discharged ? t("sceneDischargedSub", { v: discharged }) : undefined)}
    ${tile(t("sceneImportToday"), kwh(E.importToday), fed ? t("sceneFedSub", { v: fed }) : undefined)}
    ${tile(t("autonomy"), autonomy && autonomy !== "unknown" && autonomy !== "unavailable" ? autonomy : undefined, t("autonomyHint"))}
    ${tile(t("plantSoh"), soh.length ? `${fmt.n(Math.min(...soh), 0)} %` : undefined, cycles.length ? `${fmt.n(Math.max(...cycles), 0)} ${t("plantCycles")}` : undefined)}
    ${tile(t("sceneStatus"), status, live.fault, !live.reachable || live.outage || !!live.fault)}
  </div>`;
}

/** Overview of the plant screen: picture, x-ray or day ring, then the key figures. */
export function plantScreen(c: PlantSceneCtx): TemplateResult {
  const hasPlant = Object.keys(plant.entities).length > 0 || plant.packs.length > 0;
  if (c.groupId || !hasPlant) return plantView(c);
  const { t } = c.i18n;
  const live = liveOf(c);
  const model = resolveModel(c.deviceChoice, plant.identity?.model);
  const view = c.sceneView;
  return plantView(
    c,
    html`<section class="card scene-card">
        <div class="scene-head">
          <div class="look-seg" role="radiogroup" aria-label=${t("sceneView")}>
            ${SCENE_VIEWS.map((id) => html`<button type="button" class=${view === id ? "on" : ""} role="radio" aria-checked=${view === id} @click=${() => c.onSceneView(id)}>${t(VIEW_LABEL[id])}</button>`)}
          </div>
          <button type="button" class="btn" aria-expanded=${c.devicePickerOpen} @click=${() => c.onDevicePicker(!c.devicePickerOpen)}>${t("sceneDevice")}: ${DEVICE_NAMES[model]}</button>
        </div>
        ${c.devicePickerOpen ? devicePicker(c) : nothing}
        ${view === "xray" ? sceneB(c, live, model) : view === "ring" ? sceneC(c, live) : sceneA(c, live, model)}
      </section>
      ${tiles(c, live)}`,
  );
}
