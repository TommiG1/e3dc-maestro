import type ApexChartsType from "apexcharts";
import type { Fmt } from "./format";
import type { I18n } from "./i18n";
import { calendarDay, type BalanceDay, type IstSeries } from "./history";
import type { ThemeId } from "./theme";
import {
  displaySlots,
  phaseBands,
  planSocPoints,
  planWindow,
  slotAction,
  slotSoc,
  splitGrid,
  toKw,
  type Point,
  type Slot,
  type SlotAction,
  type Trajectory,
} from "./transform";

type Opts = ApexChartsType.ApexOptions;

type Surface = { text: string; muted: string; faint: string; bg: string; grid: string; series: string; track: string; mode: "dark" | "light" };

const SURFACES: Record<ThemeId, Surface> = {
  dark: { text: "#e8edf7", muted: "#8b96ad", faint: "#5a6580", bg: "#070b14", grid: "rgba(255,255,255,0.06)", series: "#ffffff", track: "rgba(255,255,255,0.06)", mode: "dark" as const },
  classic: { text: "#152033", muted: "#5b6b80", faint: "#8b97a8", bg: "#eef2f6", grid: "rgba(21,32,51,0.08)", series: "#152033", track: "rgba(21,32,51,0.08)", mode: "light" as const },
  e3dc: { text: "#4a4a4a", muted: "#6e767c", faint: "#a4aaae", bg: "#f7f7f7", grid: "rgba(30,37,43,0.08)", series: "#4a4a4a", track: "rgba(30,37,43,0.08)", mode: "light" as const },
  oled: { text: "#e8e8e8", muted: "#9a9a9a", faint: "#5c5c5c", bg: "#000000", grid: "rgba(255,255,255,0.08)", series: "#ffffff", track: "rgba(255,255,255,0.08)", mode: "dark" as const },
  amber: { text: "#f3e7d8", muted: "#b39a80", faint: "#7a6450", bg: "#140e0a", grid: "rgba(243,231,216,0.08)", series: "#f3e7d8", track: "rgba(243,231,216,0.08)", mode: "dark" as const },
  leitstand: { text: "#d7e0e6", muted: "#8a9aa6", faint: "#556570", bg: "#0a0e12", grid: "rgba(215,224,230,0.1)", series: "#d7e0e6", track: "rgba(215,224,230,0.1)", mode: "dark" as const },
  tibber: { text: "#e6eef8", muted: "#8b9bb8", faint: "#5a6a88", bg: "#0b1020", grid: "rgba(230,238,248,0.08)", series: "#e6eef8", track: "rgba(230,238,248,0.08)", mode: "dark" as const },
};

let surface: Surface = SURFACES.dark;

/** Chart ink follows the panel look. Call this before building options. */
export function useChartTheme(theme: ThemeId): void {
  surface = SURFACES[theme];
}

export const COLORS = {
  pv: "#fbbf24",
  house: "#a78bfa",
  gridIn: "#f87171",
  gridOut: "#34d399",
  bat: "#22d3ee",
  accent: "#38bdf8",
  accent2: "#818cf8",
  get text() {
    return surface.text;
  },
  get muted() {
    return surface.muted;
  },
  get faint() {
    return surface.faint;
  },
  get bg() {
    return surface.bg;
  },
  get grid() {
    return surface.grid;
  },
  get series() {
    return surface.series;
  },
  get track() {
    return surface.track;
  },
  get mode() {
    return surface.mode;
  },
};

export const ACTION_COLOR: Record<SlotAction, string> = {
  charge: COLORS.gridOut,
  hold: COLORS.pv,
  release: COLORS.bat,
};

/** Forecast slots keep the action colour but are drawn more transparent. */
export const barFill = (s: Pick<Slot, "grid_charge_kwh" | "hold" | "forecast">): string => {
  const base = ACTION_COLOR[slotAction(s)];
  if (!s.forecast) return base;
  const hex = base.replace("#", "");
  if (hex.length !== 6) return base;
  const r = parseInt(hex.slice(0, 2), 16);
  const g = parseInt(hex.slice(2, 4), 16);
  const b = parseInt(hex.slice(4, 6), 16);
  return `rgba(${r},${g},${b},0.38)`;
};

const chartBase = (): Obj => ({
  chart: {
    background: "transparent",
    foreColor: COLORS.muted,
    fontFamily: "Inter, system-ui, sans-serif",
    toolbar: { show: false },
    animations: { enabled: false },
  },
  theme: { mode: COLORS.mode },
  grid: { borderColor: COLORS.grid, strokeDashArray: 4 },
  dataLabels: { enabled: false },
  legend: { show: false },
  tooltip: { theme: COLORS.mode },
});

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => !!v && typeof v === "object" && !Array.isArray(v);
const merge = (a: Obj, b: Obj): Obj => {
  const out: Obj = { ...a };
  for (const [k, v] of Object.entries(b)) out[k] = isObj(v) && isObj(out[k]) ? merge(out[k] as Obj, v) : v;
  return out;
};
const withBase = (o: Obj): Opts => merge(chartBase(), o) as unknown as Opts;

const nowMarker = (label: string, compact = false) => ({
  x: Date.now(),
  borderColor: COLORS.text,
  opacity: 0.6,
  label: {
    text: label,
    orientation: "horizontal",
    borderWidth: 0,
    style: {
      background: COLORS.text,
      color: COLORS.bg,
      fontWeight: 700,
      fontSize: compact ? "10px" : "12px",
      padding: compact ? { left: 4, right: 4, top: 2, bottom: 2 } : undefined,
    },
  },
});

/** Twelve finite monthly values, or nothing when the series is missing. */
export function asMonths(value: unknown): number[] | undefined {
  if (!Array.isArray(value) || value.length !== 12) return undefined;
  const months = value.map((item) => (typeof item === "number" && Number.isFinite(item) ? item : Number.NaN));
  return months.some((item) => Number.isNaN(item)) ? undefined : months;
}

/** Area for avoided import and a line for the baseline, one point per month. */
/** Grouped monthly cost bars per tariff (real flows vs Maestro). */
export function tariffReplayMonthOptions(
  language: string,
  series: { name: string; data: number[] }[],
): Opts {
  const months = Array.from({ length: 12 }, (_, index) =>
    new Intl.DateTimeFormat(language || "de", { month: "short" }).format(new Date(2024, index, 1)),
  );
  return withBase({
    chart: { type: "bar", height: 280, stacked: false },
    series: series.map((item) => ({ name: item.name, type: "bar", data: item.data })),
    colors: [COLORS.gridIn, COLORS.bat, COLORS.pv, COLORS.accent2],
    plotOptions: { bar: { borderRadius: 3, columnWidth: "72%" } },
    xaxis: { categories: months, axisBorder: { show: false }, axisTicks: { show: false } },
    yaxis: {
      min: 0,
      labels: { formatter: (value: number) => `${Math.round(value)}` },
      title: { text: "€" },
    },
    legend: { position: "top", horizontalAlign: "left", fontSize: "11px" },
    tooltip: { shared: true, intersect: false },
    dataLabels: { enabled: false },
  });
}

export function sizingYearOptions(language: string, avoided: number[], baseline: number[], avoidedName: string, baselineName: string): Opts {
  const months = Array.from({ length: 12 }, (_, index) =>
    new Intl.DateTimeFormat(language || "de", { month: "short" }).format(new Date(2024, index, 1)),
  );
  return withBase({
    chart: { type: "line", height: 260 },
    series: [
      { name: avoidedName, type: "area", data: avoided },
      { name: baselineName, type: "line", data: baseline },
    ],
    colors: [COLORS.bat, COLORS.gridIn],
    stroke: { curve: "smooth", width: [2.5, 1.5] },
    fill: {
      type: ["gradient", "solid"],
      gradient: { shadeIntensity: 0.2, opacityFrom: 0.45, opacityTo: 0.02, stops: [0, 100] },
    },
    xaxis: {
      categories: months,
      axisBorder: { show: false },
      axisTicks: { show: false },
    },
    yaxis: {
      min: 0,
      title: { text: "kWh" },
      labels: { formatter: (value: number) => String(Math.round(value)) },
    },
  });
}

const xaxis = (extra: Obj = {}) => ({
  type: "datetime",
  labels: { datetimeUTC: false, format: "HH:mm" },
  axisBorder: { show: false },
  axisTicks: { show: false },
  ...extra,
});

/** Power series the user can hide on the forecast chart (SoC stays). */
export type ForecastPowerKey = "pv" | "house" | "import" | "feed";

export const FORECAST_POWER_KEYS: readonly ForecastPowerKey[] = ["pv", "house", "import", "feed"];

const FORECAST_HIDDEN_KEY = "e3dc-maestro.forecast-hidden.v1";

export function parseForecastHidden(raw: unknown): Set<ForecastPowerKey> {
  if (!Array.isArray(raw)) return new Set();
  const allowed = new Set<string>(FORECAST_POWER_KEYS);
  return new Set(raw.filter((k): k is ForecastPowerKey => typeof k === "string" && allowed.has(k)));
}

export function loadForecastHidden(): Set<ForecastPowerKey> {
  try {
    return parseForecastHidden(JSON.parse(localStorage.getItem(FORECAST_HIDDEN_KEY) ?? "null"));
  } catch {
    return new Set();
  }
}

export function saveForecastHidden(hidden: ReadonlySet<ForecastPowerKey>): void {
  localStorage.setItem(FORECAST_HIDDEN_KEY, JSON.stringify([...hidden]));
}

const SHADOW_SOC_HIDDEN_KEY = "e3dc-maestro.shadow-soc-hidden.v1";

export function loadShadowSocHidden(): boolean {
  try {
    return localStorage.getItem(SHADOW_SOC_HIDDEN_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveShadowSocHidden(hidden: boolean): void {
  localStorage.setItem(SHADOW_SOC_HIDDEN_KEY, hidden ? "1" : "0");
}

const EXPECTED_SOC_HIDDEN_KEY = "e3dc-maestro.expected-soc-hidden.v1";

export function loadExpectedSocHidden(): boolean {
  try {
    return localStorage.getItem(EXPECTED_SOC_HIDDEN_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveExpectedSocHidden(hidden: boolean): void {
  localStorage.setItem(EXPECTED_SOC_HIDDEN_KEY, hidden ? "1" : "0");
}

const SHADOW_IMPORT_HIDDEN_KEY = "e3dc-maestro.shadow-import-hidden.v1";

export function loadShadowImportHidden(): boolean {
  try {
    return localStorage.getItem(SHADOW_IMPORT_HIDDEN_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveShadowImportHidden(hidden: boolean): void {
  localStorage.setItem(SHADOW_IMPORT_HIDDEN_KEY, hidden ? "1" : "0");
}

/** Reading modes for the forecast chart (persisted in the panel). */
export type ForecastViewMode = "balance" | "strategy" | "compare";

export const FORECAST_VIEW_MODES: readonly ForecastViewMode[] = ["balance", "strategy", "compare"];

const FORECAST_VIEW_KEY = "e3dc-maestro.forecast-view.v1";

export function parseForecastViewMode(raw: unknown): ForecastViewMode {
  return raw === "strategy" || raw === "compare" || raw === "balance" ? raw : "balance";
}

export function loadForecastViewMode(): ForecastViewMode {
  try {
    return parseForecastViewMode(localStorage.getItem(FORECAST_VIEW_KEY));
  } catch {
    return "balance";
  }
}

export function saveForecastViewMode(mode: ForecastViewMode): void {
  localStorage.setItem(FORECAST_VIEW_KEY, mode);
}

/** Compare needs shadow data; otherwise fall back to strategy. */
export function resolveForecastViewMode(mode: ForecastViewMode, planShadow: boolean): ForecastViewMode {
  if (mode === "compare" && !planShadow) return "strategy";
  return mode;
}

export interface ForecastInput {
  traj: Trajectory;
  targetSoc: number | undefined;
  /** When set (price-plan slots with SoC), replaces the generic SoC trajectory — except in shadow mode. */
  planSoc: Point[] | undefined;
  /** Plan exists but does not control the battery: show trajectory + plan SoC side by side. */
  planShadow?: boolean;
  /** Hide the simulated plan SoC while still in shadow mode. */
  hideShadowSoc?: boolean;
  /** Hide the expected / primary SoC series. */
  hideExpectedSoc?: boolean;
  /** Hide the simulated plan grid-import overlay. */
  hideShadowImport?: boolean;
  /** Planned grid draw (kW) from price-plan slots — shown beside real import in shadow mode. */
  planImport?: Point[];
  ist: IstSeries | undefined;
  showIst: boolean;
  /** Power series to omit. */
  hiddenPower?: ReadonlySet<ForecastPowerKey>;
  /**
   * Reading mode. `balance` = power + main SoC; `strategy` = SoC + phases (no power stack);
   * `compare` = shadow expected vs plan (+ import). Defaults to `balance`.
   */
  mode?: ForecastViewMode;
  /** Narrow screens: less chrome, more plot width. */
  compact?: boolean;
  /** Fired when the user zooms / brushes the forecast chart. */
  onZoom?: (from: number, to: number) => void;
  /** Fired after Apex finishes a layout pass — used to align HTML overlays. */
  onLayout?: () => void;
  fmt: Fmt;
  i18n: I18n;
}

export function forecastOptions({ traj, targetSoc, planSoc, planShadow, hideShadowSoc, hideExpectedSoc, hideShadowImport, planImport, ist, showIst, hiddenPower, mode: modeIn, compact, onZoom, onLayout, fmt, i18n }: ForecastInput): Opts {
  const { imp, exp } = splitGrid(traj.grid_points);
  const hasPlanSoc = !!planSoc && planSoc.length >= 2;
  // Shadow: plan does not actuate — keep real trajectory (cyan); optionally overlay plan SoC.
  // Controlling: plan SoC is the forecast that will happen.
  const inShadow = hasPlanSoc && !!planShadow;
  const mode = resolveForecastViewMode(modeIn ?? "balance", inShadow);

  // Mode gates which layers appear (legend toggles still apply within the mode).
  const hideAllPower = mode === "strategy";
  const comparePower = mode === "compare"; // only import (+ shadow import), no PV/house/feed
  const allowShadow = mode === "strategy" || mode === "compare";
  const showPhaseBands = mode !== "compare";

  const showShadowSoc = allowShadow && inShadow && !hideShadowSoc && !!planSoc;
  const showExpectedSoc = !hideExpectedSoc;
  const showShadowCompare = showShadowSoc; // used below for axis / ist bridge
  const expectedSeries = inShadow || !hasPlanSoc ? traj.trajectory_points : planSoc!;
  const expectedName = inShadow
    ? i18n.t("legendSocExpected")
    : hasPlanSoc
      ? i18n.t("legendPlanSoc")
      : i18n.t("legendSoc");
  const hidden = new Set<ForecastPowerKey>(hiddenPower ?? []);
  if (hideAllPower) for (const k of FORECAST_POWER_KEYS) hidden.add(k);
  if (comparePower) {
    hidden.add("pv");
    hidden.add("house");
    hidden.add("feed");
  }
  const bands = showPhaseBands
    ? phaseBands(traj.trajectory_phases, traj.trajectory_points).map((b) => {
        const ann: Obj = { x: b.x, x2: b.x2, fillColor: COLORS.accent, opacity: compact ? 0.08 : 0.05 };
        // Vertical phase names eat plot width on phones; keep the tint, drop the text.
        if (!compact && b.x2 - b.x >= 30 * 60e3) {
          ann.label = {
            text: i18n.phase(b.phase),
            borderWidth: 0,
            orientation: "vertical",
            position: "top",
            offsetX: 10,
            offsetY: 10,
            style: { background: "transparent", color: COLORS.muted, fontSize: "11px" },
          };
        }
        return ann;
      })
    : [];

  type PowerDef = {
    key: ForecastPowerKey;
    name: string;
    type: string;
    data: Point[];
    color: string;
    width: number;
    dash: number;
    fill: string;
  };
  const powerDefs: PowerDef[] = [
    { key: "pv", name: i18n.t("legendPv"), type: "area", data: toKw(traj.pv_points), color: COLORS.pv, width: 2, dash: 0, fill: "gradient" },
    { key: "house", name: i18n.t("legendHouse"), type: "line", data: toKw(traj.house_points), color: COLORS.house, width: 2, dash: 4, fill: "solid" },
    { key: "import", name: i18n.t("legendImport"), type: "area", data: imp, color: COLORS.gridIn, width: 1.5, dash: 0, fill: "gradient" },
    { key: "feed", name: i18n.t("legendFeed"), type: "area", data: exp, color: COLORS.gridOut, width: 1.5, dash: 0, fill: "gradient" },
  ];
  const visible = powerDefs.filter((d) => !hidden.has(d.key));
  const showPlanImport =
    allowShadow && inShadow && !hideShadowImport && !!planImport && planImport.length >= 2;
  const planImportName = i18n.t("legendImportShadow");
  const powerAxisName = visible[0]?.name ?? (showPlanImport ? planImportName : i18n.t("legendPv"));

  const series: Obj[] = visible.map((d) => ({ name: d.name, type: d.type, data: d.data }));
  const colors: string[] = visible.map((d) => d.color);
  const widths: number[] = visible.map((d) => d.width);
  const dashes: number[] = visible.map((d) => d.dash);
  const curves: string[] = visible.map(() => "smooth");
  const fillTypes: string[] = visible.map((d) => d.fill);
  const kwLabels = {
    formatter: (v: number) => fmt.n(v, compact ? 0 : 1),
    style: compact ? { fontSize: "10px" } : undefined,
    offsetX: compact ? -2 : 0,
  };
  const yaxis: Obj[] = visible.map((_, i) =>
    i === 0
      ? {
          seriesName: powerAxisName,
          min: 0,
          tickAmount: compact ? 4 : undefined,
          title: compact ? { text: undefined } : { text: "kW" },
          labels: kwLabels,
        }
      : { seriesName: powerAxisName, show: false },
  );

  // Shadow import stays even when the real import series is hidden — that's the point of the compare.
  if (showPlanImport && planImport) {
    const ownKwAxis = visible.length === 0;
    series.push({ name: planImportName, type: "line", data: planImport });
    colors.push(COLORS.gridIn);
    widths.push(compact ? 1.75 : 2);
    dashes.push(6);
    curves.push("stepline");
    fillTypes.push("solid");
    yaxis.push(
      ownKwAxis
        ? {
            seriesName: powerAxisName,
            min: 0,
            tickAmount: compact ? 4 : undefined,
            title: compact ? { text: undefined } : { text: "kW" },
            labels: kwLabels,
          }
        : { seriesName: powerAxisName, show: false },
    );
  }

  const socAxisName = showExpectedSoc
    ? expectedName
    : showShadowCompare
      ? i18n.t("legendPlanSocShadow")
      : expectedName;
  const socPctIndexes = new Set<number>();
  let socIndex = -1;

  const pushSocAxis = (name: string, data: Point[], color: string, width: number, dash: number, primary: boolean) => {
    const idx = series.length;
    series.push({ name, type: "line", data });
    colors.push(color);
    widths.push(width);
    dashes.push(dash);
    curves.push("smooth");
    fillTypes.push("solid");
    socPctIndexes.add(idx);
    if (primary) {
      socIndex = idx;
      yaxis.push({
        seriesName: socAxisName,
        opposite: visible.length > 0 || showPlanImport,
        min: 0,
        max: 100,
        tickAmount: compact ? 4 : 5,
        title: compact ? { text: undefined } : { text: "SoC %" },
        labels: {
          formatter: (v: number) => `${Math.round(v)}%`,
          style: compact ? { fontSize: "10px" } : undefined,
          offsetX: compact ? 2 : 0,
        },
      });
    } else {
      yaxis.push({ seriesName: socAxisName, opposite: true, min: 0, max: 100, show: false });
    }
  };

  if (showExpectedSoc) {
    pushSocAxis(expectedName, expectedSeries, COLORS.bat, compact ? 2.75 : 3.5, 0, true);
  }
  if (showShadowSoc && planSoc) {
    pushSocAxis(
      i18n.t("legendPlanSocShadow"),
      planSoc,
      COLORS.accent2,
      compact ? 2 : 2.5,
      6,
      !showExpectedSoc,
    );
  }

  let actualFrom = -1;
  if (showIst && ist && (ist.pv.length > 1 || ist.house.length > 1 || ist.soc.length > 1)) {
    actualFrom = series.length;
    // Close the gap at "now": extend each actual line to the first forecast point.
    const bridge = (actual: Point[], forecast: Point[]): Point[] => {
      const last = actual[actual.length - 1];
      const first = forecast[0];
      return last && first && first[0] > last[0] ? [...actual, first] : actual;
    };
    const pushActual = (name: string, data: Point[], color: string, onSocAxis: boolean) => {
      series.push({ name, type: "line", data });
      colors.push(color);
      widths.push(1.5);
      dashes.push(0);
      curves.push("smooth");
      fillTypes.push("solid");
      if (onSocAxis && socIndex >= 0) {
        socPctIndexes.add(series.length - 1);
        yaxis.push({ seriesName: socAxisName, opposite: true, min: 0, max: 100, show: false });
      } else if (onSocAxis) {
        // No forecast SoC left — still plot Ist on a SoC axis.
        socIndex = series.length - 1;
        socPctIndexes.add(socIndex);
        yaxis.push({
          seriesName: name,
          opposite: visible.length > 0 || showPlanImport,
          min: 0,
          max: 100,
          tickAmount: compact ? 4 : 5,
          title: compact ? { text: undefined } : { text: "SoC %" },
          labels: {
            formatter: (v: number) => `${Math.round(v)}%`,
            style: compact ? { fontSize: "10px" } : undefined,
            offsetX: compact ? 2 : 0,
          },
        });
      } else {
        yaxis.push({ seriesName: powerAxisName, show: false });
      }
    };
    // Ist power only in balance (and compare import); strategy is SoC-focused.
    if (mode === "balance" || mode === "compare") {
      if (!hidden.has("pv") && ist.pv.length > 1) {
        pushActual(`${i18n.t("legendPv")} ${i18n.t("legendActual")}`, toKw(bridge(ist.pv, traj.pv_points)), COLORS.pv, false);
      }
      if (!hidden.has("house") && ist.house.length > 1) {
        pushActual(`${i18n.t("legendHouse")} ${i18n.t("legendActual")}`, toKw(bridge(ist.house, traj.house_points)), COLORS.house, false);
      }
    }
    if (ist.soc.length > 1) {
      const bridgeTo = showExpectedSoc ? expectedSeries : showShadowCompare && planSoc ? planSoc : expectedSeries;
      pushActual(`${i18n.t("legendSoc")} ${i18n.t("legendActual")}`, bridge(ist.soc, bridgeTo), COLORS.bat, true);
    }
  }

  const lineAtTop = targetSoc !== undefined && targetSoc >= 90;
  return withBase({
    chart: {
      id: "fc",
      type: "line",
      height: compact ? 300 : 420,
      zoom: { enabled: true, type: "x" },
      toolbar: { show: false, autoSelected: "zoom" },
      parentHeightOffset: compact ? 0 : undefined,
      events: {
        zoomed: (_ctx: unknown, opts?: { xaxis?: { min?: number; max?: number } }) => {
          const min = opts?.xaxis?.min;
          const max = opts?.xaxis?.max;
          if (typeof min === "number" && typeof max === "number" && max > min) onZoom?.(min, max);
          onLayout?.();
        },
        mounted: () => onLayout?.(),
        updated: () => onLayout?.(),
      },
    },
    grid: {
      padding: compact
        ? { top: lineAtTop ? 22 : 4, left: 4, right: 4, bottom: 0 }
        : { top: lineAtTop ? 28 : 8 },
    },
    series,
    colors,
    stroke: { width: widths, curve: curves, dashArray: dashes },
    fill: {
      type: fillTypes,
      gradient: { opacityFrom: 0.45, opacityTo: 0.02 },
      opacity: series.map((_, i) => (actualFrom >= 0 && i >= actualFrom ? 0.55 : 1)),
    },
    xaxis: xaxis({
      tooltip: { enabled: false },
      ...(compact
        ? { labels: { datetimeUTC: false, format: "HH:mm", style: { fontSize: "10px" } }, tickAmount: 4 }
        : {}),
    }),
    yaxis,
    tooltip: {
      shared: true,
      intersect: false,
      x: { format: "HH:mm" },
      y: {
        formatter: (v: number | null, o?: { seriesIndex: number }) =>
          v == null ? "–" : socPctIndexes.has(o?.seriesIndex ?? -1) ? `${fmt.n(v)} %` : `${fmt.n(v, 2)} kW`,
      },
    },
    markers: { size: 0, hover: { size: compact ? 4 : 5 } },
    annotations: {
      xaxis: [...bands, nowMarker(i18n.t("now"), compact)],
      yaxis:
        targetSoc === undefined || socIndex < 0
          ? []
          : [
              {
                y: targetSoc,
                yAxisIndex: socIndex,
                borderColor: COLORS.accent2,
                strokeDashArray: 6,
                label: {
                  text: compact ? `${Math.round(targetSoc)}%` : i18n.t("targetLabel", { v: Math.round(targetSoc) }),
                  position: "right",
                  textAnchor: "end",
                  offsetX: compact ? -4 : -8,
                  // Apex places the baseline at y + offsetY - 3. Negative offsetY lifts the label off the line.
                  offsetY: compact ? -12 : -16,
                  borderWidth: 0,
                  style: {
                    background: "rgba(7,11,20,.85)",
                    color: "#c7d2fe",
                    fontSize: compact ? "10px" : "12px",
                    padding: { left: compact ? 4 : 6, right: compact ? 4 : 6, top: 2, bottom: 2 },
                  },
                },
              },
            ],
    },
  });
}

/**
 * `win` is the visible forecast window; the brush selection drives the main chart, so it must follow it.
 * `extent` is the full x-range of the main chart (Ist plus trajectory). The brush axis must span the same
 * range, otherwise both charts share a pixel width but not a time scale.
 */
export function brushOptions(
  traj: Trajectory,
  win?: { from: number; to: number },
  extent?: { from: number; to: number },
  ist?: Pick<IstSeries, "pv" | "house">,
): Opts {
  // Ist history in front of the forecast, so the strip shows the same curves as the chart above it.
  const t0 = traj.trajectory_points[0][0];
  const withIst = (actual: Point[] | undefined, forecast: Point[]): Point[] =>
    actual?.length ? [...actual.filter((p) => p[0] < t0), ...forecast] : forecast;
  const x0 = win?.from ?? traj.trajectory_points[0][0];
  const x1 = win?.to ?? traj.trajectory_points[traj.trajectory_points.length - 1][0];
  return withBase({
    chart: {
      id: "fc-brush",
      type: "area",
      height: 90,
      brush: { enabled: true, target: "fc" },
      selection: { enabled: true, xaxis: { min: x0, max: x1 }, fill: { color: COLORS.accent, opacity: 0.12 }, stroke: { color: COLORS.accent } },
    },
    series: [
      { name: "PV", data: toKw(withIst(ist?.pv, traj.pv_points)) },
      { name: "House", data: toKw(withIst(ist?.house, traj.house_points)) },
    ],
    colors: [COLORS.pv, COLORS.house],
    stroke: { width: 1.5, curve: "smooth" },
    fill: { type: "gradient", gradient: { opacityFrom: 0.35, opacityTo: 0 } },
    xaxis: xaxis(extent ? { min: extent.from, max: extent.to } : {}),
    yaxis: { show: false, min: 0 },
    grid: { show: false },
    tooltip: { enabled: false },
  });
}

export interface PlanInput {
  slots: Slot[];
  fmt: Fmt;
  i18n: I18n;
  /** Narrow screens: less chrome, more plot width. */
  compact?: boolean;
  /** Fired when the user zooms the price-plan chart. */
  onZoom?: (from: number, to: number) => void;
  /** Fired after Apex finishes a layout pass — used to align the slot strip. */
  onLayout?: () => void;
}

export function planOptions({ slots: allSlots, fmt, i18n, compact, onZoom, onLayout }: PlanInput): Opts {
  const slots = displaySlots(allSlots);
  const ts = (s: Slot) => Date.parse(s.start);
  /** Slot end = next start (or +hours). Columns are centered on the slot mid so they fill [start,end). */
  const slotEnd = (i: number): number => {
    const t0 = ts(slots[i]);
    if (i + 1 < slots.length) {
      const t1 = ts(slots[i + 1]);
      if (Number.isFinite(t1) && t1 > t0) return t1;
    }
    const h = typeof slots[i].hours === "number" && slots[i].hours! > 0 ? slots[i].hours! : 1;
    return t0 + h * 3600e3;
  };
  const actionLabel = (s: Slot) => {
    const a = slotAction(s);
    return a === "charge"
      ? i18n.t("slotCharge", { kwh: fmt.n(s.grid_charge_kwh, 2) })
      : a === "hold"
        ? i18n.t("slotHold")
        : i18n.t("slotRelease");
  };
  const row = (label: string, value: string) =>
    `<div style="display:flex;justify-content:space-between;gap:12px;color:${COLORS.muted}"><span>${label}</span><b style="color:${COLORS.text}">${value}</b></div>`;
  const labelStyle = compact ? { fontSize: "10px" } : undefined;
  const win = planWindow(slots);

  return withBase({
    chart: {
      type: "line",
      height: compact ? 280 : 360,
      zoom: { enabled: true, type: "x" },
      toolbar: { show: false, autoSelected: "zoom" },
      parentHeightOffset: compact ? 0 : undefined,
      events: {
        zoomed: (_ctx: unknown, opts?: { xaxis?: { min?: number; max?: number } }) => {
          const min = opts?.xaxis?.min;
          const max = opts?.xaxis?.max;
          if (typeof min === "number" && typeof max === "number" && max > min) onZoom?.(min, max);
          onLayout?.();
        },
        mounted: () => onLayout?.(),
        updated: () => onLayout?.(),
      },
    },
    grid: compact ? { padding: { top: 4, left: 4, right: 4, bottom: 0 } } : undefined,
    series: [
      {
        name: i18n.t("slotPrice"),
        type: "column",
        // Midpoint + ~100% columnWidth ≈ one bar per slot interval (matches the strip below).
        data: slots.map((s, i) => {
          const t0 = ts(s);
          const t1 = slotEnd(i);
          return { x: (t0 + t1) / 2, y: +(s.price * 100).toFixed(1), fillColor: barFill(s) };
        }),
      },
      // End-of-slot SoC at slot boundaries (same mapping as the forecast shadow SoC).
      { name: i18n.t("legendPlanSoc"), type: "line", data: planSocPoints(slots) },
    ],
    colors: [COLORS.bat, COLORS.series],
    // Straight SoC ramps through each slot; stepline would jump at the boundary only.
    stroke: { width: [0, compact ? 2 : 2.5], curve: ["straight", "straight"] },
    plotOptions: {
      bar: {
        columnWidth: compact ? "96%" : "100%",
        borderRadius: compact ? 2 : 3,
        borderRadiusApplication: "end",
      },
    },
    fill: { opacity: [0.85, 1] },
    // Same [from,to] as the HTML strip — otherwise Apex pads to midpoints and drifts.
    xaxis: xaxis({
      min: win.from,
      max: win.to,
      ...(compact
        ? { labels: { datetimeUTC: false, format: "HH:mm", style: { fontSize: "10px" } }, tickAmount: 4 }
        : {}),
    }),
    yaxis: [
      {
        tickAmount: compact ? 4 : undefined,
        title: compact ? { text: undefined } : { text: "ct/kWh" },
        labels: { formatter: (v: number) => fmt.n(v, 0), style: labelStyle, offsetX: compact ? -2 : 0 },
      },
      {
        opposite: true,
        min: 0,
        max: 100,
        tickAmount: compact ? 4 : undefined,
        title: compact ? { text: undefined } : { text: "SoC %" },
        labels: {
          formatter: (v: number) => `${Math.round(v)}%`,
          style: labelStyle,
          offsetX: compact ? 2 : 0,
        },
      },
    ],
    tooltip: {
      shared: true,
      intersect: false,
      custom: ({ dataPointIndex }: { dataPointIndex: number }) => {
        const s = slots[dataPointIndex];
        if (!s) return "";
        return `<div style="padding:${compact ? "10px 12px" : "12px 14px"};min-width:${compact ? "160px" : "190px"};max-width:min(280px,90vw)">
          <div style="font-weight:700;margin-bottom:8px">${fmt.dayTime(s.start)}</div>
          ${row(i18n.t("slotPrice"), `${fmt.n(s.price * 100)} ct`)}
          ${row(i18n.t("slotSoc"), `${fmt.n(slotSoc(s))} %`)}
          ${row(i18n.t("slotConsumption"), `${fmt.n(s.consumption_kwh, 2)} kWh`)}
          <div style="margin-top:8px;color:${ACTION_COLOR[slotAction(s)]};font-weight:600">${actionLabel(s)}${s.forecast ? ` · ${i18n.t("legendForecast")}` : ""}</div></div>`;
      },
    },
    annotations: { xaxis: [nowMarker(i18n.t("now"), compact)] },
  });
}

/** Arc of the battery ring. 0 is the lower left, 1 the lower right, clockwise over the top. */
export function socArc(fromPct: number, toPct: number, cx = 100, cy = 92, r = 72): string {
  const from = Math.min(1, Math.max(0, fromPct));
  const to = Math.min(1, Math.max(0, toPct));
  if (to - from < 0.001) return "";
  const start = 135;
  const sweep = 270;
  const at = (pct: number) => {
    const rad = ((start + sweep * pct) * Math.PI) / 180;
    return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
  };
  const a = at(from);
  const b = at(to);
  const large = sweep * (to - from) > 180 ? 1 : 0;
  return `M ${a.x.toFixed(2)} ${a.y.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${b.x.toFixed(2)} ${b.y.toFixed(2)}`;
}

/** Conic fill for the battery ring. 0 sits at the lower left and runs clockwise over the top. */
export function socRingGradient(soc: number, reserve?: number): string {
  const clamp = (value: number) => Math.min(1, Math.max(0, value / 100));
  const socPct = clamp(soc);
  const reservePct = reserve === undefined ? undefined : clamp(reserve);
  const sweep = 270;
  const deg = (pct: number) => `${+(pct * sweep).toFixed(2)}deg`;
  const stops: string[] = [];
  const band = (color: string, from: number, to: number) => {
    if (to - from < 0.001) return;
    stops.push(`${color} ${deg(from)}`, `${color} ${deg(to)}`);
  };
  const split = reservePct === undefined ? 0 : Math.min(socPct, reservePct);
  // Same palette as the flow: SoC = --bat, Notstrom-Sockel = --warn (filled + empty zone).
  if (reservePct !== undefined && reservePct > 0) {
    band("var(--warn)", 0, split);
    band("color-mix(in srgb, var(--warn) 40%, transparent)", split, reservePct);
  }
  const chargeFrom = reservePct === undefined ? 0 : split;
  if (socPct > chargeFrom) {
    stops.push(
      `var(--bat) ${deg(chargeFrom)}`,
      `color-mix(in srgb, var(--bat) 55%, white) ${deg(socPct)}`,
    );
  }
  band("var(--switch-track)", Math.max(socPct, reservePct ?? 0), 1);
  stops.push(`transparent ${deg(1)}`, "transparent 360deg");
  return `conic-gradient(from 225deg, ${stops.join(", ")})`;
}

export function ringOptions(soc: number, label: string): Opts {
  return withBase({
    chart: { type: "radialBar", height: 270, sparkline: { enabled: true } },
    series: [soc],
    colors: [COLORS.bat],
    fill: { type: "gradient", gradient: { shade: COLORS.mode, type: "horizontal", gradientToColors: [COLORS.accent2], stops: [0, 100] } },
    plotOptions: {
      radialBar: {
        hollow: { size: "68%" },
        startAngle: -135,
        endAngle: 135,
        track: { background: COLORS.track, strokeWidth: "100%" },
        dataLabels: {
          name: { show: true, offsetY: 26, color: COLORS.muted, fontSize: "13px" },
          value: { offsetY: -14, fontSize: "46px", fontWeight: 800, color: COLORS.text, formatter: (v: number) => `${Math.round(v)}%` },
        },
      },
    },
    stroke: { lineCap: "round" },
    labels: [label],
  });
}

/** L1–L3 of one phase group over time, in kW. */
export function phaseHistoryOptions(series: { name: string; points: Point[] }[], fmt: Fmt): Opts {
  return withBase({
    chart: { type: "line", height: 220 },
    series: series.map((item) => ({ name: item.name, data: toKw(item.points) })),
    colors: [COLORS.accent, COLORS.house, COLORS.pv],
    stroke: { width: 2, curve: "smooth" },
    legend: { show: false },
    xaxis: xaxis(),
    yaxis: { decimalsInFloat: 1, title: { text: "kW" }, labels: { formatter: (v: number) => fmt.n(v, 1) } },
    tooltip: { shared: true, intersect: false, x: { format: "dd.MM. HH:mm" }, y: { formatter: (v: number) => `${fmt.n(v, 2)} kW` } },
  });
}

/** Signed power over time, in kW. */
export function powerHistoryOptions(data: Point[], color: string, fmt: Fmt): Opts {
  return withBase({
    chart: { type: "area", height: 280 },
    series: [{ data: toKw(data) }],
    colors: [color],
    stroke: { width: 2, curve: "smooth" },
    fill: { type: "gradient", gradient: { opacityFrom: 0.32, opacityTo: 0.02 } },
    xaxis: xaxis(),
    yaxis: { decimalsInFloat: 1, title: { text: "kW" }, labels: { formatter: (v: number) => fmt.n(v, 1) } },
    tooltip: { x: { format: "dd.MM. HH:mm" }, y: { formatter: (v: number) => `${fmt.n(v, 2)} kW` } },
  });
}

export const WALLBOX_COLOR = "#2dd4bf";

/** PV surplus (area) against wallbox power (line) with the dashed start threshold, in kW. */
export function wallboxDayOptions(input: { surplus: Point[]; wallbox: Point[]; startW?: number; names: [string, string, string]; fmt: Fmt }): Opts {
  const { surplus, wallbox, startW, names, fmt } = input;
  return withBase({
    chart: { type: "line", height: 260 },
    series: [
      { name: names[0], type: "area", data: toKw(surplus) },
      { name: names[1], type: "line", data: toKw(wallbox) },
    ],
    colors: [COLORS.pv, WALLBOX_COLOR],
    stroke: { width: [1.5, 2.5], curve: "stepline" },
    fill: { type: ["gradient", "solid"], gradient: { opacityFrom: 0.3, opacityTo: 0.03 } },
    legend: { show: true, position: "top", horizontalAlign: "left" },
    annotations:
      startW && startW > 0
        ? {
            yaxis: [
              {
                y: startW / 1000,
                borderColor: COLORS.muted,
                strokeDashArray: 5,
                label: { text: names[2], borderWidth: 0, style: { background: "transparent", color: COLORS.muted } },
              },
            ],
          }
        : {},
    xaxis: xaxis(),
    yaxis: { min: 0, decimalsInFloat: 1, title: { text: "kW" }, labels: { formatter: (v: number) => fmt.n(v, 1) } },
    tooltip: { shared: true, intersect: false, x: { format: "dd.MM. HH:mm" }, y: { formatter: (v: number) => `${fmt.n(v, 2)} kW` } },
  });
}

/** Daily wallbox energy as columns, in kWh. */
export function wallboxDaysOptions(days: { ts: number; kwh: number }[], name: string, fmt: Fmt): Opts {
  return withBase({
    chart: { type: "bar", height: 200 },
    series: [{ name, data: days.map((d) => [d.ts, Math.round(d.kwh * 10) / 10]) }],
    colors: [WALLBOX_COLOR],
    plotOptions: { bar: { columnWidth: "70%", borderRadius: 3 } },
    xaxis: xaxis({ labels: { datetimeUTC: false, format: "dd.MM." } }),
    yaxis: { min: 0, decimalsInFloat: 0, labels: { formatter: (v: number) => fmt.n(v, 0) } },
    tooltip: { x: { format: "ddd dd.MM." }, y: { formatter: (v: number) => `${fmt.n(v, 1)} kWh` } },
  });
}

export function sparkOptions(data: Point[], color: string): Opts {
  return withBase({
    chart: { type: "area", height: 56, sparkline: { enabled: true } },
    series: [{ data }],
    colors: [color],
    stroke: { width: 2, curve: "smooth" },
    fill: { type: "gradient", gradient: { opacityFrom: 0.35, opacityTo: 0 } },
    xaxis: { type: "datetime" },
    tooltip: { enabled: false },
  });
}

export interface BalancePulseInput {
  days: BalanceDay[];
  fmt: Fmt;
  i18n: I18n;
  /** One bar per month (year pulse); labels and click hint adapt. */
  monthly?: boolean;
  onDay?: (day: string) => void;
}

const pulseBarColor = (value: number, today: boolean): string => {
  if (value >= 0) return today ? "#6ee7b7" : "rgba(52, 211, 153, 0.78)";
  return today ? "#fca5a5" : "rgba(248, 113, 113, 0.78)";
};

const pulseDayLabel = (ts: number, loc: string, dense: boolean, monthly = false): string => {
  const d = new Date(ts);
  if (monthly) return d.toLocaleDateString(loc, { month: "short" });
  if (dense) return d.toLocaleDateString(loc, { day: "numeric" });
  return d.toLocaleDateString(loc, { weekday: "short", day: "numeric" });
};

const pulseNiceCeil = (value: number): number => {
  if (!Number.isFinite(value) || value === 0) return 0;
  const sign = value < 0 ? -1 : 1;
  const abs = Math.abs(value);
  const exp = Math.floor(Math.log10(abs));
  const frac = abs / 10 ** exp;
  const nice = frac <= 1 ? 1 : frac <= 2 ? 2 : frac <= 5 ? 5 : 10;
  return sign * nice * 10 ** exp;
};

const pulseNiceFloor = (value: number): number => {
  if (!Number.isFinite(value) || value === 0) return 0;
  return -pulseNiceCeil(-value);
};

/**
 * Twin y-axes share one horizontal zero. Without this, a positive cumulative
 * line sits under the daily-balance zero whenever the left axis dips below 0.
 */
export function alignTwinAxisZeros(
  primaryValues: number[],
  secondaryValues: number[],
  pad = 0.1,
): { primary: { min: number; max: number }; secondary: { min: number; max: number } } {
  const pVals = primaryValues.filter((v) => Number.isFinite(v));
  const sVals = secondaryValues.filter((v) => Number.isFinite(v));
  let pMin = pVals.length ? Math.min(...pVals, 0) : 0;
  let pMax = pVals.length ? Math.max(...pVals, 0) : 1;
  const pSpan = pMax - pMin || 1;
  pMin -= pSpan * pad;
  pMax += pSpan * pad;
  if (pMin > 0) pMin = 0;
  if (pMax < 0) pMax = 0;
  pMin = pulseNiceFloor(pMin);
  pMax = pulseNiceCeil(pMax);
  if (pMin === pMax) {
    pMin = Math.min(0, pMin - 1);
    pMax = Math.max(0, pMax + 1);
  }

  const sDataMin = sVals.length ? Math.min(...sVals) : 0;
  const sDataMax = sVals.length ? Math.max(...sVals) : 1;
  const pRange = pMax - pMin;
  const zeroFrac = (0 - pMin) / pRange;

  if (zeroFrac <= 1e-6) {
    const sMax = pulseNiceCeil(Math.max(sDataMax, 0) * (1 + pad) || 1);
    return { primary: { min: pMin, max: pMax }, secondary: { min: 0, max: Math.max(sMax, 1) } };
  }
  if (zeroFrac >= 1 - 1e-6) {
    const sMin = pulseNiceFloor(Math.min(sDataMin, 0) * (1 + pad) || -1);
    return { primary: { min: pMin, max: pMax }, secondary: { min: Math.min(sMin, -1), max: 0 } };
  }

  const needBelow = Math.max(0, -Math.min(sDataMin, 0));
  const needAbove = Math.max(0, Math.max(sDataMax, 0));
  const total =
    Math.max(needBelow / zeroFrac, needAbove / (1 - zeroFrac), Number.EPSILON) * (1 + pad);
  // Keep zeroFrac exact; round the positive side up so ticks stay readable.
  const sMax = pulseNiceCeil((1 - zeroFrac) * total);
  const sMin = sMax === 0 ? pulseNiceFloor(-zeroFrac * total) : -(zeroFrac / (1 - zeroFrac)) * sMax;
  return { primary: { min: pMin, max: pMax }, secondary: { min: sMin, max: Math.max(sMax, 1e-6) } };
}

/** Diverging daily (or monthly) balance bars (left €) plus cumulative running total (right €). */
export function balancePulseOptions({ days, fmt, i18n, monthly, onDay }: BalancePulseInput): Opts {
  const todayKey = calendarDay();
  const monthKey = todayKey.slice(0, 7);
  const dense = !monthly && days.length > 14;
  const row = (label: string, value: string, accent?: string) =>
    `<div style="display:flex;justify-content:space-between;gap:18px;color:${COLORS.muted}"><span>${label}</span><b style="color:${accent ?? COLORS.text};font-variant-numeric:tabular-nums">${value}</b></div>`;
  let running = 0;
  const labelOf = (ts: number) => pulseDayLabel(ts, fmt.loc, dense, monthly);
  const categories = days.map((d) => labelOf(d.ts));
  const columns = days.map((d) => {
    const current = monthly ? d.day.startsWith(monthKey) : d.day === todayKey;
    return {
      x: labelOf(d.ts),
      y: d.balance === undefined ? null : +d.balance.toFixed(2),
      fillColor: d.balance === undefined ? COLORS.faint : pulseBarColor(d.balance, current),
    };
  });
  const cumulative = days.map((d) => {
    if (d.balance !== undefined) running += d.balance;
    return { x: labelOf(d.ts), y: +running.toFixed(2) };
  });
  const axes = alignTwinAxisZeros(
    columns.map((p) => p.y).filter((v): v is number => v !== null),
    cumulative.map((p) => p.y),
  );
  const todayIndex = days.findIndex((d) => (monthly ? d.day.startsWith(monthKey) : d.day === todayKey));
  const dailyName = i18n.t(monthly ? "pulseMonthly" : "pulseDaily");
  const sumName = i18n.t("pulseCumulative");
  const axisTitle = (text: string, color: string) => ({
    text,
    offsetX: 0,
    offsetY: 0,
    style: { color, fontSize: "12px", fontWeight: 700, fontFamily: "Inter, system-ui, sans-serif" },
  });

  return withBase({
    chart: {
      type: "line",
      height: 268,
      parentHeightOffset: 0,
      animations: {
        enabled: true,
        speed: 480,
        animateGradually: { enabled: true, delay: 24 },
        dynamicAnimation: { enabled: false },
      },
      events: {
        click: (_event: unknown, _ctx: unknown, config: { dataPointIndex?: number; seriesIndex?: number }) => {
          const index = config.dataPointIndex;
          if (index === undefined || index < 0 || (config.seriesIndex ?? 0) > 0) return;
          const day = days[index];
          if (day) onDay?.(day.day);
        },
      },
    },
    series: [
      { name: dailyName, type: "column", data: columns },
      { name: sumName, type: "area", data: cumulative },
    ],
    colors: [COLORS.gridOut, COLORS.accent],
    stroke: { width: [0, 2.5], curve: ["smooth", "straight"], lineCap: "round" },
    plotOptions: {
      bar: {
        columnWidth: dense ? "42%" : "46%",
        borderRadius: 4,
        borderRadiusApplication: "end",
        borderRadiusWhenStacked: "last",
      },
    },
    fill: {
      type: ["solid", "gradient"],
      opacity: [0.9, 1],
      gradient: {
        type: "vertical",
        shadeIntensity: 0.15,
        gradientToColors: [COLORS.accent],
        inverseColors: false,
        opacityFrom: 0.28,
        opacityTo: 0.02,
        stops: [0, 95],
      },
    },
    markers: {
      size: [0, 0],
      hover: { size: 5, sizeOffset: 1 },
      strokeWidth: 0,
      colors: [COLORS.accent],
    },
    legend: {
      show: true,
      position: "top",
      horizontalAlign: "left",
      fontSize: "12px",
      fontWeight: 600,
      markers: { size: 5, shape: "circle", offsetX: -2 },
      itemMargin: { horizontal: 14, vertical: 0 },
      labels: { colors: COLORS.text },
      onItemClick: { toggleDataSeries: false },
      onItemHover: { highlightDataSeries: true },
    },
    grid: {
      borderColor: COLORS.grid,
      strokeDashArray: 3,
      padding: { left: 8, right: 8, top: 4, bottom: 0 },
      xaxis: { lines: { show: false } },
      yaxis: { lines: { show: true } },
    },
    xaxis: {
      type: "category",
      categories,
      tickPlacement: "on",
      tickAmount: dense ? Math.min(10, days.length) : days.length,
      labels: {
        rotate: 0,
        hideOverlappingLabels: true,
        style: { colors: COLORS.muted, fontSize: dense ? "10px" : "11px", fontWeight: 550 },
      },
      axisBorder: { show: false },
      axisTicks: { show: false },
      crosshairs: {
        show: true,
        width: 1,
        stroke: { color: COLORS.accent, width: 1, dashArray: 4 },
      },
    },
    yaxis: [
      {
        seriesName: dailyName,
        min: axes.primary.min,
        max: axes.primary.max,
        tickAmount: 5,
        forceNiceScale: false,
        decimalsInFloat: 0,
        title: axisTitle(i18n.t(monthly ? "pulseMonthlyAxis" : "pulseDailyAxis"), COLORS.muted),
        labels: {
          style: { colors: COLORS.muted, fontSize: "11px", fontWeight: 550 },
          formatter: (v: number) => `${fmt.n(v, 0)} €`,
        },
      },
      {
        seriesName: sumName,
        opposite: true,
        min: axes.secondary.min,
        max: axes.secondary.max,
        tickAmount: 5,
        forceNiceScale: false,
        decimalsInFloat: 0,
        title: axisTitle(i18n.t("pulseSumAxis"), COLORS.accent),
        labels: {
          style: { colors: COLORS.accent, fontSize: "11px", fontWeight: 600 },
          // Padding below the shared zero is empty; hide negative ticks on the sum axis.
          formatter: (v: number) => (v < -1e-9 ? "" : `${fmt.n(v, 0)} €`),
        },
      },
    ],
    annotations: {
      yaxis: [{ y: 0, yAxisIndex: 0, borderColor: "rgba(148,163,184,0.55)", strokeDashArray: 0, opacity: 0.9 }],
      ...(todayIndex >= 0
        ? {
            xaxis: [
              {
                x: categories[todayIndex],
                borderColor: COLORS.accent,
                strokeDashArray: 5,
                opacity: 0.55,
                label: {
                  text: i18n.t(monthly ? "periodMonth" : "periodToday"),
                  orientation: "horizontal",
                  borderWidth: 0,
                  offsetY: -2,
                  style: {
                    background: COLORS.accent,
                    color: COLORS.bg,
                    fontSize: "10px",
                    fontWeight: 700,
                    padding: { left: 6, right: 6, top: 2, bottom: 2 },
                  },
                },
              },
            ],
          }
        : {}),
    },
    tooltip: {
      shared: true,
      intersect: false,
      custom: ({ dataPointIndex }: { dataPointIndex: number }) => {
        const d = days[dataPointIndex];
        if (!d) return "";
        const sum = cumulative[dataPointIndex]?.y;
        const heading = monthly
          ? new Date(d.ts).toLocaleDateString(fmt.loc, { month: "long", year: "numeric" })
          : fmt.day(d.ts);
        return `<div style="padding:12px 14px;min-width:212px">
          <div style="font-weight:700;margin-bottom:8px;color:${COLORS.text}">${heading}</div>
          ${row(dailyName, `${fmt.n(d.balance, 2)} €`, d.balance !== undefined && d.balance < 0 ? COLORS.gridIn : COLORS.gridOut)}
          ${row(sumName, `${fmt.n(sum, 2)} €`, COLORS.accent)}
          <div style="height:1px;background:${COLORS.grid};margin:8px 0"></div>
          ${row(i18n.t("kpiRevenue"), `${fmt.n(d.feedRevenue, 2)} €`)}
          ${row(i18n.t("kpiSaving", { when: "" }).trim(), `${fmt.n(d.saving, 2)} €`)}
          ${row(i18n.t("kpiCostGross"), `${fmt.n(d.costToday, 2)} €`)}
          ${row(i18n.t("kpiWear"), `${fmt.n(d.wear, 2)} €`)}
          <div style="margin-top:8px;color:${COLORS.muted};font-size:11px">${i18n.t(monthly ? "pulseClickMonth" : "pulseClickDay")}</div>
        </div>`;
      },
    },
  });
}
