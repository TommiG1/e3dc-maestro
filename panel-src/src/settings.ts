import { html, nothing, type TemplateResult } from "lit";
import { ref } from "lit/directives/ref.js";
import { E, S, isOn, isSettingDisabled, num, type Hass, type HassEntity } from "./entities";
import { aiMast, aiReady, aiStatus } from "./ai-inside";
import type { ClassicStatus } from "./classic";
import type { EnergyDashboardStatus, EnergyApplyMode, EnergyOrigin, EnergyRole } from "./energy-dashboard";
import {
  historyErrorMessage,
  historyWarningMessage,
  parseHistoryFileError,
  type HistoryImportDashboardStatus,
  type HistoryImportMode,
  type HistoryImportRole,
  type HistoryImportState,
} from "./history-import";
import type { I18n, Key, Translate } from "./i18n";
import { ladderView } from "./ladder";
import { setupPage } from "./onboarding-view";
import { OPTION_BLOCKS, fieldLabel } from "./options";
import {
  optionSections,
  sizingPage,
  slotsEditor,
  tariffModul3Sections,
  tariffPriceSections,
  type OptionCtx,
} from "./options-view";
import { assistSettingsSection, type AssistSettingsCtx } from "./assist-settings";
import { tariffReplaySection, type TariffReplayUiCtx } from "./tariff-replay-view";
import { auditSection, type AuditUiCtx } from "./audit-view";
import { serviceCaseSection, type ServiceCaseUiCtx } from "./service-case-view";
import { monthlyReportSection, type MonthlyReportUiCtx } from "./monthly-report-view";
import { settingTip } from "./setting-tips";
import { pauseStatus } from "./pause";
import { formatEurKwh } from "./format";
import { sliderField } from "./slider-field";
import "./setting-tip";
import { FLOW_STYLES, type FlowStyleId } from "./flow-style";
import { CORNERS, DENSITIES, type CornersId, type DensityId } from "./look-prefs";
import { THEMES, type ThemeId } from "./theme";

/** One labelled block inside a settings area. */
export interface SettingsSection {
  title: Key;
  hint: Key;
  rows: readonly string[];
  /** Starts closed. The one-line summary stays visible. */
  fold?: boolean;
}

/** One settings area. `rows` are unique_id suffixes resolved by the backend settings map. */
export interface SettingsGroup {
  id: string;
  title: Key;
  hint: Key;
  icon: string;
  rows: readonly string[];
  sections: readonly SettingsSection[];
}

const area = (
  id: string,
  title: Key,
  hint: Key,
  icon: string,
  sections: readonly SettingsSection[],
): SettingsGroup => ({
  id,
  title,
  hint,
  icon,
  sections,
  rows: sections.flatMap((section) => section.rows),
});

const sec = (title: Key, hint: Key, rows: readonly string[], fold = false): SettingsSection => ({
  title,
  hint,
  rows,
  ...(fold ? { fold: true } : {}),
});

/** Areas follow setup order: plant, safety, tariff, PV charging, loads, automation, system. */
export const SETTINGS_GROUPS: readonly SettingsGroup[] = [
  area("plant", "setPlant", "setPlantHint", '<path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1z"/>', [
    sec("secPlantPower", "secPlantPowerHint", [
      "inverter_power",
      "installed_kwp",
      "max_charge_power",
      "min_charge_power",
      "feed_in_limit_percent",
    ]),
  ]),
  area("safety", "setSafety", "setSafetyHint", '<path d="M12 3 5 6v6c0 4.5 3 7 7 9 4-2 7-4.5 7-9V6z"/>', [
    sec("secEmergency", "secEmergencyHint", ["charge_threshold"]),
    sec("secReserve", "secReserveHint", [
      "fixed_reserve_enabled",
      "fixed_reserve_soc",
      "seasonal_reserve_enabled",
      "reserve_winter_percent",
      "reserve_equinox_percent",
	  "seasonal_grid_charge_enabled",
    ]),
    sec("secStormReserve", "secStormReserveHint", [
      "storm_reserve_enabled",
      "storm_reserve_soc",
      "storm_grid_charge_enabled",
      "storm_min_level",
      "storm_lead_hours",
    ]),
    sec("secOutageLoads", "secOutageLoadsHint", ["outage_loads_enabled", "outage_loads_delay_min"]),
    sec("secHard", "secHardHint", ["hard_soc_limit_enabled", "hard_soc_limit"]),
    sec("secWatchdog", "secWatchdogHint", ["watchdog_timeout"]),
  ]),
  area(
    "tariff",
    "setTariff",
    "setTariffHint",
    '<path d="M12 3v18"/><path d="M16 7.5A3.2 3.2 0 0 0 12.8 5H10a2.8 2.8 0 0 0 0 5.6h4a2.8 2.8 0 0 1 0 5.6H9.5A3.2 3.2 0 0 1 7 13.5"/>',
    [
      sec("secStrategy", "secStrategyHint", ["grid_charge_strategy", "price_plan_active"]),
      sec("secLimits", "secLimitsHint", [
        "max_grid_charge_kwh",
        "cheap_threshold",
        "low_slot_target_soc",
        "price_plan_max_soc",
        "low_slot_forecast_based",
        "price_plan_safety_factor",
        "low_slot_hold_discharge",
        "low_slot_grid_charge_jit",
        "low_slot_grid_charge_even",
      ]),
      sec("secPlanTune", "secPlanTuneHint", [
        "price_plan_min_spread",
        "price_plan_efficiency",
      ]),
      sec("secHt", "secHtHint", ["ht_enabled", "ht_on", "ht_off", "ht_min", "ht_sockel", "ht_sat", "ht_sun"]),
      sec("secCosts", "secCostsHint", [
        "tariff_mode",
        "fixed_buy_price",
        "feed_in_price",
        "battery_capex_eur",
        "battery_total_cycles",
      ]),
      sec("secSwitches", "secSwitchesHint", [
        "dynamic_tariff_enabled",
        "low_slot_grid_charge_enabled",
        "price_plan_enabled",
      ]),
    ],
  ),
  area(
    "pv",
    "setPv",
    "setPvHint",
    '<circle cx="12" cy="12" r="3.5"/><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M18.4 5.6l-1.8 1.8M7.4 16.6l-1.8 1.8"/>',
    [
      sec("secCorridor", "secCorridorHint", [
        "charge_target",
        "two_tier_enabled",
        "charge_target_late",
        "late_charge_end_h",
      ]),
      sec("secWindows", "secWindowsHint", [
        "astro_enabled",
        "charge_start_sunrise_offset_h",
        "charge_end_sunset_offset_h",
        "winter_minimum_hour",
        "summer_charge_end",
        "morning_cap_enabled",
        "morning_cap_soc",
        "morning_cap_until_h",
      ]),
      sec(
        "secShape",
        "secShapeHint",
        [
          "charge_ramp_disabled",
          "fast_charge_floor_enabled",
          "fast_charge_floor_soc",
          "spreading_enabled",
          "spreading_target_soc",
          "gentle_charge_enabled",
          "gentle_charge_factor",
          "advanced_corridor",
          "lower_corridor",
          "upper_corridor",
          "lower_corridor_pause_enabled",
        ],
        true,
      ),
      sec(
        "secYield",
        "secYieldHint",
        [
          "pv_forecast_enabled",
          "delay_min_soc",
          "pv_forecast_threshold_kwh",
          "pv_forecast_safety_factor",
          "pv_bias_correction_enabled",
          "forward_looking_enabled",
          "forward_looking_max_soc",
          "low_yield_priority_enabled",
          "low_yield_threshold",
          "low_yield_reference_kwh",
          "low_yield_reference_kwh_per_kwp",
          "curtailment_guard_enabled",
          "curtailment_activation_w",
          "curtailment_release_w",
        ],
        true,
      ),
    ],
  ),
  area("loads", "setLoads", "setLoadsHint", '<path d="M9 7v4M15 7v4"/><path d="M8 11h8v2a4 4 0 0 1-8 0z"/><path d="M12 17v3"/>', [
    sec("secWallbox", "secWallboxHint", [
      "wallbox_enabled",
      "wallbox_mode",
      "wallbox_max_price",
      "wallbox_type",
      "wallbox_min_current",
      "wallbox_max_current",
      "wallbox_min_surplus",
      "wallbox_battery_to_car",
      "wallbox_mode_reset",
      "wallbox_priority_enabled",
      "wallbox_priority_min_soc",
      "wallbox_discharge_guard_enabled",
      "wallbox_discharge_guard_threshold_w",
    ]),
    sec("secEvcc", "secEvccHint", ["evcc_enabled", "evcc_discharge_limit_w", "evcc_house_limit_enabled", "evcc_grid_charge_enabled"]),
    sec("secHp", "secHpHint", ["hp_enabled", "hp_shadow", "hp_min_surplus", "hp_surplus_delay_minutes", "hp_off_surplus", "hp_subtract_battery", "hp_max_price", "hp_min_run_minutes", "hp_min_pause_minutes"]),
    sec("secMorning", "secMorningHint", [
      "morning_discharge_mode",
      "morning_unload_soc",
      "morning_unload_start_soc",
      "pre_discharge_offset_h",
      "pre_discharge_max_power_w",
      "pre_discharge_tibber_auto",
      "morning_grid_export_threshold",
    ]),
  ]),
  area("auto", "setAuto", "setAutoHint", '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/><circle cx="12" cy="12" r="3"/>', [
    sec("secAuto", "secAutoHint", ["auto_mode_enabled", "auto_mode_objective"]),
  ]),
  area("system", "setSystem", "setSystemHint", '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>', [
    sec("secRun", "secRunHint", ["regelung_aktiv", "force_discharge", "force_discharge_power_w", "discharge_lock", "discharge_lock_power_w"]),
    sec("secPace", "secPaceHint", ["soc_hysteresis_percent", "reserve_release_margin", "charge_ramp_w_per_cycle", "update_interval"]),
    sec("secDiag", "secDiagHint", ["debug", "reset_stats", "clear_limits"]),
  ]),
];

/** Old area ids from before the setup-order regroup. */
const LEGACY_AREAS: Record<string, string> = {
  hardware: "plant",
  corridor: "pv",
  windows: "pv",
  yield: "pv",
  reserve: "safety",
  flex: "loads",
  control: "system",
  diag: "system",
};

const CONFIRM: Record<string, Key> = { reset_stats: "confirmReset" };

/** Guide page for adding the classic Lovelace dashboard. Not an entity group. */
export const CLASSIC_DASHBOARD = {
  id: "classic",
  title: "setClassic" as const,
  hint: "setClassicHint" as const,
  icon: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
};

/** One-click HA Energy Dashboard sources from Maestro / RSCP meters. */
export const ENERGY_DASHBOARD = {
  id: "energy",
  title: "setEnergy" as const,
  hint: "setEnergyHint" as const,
  icon: '<path d="M13 2 4 14h7l-1 8 10-14h-7l1-6z"/>',
};

/** Look of the cockpit. Not an entity group, so more themes can be added here. */
export const LOOK = {
  id: "look",
  title: "setLook" as const,
  hint: "setLookHint" as const,
  icon: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.8 5.8l1.6 1.6M16.6 16.6l1.6 1.6M18.2 5.8l-1.6 1.6M7.4 16.6l-1.6 1.6"/>',
};

/** First-run checklist. Same list as the banner on the live screen. */
export const SETUP = {
  id: "setup",
  title: "setSetup" as const,
  hint: "setSetupHint" as const,
  icon: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>',
};

/** Akku & PV sizing. Results come from sensors; inputs that have no entity go through panel options. */
export const SIZING = {
  id: "sizing",
  title: "setSizing" as const,
  hint: "setSizingHint" as const,
  icon: '<path d="M4 19V5M4 19h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>',
};

/** Compare recent months against other tariffs. Lives under Tools. */
export const TARIFF_REPLAY = {
  id: "tariff-replay",
  title: "tariffReplayTitle" as const,
  hint: "setTariffReplayTileHint" as const,
  icon: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/><path d="M8 3.5 6 6M16 3.5 18 6"/>',
};

/** Finished month in numbers and sentences. Lives under Tools. */
export const MONTHLY_REPORT = {
  id: "monthly-report",
  title: "monthlyReportTitle" as const,
  hint: "monthlyReportHint" as const,
  icon: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M4 10h16M8 3v4M16 3v4M8 17v-3M12 17v-4M16 17v-2"/>',
};

/** Checks settings against a year of readings. Lives under Tools. */
export const AUDIT = {
  id: "audit",
  title: "auditTitle" as const,
  hint: "auditHint" as const,
  icon: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1"/><path d="m8.5 11 1.5 1.5 2.5-3M8.5 16.5 10 18l2.5-3M15 11.5h1M15 17h1"/>',
};

/** Collects the readings about a problem for the installer. Lives under Tools. */
export const SERVICE_CASE = {
  id: "service-case",
  title: "serviceCaseTitle" as const,
  hint: "serviceCaseHint" as const,
  icon: '<path d="M4 7h6l2 2h8v10a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/><path d="M12 12v3M12 17.5v.01"/>',
};

/** Pages that sit under the Tools screen. */
export const isToolPage = (id: string | undefined): boolean =>
  id === SIZING.id || id === TARIFF_REPLAY.id || id === MONTHLY_REPORT.id || id === AUDIT.id ||
  id === SERVICE_CASE.id;

export const toolsHeading = (id: string | undefined): { title: Key; hint: Key } | undefined => {
  if (id === SIZING.id) return SIZING;
  if (id === TARIFF_REPLAY.id) return TARIFF_REPLAY;
  if (id === MONTHLY_REPORT.id) return MONTHLY_REPORT;
  if (id === AUDIT.id) return AUDIT;
  if (id === SERVICE_CASE.id) return SERVICE_CASE;
  return undefined;
};

const SIZING_EXPANSION = ["sizing_hypothetical_battery_kwh", "sizing_hypothetical_pv_kwp"] as const;
const SIZING_PRICES = ["sizing_price_battery_kwh", "sizing_price_pv_kwp", "sizing_price_inverter", "sizing_price_extra"] as const;

export const isSettingsArea = (id: string | undefined): boolean =>
  id === CLASSIC_DASHBOARD.id ||
  id === ENERGY_DASHBOARD.id ||
  id === LOOK.id ||
  id === SETUP.id ||
  SETTINGS_GROUPS.some((group) => group.id === id);

/** Map a hash fragment to a current area, including ids from the previous grouping. */
export function resolveSettingsArea(id: string | undefined): string | undefined {
  if (!id) return undefined;
  const next = LEGACY_AREAS[id] ?? id;
  return isSettingsArea(next) ? next : undefined;
}

export const settingsHeading = (id: string | undefined): { title: Key; hint: Key } | undefined => {
  if (id === CLASSIC_DASHBOARD.id) return CLASSIC_DASHBOARD;
  if (id === ENERGY_DASHBOARD.id) return ENERGY_DASHBOARD;
  if (id === LOOK.id) return LOOK;
  if (id === SETUP.id) return SETUP;
  return SETTINGS_GROUPS.find((group) => group.id === id);
};

export interface SettingPlace {
  /** Settings area or tool page. */
  page: string;
  /** Folded section that has to be open. */
  fold?: string;
  /** Row is only shown in the expert view. */
  expert: boolean;
  /** CSS selectors, first match wins. A hidden row falls back to the switch above it. */
  selectors: string[];
}

const EDITORS: Record<string, string> = { tariff_slots: "#tariff-slots", modul3_zones: "#tariff-modul3" };

/** Where a setting can be changed. Undefined when the panel has no row for it. */
export function settingPlace(key: string): SettingPlace | undefined {
  const parent = Object.keys(SWITCH_FIELDS).find((name) => SWITCH_FIELDS[name].includes(key));
  const selectors = [key, parent].filter((name) => !!name).map((name) => `[data-setting="${name}"]`);
  if (EDITORS[key]) return { page: "tariff", expert: false, selectors: [EDITORS[key]] };
  if (key === "adaptive_reserve_enabled") return { page: "safety", expert: false, selectors };
  for (const group of SETTINGS_GROUPS) {
    const section = group.sections.find((item) => item.rows.includes(key));
    if (!section) continue;
    if (group.id === "tariff") selectors.push('[data-setting="grid_charge_strategy"]');
    const expert =
      group.id === "pv"
        ? pvRowVisible(key, { expert: true }) && !pvRowVisible(key, { expert: false })
        : group.id === "tariff" &&
          STRATEGIES.some((strategy) => rowVisible(key, { strategy, expert: true })) &&
          !STRATEGIES.some((strategy) => rowVisible(key, { strategy, expert: false }));
    return { page: group.id, fold: section.fold ? section.title : undefined, expert, selectors };
  }
  const block = OPTION_BLOCKS.find((item) => item.fields.some((field) => field.key === key));
  if (!block) return (SIZING_PRICES as readonly string[]).includes(key) ? { page: SIZING.id, expert: false, selectors } : undefined;
  if (block.title === "secModul3") selectors.push("#tariff-modul3");
  return { page: block.area, expert: false, selectors };
}

export interface SettingsHit {
  /** Stable key for the list. */
  id: string;
  groupId: string;
  title: string;
  path: string;
}

/** Landing-page search: groups, sections, entity rows, tips, and option fields. */
export function matchingSettings(
  query: string,
  t: Translate,
  language: string,
  entityLabel: (key: string) => string | undefined,
): SettingsHit[] | undefined {
  const needle = query.trim().toLowerCase();
  if (!needle) return undefined;
  const hits: SettingsHit[] = [];
  const seen = new Set<string>();
  const push = (hit: SettingsHit) => {
    if (seen.has(hit.id)) return;
    seen.add(hit.id);
    hits.push(hit);
  };
  const has = (...parts: Array<string | undefined>) =>
    parts.some((part) => !!part && part.toLowerCase().includes(needle));

  const extras: { id: string; title: Key; hint: Key }[] = [
    { id: SETUP.id, title: SETUP.title, hint: SETUP.hint },
    { id: LOOK.id, title: LOOK.title, hint: LOOK.hint },
    { id: SIZING.id, title: "setSizingTile", hint: "setSizingTileHint" },
    { id: TARIFF_REPLAY.id, title: TARIFF_REPLAY.title, hint: TARIFF_REPLAY.hint },
    { id: MONTHLY_REPORT.id, title: MONTHLY_REPORT.title, hint: MONTHLY_REPORT.hint },
    { id: AUDIT.id, title: AUDIT.title, hint: AUDIT.hint },
    { id: SERVICE_CASE.id, title: SERVICE_CASE.title, hint: SERVICE_CASE.hint },
    { id: CLASSIC_DASHBOARD.id, title: CLASSIC_DASHBOARD.title, hint: CLASSIC_DASHBOARD.hint },
    { id: ENERGY_DASHBOARD.id, title: ENERGY_DASHBOARD.title, hint: ENERGY_DASHBOARD.hint },
  ];
  for (const extra of extras) {
    const title = t(extra.title);
    const hint = t(extra.hint);
    const path = isToolPage(extra.id) ? `${t("navTools")} · ${hint}` : hint;
    if (has(title, hint, isToolPage(extra.id) ? t("navTools") : undefined)) {
      push({ id: `extra:${extra.id}`, groupId: extra.id, title, path });
    }
  }

  for (const group of SETTINGS_GROUPS) {
    const groupTitle = t(group.title);
    const groupHint = t(group.hint);
    if (has(groupTitle, groupHint)) {
      push({ id: `group:${group.id}`, groupId: group.id, title: groupTitle, path: groupHint });
    }
    for (const section of group.sections) {
      const sectionTitle = t(section.title);
      const sectionHint = t(section.hint);
      if (has(sectionTitle, sectionHint)) {
        push({
          id: `section:${group.id}/${section.title}`,
          groupId: group.id,
          title: sectionTitle,
          path: `${groupTitle} · ${sectionHint}`,
        });
      }
      for (const row of section.rows) {
        const label = entityLabel(row) || row.replaceAll("_", " ");
        const tip = settingTip(language, row);
        if (has(label, tip, row.replaceAll("_", " "), row)) {
          push({
            id: `row:${group.id}/${row}`,
            groupId: group.id,
            title: label,
            path: `${groupTitle} · ${sectionTitle}`,
          });
        }
      }
    }
  }

  for (const block of OPTION_BLOCKS) {
    const areaTitle = t(
      (SETTINGS_GROUPS.find((group) => group.id === block.area)?.title ?? "setSizing") as Key,
    );
    const blockTitle = t(block.title);
    const blockHint = t(block.hint);
    if (has(blockTitle, blockHint)) {
      push({
        id: `optsec:${block.area}/${block.title}`,
        groupId: block.area === "sizing" ? SIZING.id : block.area,
        title: blockTitle,
        path: `${areaTitle} · ${blockHint}`,
      });
    }
    if (block.title === "secAdaptive") {
      const row = "adaptive_reserve_enabled";
      const label = entityLabel(row) || row.replaceAll("_", " ");
      const tip = settingTip(language, row);
      if (has(label, tip, row.replaceAll("_", " "), row)) {
        push({
          id: `row:${block.area}/${row}`,
          groupId: block.area,
          title: label,
          path: `${areaTitle} · ${blockTitle}`,
        });
      }
    }
    for (const field of block.fields) {
      const label = fieldLabel(language, field.key);
      if (has(label, field.key.replaceAll("_", " "), field.key)) {
        push({
          id: `opt:${block.area}/${field.key}`,
          groupId: block.area === "sizing" ? SIZING.id : block.area,
          title: label,
          path: `${areaTitle} · ${blockTitle}`,
        });
      }
    }
  }

  for (const key of [...SIZING_EXPANSION, ...SIZING_PRICES]) {
    const label = entityLabel(key) || key.replaceAll("_", " ");
    const tip = settingTip(language, key);
    if (has(label, tip, key.replaceAll("_", " "), key)) {
      push({
        id: `sizing:${key}`,
        groupId: SIZING.id,
        title: label,
        path: `${t("navTools")} · ${t("setSizingTile")}`,
      });
    }
  }

  return hits;
}

export interface SettingsCtx {
  hass: Hass;
  i18n: I18n;
  pending: ReadonlySet<string>;
  groupId?: string;
  assistStatus?: import("./assist-settings").AssistSentencesStatus;
  assistBusy?: boolean;
  assistNotice?: string;
  onAssistInstall?: () => void;
  onOpenGroup: (id: string) => void;
  onOpenClassic: () => void;
  classic?: ClassicStatus;
  energy?: EnergyDashboardStatus;
  isAdmin: boolean;
  onCreateClassic: () => void;
  onCheckClassic: () => void;
  onCheckEnergy: () => void;
  onApplyEnergy: (mode: EnergyApplyMode) => void;
  onOpenEnergy: () => void;
  historyImport?: HistoryImportState;
  historyDashboard?: HistoryImportDashboardStatus;
  onPreviewHistoryImport: (payload: { texts: string[]; names: string[]; mode?: HistoryImportMode }) => void;
  onApplyHistoryImport: (opts?: { mode?: HistoryImportMode }) => void;
  onRemoveHistoryImport: (opts?: { removeDashboard?: boolean }) => void;
  onPreviewHistoryDashboard: () => void;
  onApplyHistoryDashboard: () => void;
  onToggle: (entityId: string) => void;
  onSelect: (entityId: string, option: string) => void;
  onNumber: (entityId: string, value: number) => void;
  onPress: (entityId: string) => void;
  theme: ThemeId;
  onTheme: (theme: ThemeId) => void;
  /** Hover preview; pass undefined to restore the saved theme. */
  onThemePreview: (theme: ThemeId | undefined) => void;
  /** True while a hover preview is active (not yet saved). */
  themePreviewing: boolean;
  flowStyle: FlowStyleId;
  onFlowStyle: (style: FlowStyleId) => void;
  motion: boolean;
  onMotion: (on: boolean) => void;
  density: DensityId;
  onDensity: (density: DensityId) => void;
  corners: CornersId;
  onCorners: (corners: CornersId) => void;
  /** When true the live alert banner stays hidden; chips still show the same info. */
  alertBannerHidden: boolean;
  onAlertBannerHidden: (hidden: boolean) => void;
  /** When true, logo badge for new Maestro News stays off. */
  newsHintsEnabled: boolean;
  onNewsHintsEnabled: (enabled: boolean) => void;
  options: OptionCtx;
  expert: boolean;
  onExpert: (on: boolean) => void;
  /** Section titles the user has opened. Folded sections start closed. */
  pvOpen: ReadonlySet<string>;
  onTogglePv: (section: string) => void;
  /** Landing search query (empty = show all tiles). */
  settingsQuery: string;
  onSettingsQuery: (query: string) => void;
}

const focused = (el: HTMLInputElement): boolean => {
  const root = el.getRootNode();
  const active = root instanceof ShadowRoot ? root.activeElement : document.activeElement;
  return active === el;
};

const labelOf = (entity: HassEntity | undefined, key: string): string => {
  const name = entity?.attributes.friendly_name;
  // Alte Installationen können noch "… Äquinoktium" als friendly_name haben.
  return typeof name === "string" && name.trim() ? name.trim().replace("Äquinoktium", "Sommer") : key;
};

const unitOf = (entity: HassEntity | undefined): string => {
  const unit = entity?.attributes.unit_of_measurement;
  return typeof unit === "string" ? unit : "";
};

const bound = (entity: HassEntity | undefined, attr: "min" | "max" | "step"): number | undefined => {
  const value = entity?.attributes[attr];
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
};

type ControlCtx = Pick<SettingsCtx, "hass" | "i18n" | "pending" | "onToggle" | "onSelect" | "onNumber" | "onPress">;

function toggle(c: ControlCtx, id: string, label: string, locked: boolean): TemplateResult {
  const entity = c.hass.states[id];
  const on = isOn(entity);
  return html`<button
    class="switch ${on ? "on" : ""}"
    role="switch"
    aria-checked=${on}
    aria-label=${label}
    ?disabled=${locked || c.pending.has(id)}
    @click=${() => c.onToggle(id)}
  ></button>`;
}

function numberField(c: ControlCtx, id: string, entity: HassEntity | undefined, label: string, locked: boolean): TemplateResult {
  const shown = num(entity);
  const text = shown === undefined ? "" : String(shown);
  const min = bound(entity, "min");
  const max = bound(entity, "max");
  const step = bound(entity, "step");
  const unit = unitOf(entity);
  const percent = unit === "%";
  if ((entity?.attributes.mode === "slider" || percent) && min !== undefined && max !== undefined) {
    return sliderField({
      label,
      min,
      max,
      step: step ?? 1,
      value: shown ?? min,
      unit,
      disabled: locked,
      onCommit: (value) => c.onNumber(id, value),
    });
  }
  return html`<label class="setting-num">
    <input
      type="number"
      inputmode="decimal"
      aria-label=${label}
      min=${min ?? nothing}
      max=${max ?? nothing}
      step=${step ?? "any"}
      ?disabled=${locked}
      ${ref((el) => {
        if (el instanceof HTMLInputElement && !focused(el) && el.value !== text) el.value = text;
      })}
      @change=${(e: Event) => {
        const value = Number.parseFloat((e.target as HTMLInputElement).value);
        if (Number.isFinite(value)) c.onNumber(id, value);
      }}
    />
    ${unit ? html`<span>${unit}</span>` : nothing}
  </label>`;
}

function selectField(c: ControlCtx, id: string, entity: HassEntity | undefined, locked: boolean): TemplateResult {
  const options = Array.isArray(entity?.attributes.options) ? (entity.attributes.options as string[]) : [];
  return html`<select
    .value=${entity?.state ?? ""}
    aria-label=${labelOf(entity, id)}
    ?disabled=${locked || !options.length || c.pending.has(id)}
    @change=${(e: Event) => c.onSelect(id, (e.target as HTMLSelectElement).value)}
  >
    ${options.map((option) => html`<option value=${option} ?selected=${option === entity?.state}>${c.i18n.option(option)}</option>`)}
  </select>`;
}

function settingRow(c: ControlCtx, key: string, quiet = false, plain = false): TemplateResult | typeof nothing {
  const id = S[key];
  if (!id) return nothing;
  const entity = c.hass.states[id];
  const registryOff = isSettingDisabled(key);
  if (!entity && !registryOff) return nothing;
  const locked = registryOff || !entity || entity.state === "unavailable";
  const held = locked || quiet;
  const label = labelOf(entity, key);
  const domain = id.split(".", 1)[0];
  const control =
    domain === "switch"
      ? toggle(c, id, label, held)
      : domain === "number"
        ? numberField(c, id, entity, label, held)
        : domain === "select"
          ? selectField(c, id, entity, held)
          : domain === "button"
            ? html`<button
                class="btn"
                ?disabled=${held || c.pending.has(id)}
                @click=${() => {
                  const confirm = CONFIRM[key];
                  if (confirm && !window.confirm(c.i18n.t(confirm))) return;
                  c.onPress(id);
                }}
              >${label}</button>`
            : nothing;
  const tip = settingTip(c.hass.language, key);
  const paused = key === "regelung_aktiv" ? pauseStatus(c.i18n.t, entity) : undefined;
  const dim = locked || (quiet && !plain);
  return html`<div class="${plain ? "setting-line" : "ctrl setting-row"} ${plain && domain === "number" ? "stack" : ""} ${dim ? "locked" : ""}" data-setting=${key}>
    <div class="txt">
      <span class="name"><b>${label}</b>${tip ? html`<maestro-setting-tip .text=${tip} .label=${c.i18n.t("settingHelp")}></maestro-setting-tip>` : nothing}</span>
      ${paused ? html`<span>${paused}</span>` : nothing}
      ${registryOff ? html`<span>${c.i18n.t("entityDisabled")}</span>` : nothing}
    </div>
    ${control}
  </div>`;
}

export type StrategyCtx = ControlCtx & {
  expert: boolean;
  onExpert: (on: boolean) => void;
  /** Saved tariff slots of class "low". Undefined while the options are not loaded. */
  lowSlots?: number;
  /** False when the options are loaded and no price sensor is set. */
  priceSensor?: boolean;
  /** Modul 3 is on: without a price sensor the plan uses fixed price plus grid fees. */
  modul3?: boolean;
};

const groupHasRows = (c: SettingsCtx, group: SettingsGroup): boolean =>
  group.rows.some((key) => {
    const id = S[key];
    return !!id && (!!c.hass.states[id] || isSettingDisabled(key));
  });

const tile = (c: SettingsCtx, id: string, icon: string, title: Key, hint: Key, ai?: Key) => {
  const { t } = c.i18n;
  const symbol = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" .innerHTML=${icon}></svg>`;
  return html`<button type="button" class="settings-tile" @click=${() => c.onOpenGroup(id)}>
  ${ai ? aiMast(t, symbol) : symbol}
  <b>${t(title)}</b>
  <span>${t(hint)}</span>
  ${ai ? html`<span class="ai-line">${t(ai)}</span>` : nothing}
</button>`;
};

function dep(c: SettingsCtx, name: Key, installed: boolean | undefined): TemplateResult {
  const { t } = c.i18n;
  const status = installed === undefined ? t("classicDepVia") : installed ? t("classicInstalled") : t("classicMissing");
  return html`<div class="dep"><b>${t(name)}</b><span class=${installed === undefined ? "" : installed ? "ok" : "bad"}>${status}</span></div>`;
}

function classicAction(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const status = c.classic;
  const state = status?.state ?? "checking";
  const open = html`<button type="button" class="btn primary" @click=${() => c.onOpenClassic()}>${t("classicOpen")}</button>`;
  if (state === "checking") return html`<p>${t("classicChecking")}</p>`;
  if (state === "ours") return html`<p class="ok">${t("classicReady")}</p>${open}`;
  if (state === "foreign") return html`<p class="bad">${t("classicForeign")}</p>`;
  if (state === "error") {
    return html`<p class="bad">${t("classicFailed", { err: status?.error ?? "" })}</p>
      <button type="button" class="btn" @click=${() => c.onCheckClassic()}>${t("classicRetry")}</button>`;
  }
  if (!c.isAdmin) return html`<p>${t("classicAdminOnly")}</p>`;
  const creating = state === "creating";
  return html`${state === "empty" ? html`<p>${t("classicEmpty")}</p>` : nothing}
    <button type="button" class="btn primary" ?disabled=${creating} @click=${() => c.onCreateClassic()}>
      ${creating ? t("classicCreating") : state === "empty" ? t("classicSetup") : t("classicCreate")}
    </button>`;
}

function classicGuide(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const steps = ["classicStep1", "classicStep2", "classicStep3", "classicStep4", "classicStep5"] as const;
  const missingCard = c.classic?.mushroom === false || c.classic?.apex === false;
  return html`<div class="guide">
    <p>${t("classicLead")}</p>
    <h3>${t("classicDepsTitle")}</h3>
    ${dep(c, "classicDepMushroom", c.classic?.mushroom)}
    ${dep(c, "classicDepApex", c.classic?.apex)}
    ${missingCard ? html`<p class="bad">${t("classicDepsMissing")}</p>` : nothing}
    <h3>${t("classicActionTitle")}</h3>
    <div class="classic-action">${classicAction(c)}</div>
    <p>${t("classicAfter")}</p>
    <details>
      <summary>${t("classicManual")}</summary>
      <ol>${steps.map((key) => html`<li>${t(key)}</li>`)}</ol>
      <p>${t("classicHa")}</p>
      <p>${t("classicPath")}</p>
      <p>${t("classicTimeout")}</p>
    </details>
  </div>`;
}

const ENERGY_ROLES: { role: EnergyRole; label: Key }[] = [
  { role: "solar", label: "energyRoleSolar" },
  { role: "grid_from", label: "energyRoleGridFrom" },
  { role: "grid_to", label: "energyRoleGridTo" },
  { role: "battery_from", label: "energyRoleBatteryFrom" },
  { role: "battery_to", label: "energyRoleBatteryTo" },
  { role: "wallbox", label: "energyRoleWallbox" },
];

const ENERGY_ORIGIN: Record<EnergyOrigin, Key> = {
  options: "energyOriginOptions",
  rscp: "energyOriginRscp",
  maestro: "energyOriginMaestro",
};

const HISTORY_ROLE_LABEL: Record<string, Key> = {
  solar: "historyRoleSolar",
  external: "historyRoleExternal",
  grid_import: "historyRoleGridImport",
  grid_export: "historyRoleGridExport",
  battery_charge: "historyRoleBatteryCharge",
  battery_discharge: "historyRoleBatteryDischarge",
  house: "historyRoleHouse",
  wallbox: "historyRoleWallbox",
  heat_pump: "historyRoleHeatPump",
  house_power: "historyRoleHousePower",
};

const HISTORY_SERIES_ORDER: HistoryImportRole[] = [
  "solar",
  "external",
  "grid_import",
  "grid_export",
  "battery_charge",
  "battery_discharge",
  "house",
  "house_power",
  "wallbox",
  "heat_pump",
];

function formatHistoryIso(iso: string, lang: string): string {
  try {
    return new Date(iso).toLocaleString(lang.startsWith("de") ? "de-DE" : "en-GB", {
      dateStyle: "short",
      timeStyle: "short",
    });
  } catch {
    return iso;
  }
}

function historyCodeLine(
  t: (key: Key, vars?: Record<string, string | number>) => string,
  code: string,
  kind: "warn" | "err",
  fileNames?: string[],
): string {
  if (kind === "err") {
    const fileErr = parseHistoryFileError(code);
    if (fileErr) {
      const name = fileNames?.[fileErr.index - 1] ?? `#${fileErr.index}`;
      const inner = historyErrorMessage(fileErr.inner);
      return t("historyErrFile", { name, detail: formatHistoryErrLine(t, inner) });
    }
  }
  return formatHistoryErrLine(t, kind === "warn" ? historyWarningMessage(code) : historyErrorMessage(code));
}

function formatHistoryErrLine(
  t: (key: Key, vars?: Record<string, string | number>) => string,
  msg: { key: Key; detail?: string },
): string {
  const vars: Record<string, string> = {};
  if (msg.detail) {
    if (msg.key === "historyWarnUnitMismatch" || msg.key === "historyErrVerifyFailed" || msg.key === "historyErrEntityUnavailable") {
      vars.id = msg.detail;
    } else if (msg.key === "historyWarnRowsSkipped" || msg.key === "historyWarnIncompleteHours") {
      vars.n = msg.detail;
    } else if (msg.key === "historyWarnOverlapMismatch") {
      vars.role = msg.detail;
    } else if (msg.key === "historyWarnExistingHoursKept") {
      const sep = msg.detail.indexOf(":");
      if (sep >= 0) {
        vars.role = msg.detail.slice(0, sep);
        vars.n = msg.detail.slice(sep + 1);
      } else {
        vars.role = msg.detail;
      }
    } else if (msg.key === "historyWarnNoLiveEntity" || msg.key === "historyWarnUnknown" || msg.key === "historyErrUnknown") {
      vars.detail = msg.detail;
    }
  }
  return t(msg.key, vars);
}

function onHistoryImportFile(c: SettingsCtx, e: Event): void {
  const input = e.target as HTMLInputElement;
  const files = input.files;
  if (!files?.length) return;
  const names: string[] = [];
  const readers: Promise<string>[] = [];
  for (let i = 0; i < files.length; i++) {
    names.push(files[i].name);
    readers.push(
      new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          let text = String(reader.result ?? "");
          if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
          resolve(text);
        };
        reader.onerror = () => reject(reader.error);
        reader.readAsText(files[i], "UTF-8");
      }),
    );
  }
  void Promise.all(readers).then((texts) => {
    c.onPreviewHistoryImport({ texts, names, mode: "extend" });
  });
  input.value = "";
}

function historyDashboardLine(
  t: (key: Key, vars?: Record<string, string | number>) => string,
  item: { type: string; statisticIds: string[] },
): TemplateResult {
  return html`<div class="dep">
    <b>${item.type}</b><span class="ok">${item.statisticIds.join(", ")}</span>
  </div>`;
}

function historyDashboardBlock(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const dash = c.historyDashboard;
  if (!dash) {
    return html`<h4>${t("historyDashboardTitle")}</h4>
      <p class="hint">${t("historyDashboardHint")}</p>
      ${c.isAdmin
        ? html`<button type="button" class="btn" @click=${() => c.onPreviewHistoryDashboard()}>${t("historyDashboardRefresh")}</button>`
        : nothing}`;
  }
  const canApply =
    c.isAdmin && dash?.energyReady === true && (dash?.toAdd.length ?? 0) > 0 && dash?.ready === true;
  return html`<h4>${t("historyDashboardTitle")}</h4>
    <p class="hint">${t("historyDashboardHint")}</p>
    ${dash?.energyReady === false ? html`<p class="bad">${t("historyDashboardNoEnergy")}</p>` : nothing}
    ${(dash?.toAdd.length ?? 0) > 0
      ? html`<p>${t("historyDashboardToAdd")}</p>
          ${dash!.toAdd.map((item) => historyDashboardLine(t, item))}`
      : nothing}
    ${(dash?.alreadyPresent.length ?? 0) > 0
      ? html`<p>${t("historyDashboardAlready")}</p>
          ${dash!.alreadyPresent.map((item) => historyDashboardLine(t, item))}`
      : nothing}
    ${(dash?.added?.length ?? 0) > 0
      ? html`<p class="ok">${t("historyDashboardAdded")}</p>
          ${dash!.added!.map((item) => historyDashboardLine(t, item))}`
      : nothing}
    ${c.isAdmin
      ? html`<div class="classic-action">
          <button type="button" class="btn" @click=${() => c.onPreviewHistoryDashboard()}>${t("historyDashboardRefresh")}</button>
          ${canApply
            ? html`<button type="button" class="btn primary" @click=${() => c.onApplyHistoryDashboard()}>${t("historyDashboardApply")}</button>`
            : nothing}
        </div>`
      : html`<p>${t("historyImportAdminOnly")}</p>`}`;
}

function historyImportBlock(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const lang = c.hass.language ?? "de";
  const hi = c.historyImport;
  const result = hi?.result;
  const phase = hi?.phase ?? "idle";
  const fileNames = hi?.fileNames;
  const importMode = hi?.mode ?? result?.mode ?? "extend";
  const previewErrors = result?.errors.filter((e) => e !== "nothing_to_import") ?? [];
  const nothingToImport = result?.errors.includes("nothing_to_import") === true;
  const canApply =
    c.isAdmin &&
    result?.ok === true &&
    previewErrors.length === 0 &&
    result.hoursToImport > 0 &&
    phase !== "loading" &&
    phase !== "applying";
  const showDashboard =
    (result?.existingHistory.length ?? 0) > 0 ||
    (result?.written && Object.keys(result.written).length > 0) ||
    phase === "applied";
  const hasExisting = (result?.existingHistory.length ?? 0) > 0;
  return html`<h3>${t("historyImportTitle")}</h3>
    <p class="hint">${t("historyImportLead")}</p>
    <p class="hint">${t("historyImportApprox")}</p>
    <p class="hint">${t("historyImportSeparateStats")}</p>
    <p class="hint">${t("historyImportMultiHint")}</p>
    <p class="hint">${t("historyImportModeExtendHint")}</p>
    <label class="btn">
      ${t("historyImportChoose")}
      <input type="file" accept=".csv,text/csv" multiple hidden @change=${(e: Event) => onHistoryImportFile(c, e)} />
    </label>
    ${phase === "loading" ? html`<p>${t("historyImportLoading")}</p>` : nothing}
    ${phase === "applying" ? html`<p>${t("historyImportApplying")}</p>` : nothing}
    ${hi?.errorKey ? html`<p class="bad">${t(hi.errorKey)}</p>` : nothing}
    ${hi?.error && !hi.errorKey ? html`<p class="bad">${t("historyImportFailed", { err: hi.error })}</p>` : nothing}
    ${result?.files.length
      ? html`<h4>${t("historyImportFilesTitle")}</h4>
          <table class="history-series">
            <thead>
              <tr>
                <th>${t("historyImportFileName")}</th>
                <th>${t("historySeriesPeriod")}</th>
                <th>${t("historySeriesHours")}</th>
                <th>${t("historyImportFileOverlap")}</th>
              </tr>
            </thead>
            <tbody>
              ${result.files.map((file) => {
                const name = fileNames?.[file.index - 1] ?? `#${file.index}`;
                const period =
                  file.period.first && file.period.last
                    ? `${formatHistoryIso(file.period.first, lang)} – ${formatHistoryIso(file.period.last, lang)}`
                    : "";
                return html`<tr>
                  <td>${name}</td>
                  <td>${period}</td>
                  <td>${file.hours}</td>
                  <td>${file.overlapHours}</td>
                </tr>`;
              })}
            </tbody>
          </table>`
      : nothing}
    ${result?.period
      ? html`<p>
          ${t("historyImportPeriod", {
            start: formatHistoryIso(result.period.start, lang),
            end: formatHistoryIso(result.period.end, lang),
          })}
        </p>`
      : nothing}
    ${hasExisting
      ? html`<p class="hint">${t("historyImportExistingInfo", { n: result!.existingHistory.length })}</p>`
      : nothing}
    ${importMode === "replace" ? html`<p class="bad">${t("historyImportModeReplaceWarn")}</p>` : nothing}
    ${result
      ? html`<p>
          ${t("historyImportHoursWrite", { n: result.hoursToImport })}
          · ${t("historyImportHoursSkipCutoff", { n: result.hoursSkippedCutoff })}
        </p>`
      : nothing}
    ${nothingToImport ? html`<p class="hint">${t("historyNoteNothingToImport")}</p>` : nothing}
    ${hasExisting && c.isAdmin
      ? html`<div class="classic-action">
          <button
            type="button"
            class="btn"
            @click=${() => {
              if (window.confirm(t("historyImportReplaceConfirm"))) {
                c.onPreviewHistoryImport({
                  texts: hi!.csvTexts ?? [],
                  names: hi!.fileNames ?? [],
                  mode: "replace",
                });
              }
            }}
          >
            ${t("historyImportReplacePreview")}
          </button>
          <button type="button" class="btn" @click=${() => {
            if (window.confirm(t("historyImportRemoveConfirm"))) {
              const alsoDash = window.confirm(t("historyImportRemoveDashboardConfirm"));
              c.onRemoveHistoryImport({ removeDashboard: alsoDash });
            }
          }}>${t("historyImportRemove")}</button>
        </div>`
      : nothing}
    ${result?.warnings.length
      ? html`<ul class="hint">
          ${result.warnings.map((code) => html`<li>${historyCodeLine(t, code, "warn", fileNames)}</li>`)}
        </ul>`
      : nothing}
    ${previewErrors.length
      ? html`<ul class="bad">
          ${previewErrors.map((code) => html`<li>${historyCodeLine(t, code, "err", fileNames)}</li>`)}
        </ul>`
      : nothing}
    ${result && Object.keys(result.series).length
      ? html`<h4>${t("historySeriesTitle")}</h4>
          <table class="history-series">
            <thead>
              <tr>
                <th>${t("historySeriesRole")}</th>
                <th>${t("historySeriesHoursNew")}</th>
                <th>${t("historySeriesHoursExisting")}</th>
                <th>${t("historySeriesHoursTotal")}</th>
                <th>${t("historySeriesPeriod")}</th>
                <th>${t("historySeriesAmount")}</th>
                <th>${t("historySeriesCutoff")}</th>
              </tr>
            </thead>
            <tbody>
              ${HISTORY_SERIES_ORDER.map((role) => {
                const entry = result.series[role];
                if (!entry) return nothing;
                const amount =
                  entry.meanW !== undefined
                    ? t("historySeriesMeanW", { w: entry.meanW })
                    : entry.totalKwh !== undefined
                      ? t("historyImportKwh", { kwh: entry.totalKwh })
                      : "";
                const period =
                  entry.first && entry.last
                    ? `${formatHistoryIso(entry.first, lang)} – ${formatHistoryIso(entry.last, lang)}`
                    : "";
                const cutoff = entry.cutoff ? formatHistoryIso(entry.cutoff, lang) : "";
                return html`<tr>
                  <td>${t(HISTORY_ROLE_LABEL[role] ?? "historyRoleSolar")}</td>
                  <td>${entry.hoursNew}</td>
                  <td>${entry.hoursExisting}</td>
                  <td>${entry.hoursTotal}</td>
                  <td>${period}</td>
                  <td>${amount}</td>
                  <td>${cutoff}</td>
                </tr>`;
              })}
            </tbody>
          </table>
          ${HISTORY_SERIES_ORDER.flatMap((role) => {
            const entry = result.series[role];
            if (!entry?.warnings.length) return [];
            return entry.warnings.map(
              (code) =>
                html`<p class="hint">${t(HISTORY_ROLE_LABEL[role] ?? "historyRoleSolar")}: ${historyCodeLine(t, code, "warn", fileNames)}</p>`,
            );
          })}`
      : nothing}
    ${result && Object.keys(result.consumersKwh).length
      ? html`<h4>${t("historyImportConsumersTitle")}</h4>
          ${Object.entries(result.consumersKwh).map(
            ([name, kwh]) => html`<div class="dep"><b>${name}</b><span>${t("historyImportKwh", { kwh })}</span></div>`,
          )}`
      : nothing}
    ${!c.isAdmin && result ? html`<p>${t("historyImportAdminOnly")}</p>` : nothing}
    ${canApply
      ? html`<div class="classic-action">
          <button type="button" class="btn primary" @click=${() => c.onApplyHistoryImport({ mode: importMode })}>
            ${importMode === "replace" ? t("historyImportReplaceApply") : t("historyImportFill")}
          </button>
        </div>`
      : nothing}
    ${result?.written && Object.keys(result.written).length
      ? html`<p class="ok">${t("historyImportDone")}
          ${Object.entries(result.written).map(
            ([id, n]) => html`<span> ${t("historyImportWritten", { id, n })}</span>`,
          )}</p>`
      : nothing}
    ${showDashboard ? historyDashboardBlock(c) : nothing}`;
}

function energyStatusCopy(state: EnergyDashboardStatus["state"]): Key | undefined {
  if (state === "ours") return "energyReady";
  if (state === "empty") return "energyEmpty";
  if (state === "partial") return "energyPartial";
  if (state === "foreign") return "energyForeign";
  if (state === "unavailable") return "energyUnavailable";
  return undefined;
}

function energyAction(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const status = c.energy;
  const state = status?.state ?? "checking";
  const open = html`<button type="button" class="btn primary" @click=${() => c.onOpenEnergy()}>${t("energyOpen")}</button>`;
  if (state === "checking") return html`<p>${t("energyChecking")}</p>`;
  if (state === "applying") return html`<p>${t("energyApplying")}</p>`;
  if (state === "error") {
    return html`<p class="bad">${t("energyFailed", { err: status?.error ?? "" })}</p>
      <button type="button" class="btn" @click=${() => c.onCheckEnergy()}>${t("energyRetry")}</button>`;
  }
  if (status?.energyReady === false) return html`<p class="bad">${t("energyNoComponent")}</p>`;
  if (state === "ours") return html`<p class="ok">${t("energyReady")}</p>${open}`;
  if (state === "unavailable" || !status?.ready) {
    return html`<p class="bad">${t("energyUnavailable")}</p>
      <button type="button" class="btn" @click=${() => c.onCheckEnergy()}>${t("energyRetry")}</button>`;
  }
  if (!c.isAdmin) return html`<p>${t("energyAdminOnly")}</p>`;
  const copy = energyStatusCopy(state);
  if (state === "empty") {
    return html`${copy ? html`<p>${t(copy)}</p>` : nothing}
      <button type="button" class="btn primary" @click=${() => c.onApplyEnergy("fill")}>${t("energyApply")}</button>`;
  }
  if (state === "partial") {
    return html`${copy ? html`<p>${t(copy)}</p>` : nothing}
      <div class="classic-action">
        <button type="button" class="btn primary" @click=${() => c.onApplyEnergy("fill")}>${t("energyFill")}</button>
        <button type="button" class="btn" @click=${() => c.onApplyEnergy("replace")}>${t("energyReplace")}</button>
      </div>`;
  }
  return html`${copy ? html`<p>${t(copy)}</p>` : nothing}
    <button type="button" class="btn primary" @click=${() => c.onApplyEnergy("replace")}>${t("energyReplace")}</button>`;
}

function energyGuide(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const sensors = c.energy?.sensors ?? {};
  const missing = c.energy?.missing ?? [];
  const extraSolar = c.energy?.extraSolar ?? [];
  const usesMaestro = Object.values(sensors).some((item) => item.origin === "maestro");
  return html`<div class="guide">
    <p>${t("energyLead")}</p>
    <h3>${t("energySensorsTitle")}</h3>
    ${ENERGY_ROLES.map(({ role, label }) => {
      const info = sensors[role];
      if (!info) {
        return missing.includes(role)
          ? html`<div class="dep"><b>${t(label)}</b><span class="bad">${t("energyMissing")}</span></div>`
          : nothing;
      }
      return html`<div class="dep"><b>${t(label)}</b><span class="ok">${info.entity_id} · ${t(ENERGY_ORIGIN[info.origin])}</span></div>`;
    })}
    ${usesMaestro ? html`<p class="hint">${t("energyMaestroNote")}</p>` : nothing}
    <h3>${t("energyExtraTitle")}</h3>
    <p class="hint">${t("energyFremdHint")}</p>
    ${extraSolar.length
      ? html`<p>${t("energyExtraKeep")}</p>
          ${extraSolar.map((id) => html`<div class="dep"><b>Solar</b><span class="ok">${id}</span></div>`)}`
      : nothing}
    <h3>${t("energyDevicesTitle")}</h3>
    <p class="hint">${t("energyDevicesHint")}</p>
    ${c.energy?.wallboxPower
      ? html`<p class=${c.energy.wallboxPower.available ? "hint" : "bad"}>${t(
          c.energy.wallboxPower.available ? "energyWallboxPowerOk" : "energyWallboxPowerMissing",
        )}
          <span class="ok"> ${c.energy.wallboxPower.entity_id}</span></p>`
      : nothing}
    ${(c.energy?.extraDevices ?? []).length
      ? html`<p>${t("energyExtraDevicesKeep")}</p>
          ${(c.energy?.extraDevices ?? []).map(
            (id) => html`<div class="dep"><b>${t("energyDeviceRow")}</b><span class="ok">${id}</span></div>`,
          )}`
      : nothing}
    <h3>${t("energyActionTitle")}</h3>
    <div class="classic-action">${energyAction(c)}</div>
    <p>${t("energyAfter")}</p>
    ${historyImportBlock(c)}
  </div>`;
}

export type GridChargeStrategy = "off" | "slots" | "threshold" | "dynamic_auto" | "dynamic_expert";

export interface StrategyView {
  /** Undefined when the backend has no strategy select yet: then every row stays visible. */
  strategy?: GridChargeStrategy;
  expert: boolean;
}

const STRATEGIES: readonly GridChargeStrategy[] = ["off", "slots", "threshold", "dynamic_auto", "dynamic_expert"];

export const strategyOf = (hass: Hass): GridChargeStrategy | undefined => {
  const id = S.grid_charge_strategy;
  const state = id ? hass.states[id]?.state : undefined;
  return STRATEGIES.find((item) => item === state);
};

export const isPlanStrategy = (strategy: GridChargeStrategy | undefined): boolean =>
  strategy === "dynamic_auto" || strategy === "dynamic_expert";

const ruleRows = (strategy: GridChargeStrategy | undefined): boolean => strategy === "slots" || strategy === "threshold";

/** Which tariff rows the chosen strategy reads. Rows without a rule are always shown. */
const ROW_WHEN: Record<string, (v: Required<StrategyView>) => boolean> = {
  price_plan_active: (v) => isPlanStrategy(v.strategy),
  max_grid_charge_kwh: (v) => v.strategy !== "off",
  cheap_threshold: (v) => v.strategy === "threshold",
  low_slot_target_soc: (v) => ruleRows(v.strategy),
  price_plan_max_soc: (v) => isPlanStrategy(v.strategy),
  low_slot_forecast_based: (v) => ruleRows(v.strategy) && v.expert,
  low_slot_hold_discharge: (v) => ruleRows(v.strategy) && v.expert,
  low_slot_grid_charge_jit: (v) => ruleRows(v.strategy),
  low_slot_grid_charge_even: (v) => ruleRows(v.strategy) && v.expert,
  price_plan_min_spread: (v) => v.strategy === "dynamic_expert",
  price_plan_efficiency: (v) => v.strategy === "dynamic_expert",
  price_plan_safety_factor: (v) => v.strategy === "dynamic_expert" || (ruleRows(v.strategy) && v.expert),
  // tariff_mode sits under Kosten (contract for accounting) — always visible.
  dynamic_tariff_enabled: (v) => v.expert,
  low_slot_grid_charge_enabled: (v) => v.expert,
  price_plan_enabled: (v) => v.expert,
};

export function rowVisible(key: string, view: StrategyView): boolean {
  if (!view.strategy) return true;
  const when = ROW_WHEN[key];
  return !when || when({ strategy: view.strategy, expert: view.expert });
}

export interface PvView {
  /** Undefined while the astro switch is not loaded: both time sets stay visible. */
  astro?: boolean;
  expert: boolean;
}

/** Astro replaces the fixed end hours. Tuning numbers stay in the expert view. */
const PV_WHEN: Record<string, (v: PvView) => boolean> = {
  charge_start_sunrise_offset_h: (v) => v.astro !== false,
  charge_end_sunset_offset_h: (v) => v.astro !== false,
  winter_minimum_hour: (v) => v.astro !== true,
  summer_charge_end: (v) => v.astro !== true,
  pv_forecast_threshold_kwh: (v) => v.expert,
  pv_forecast_safety_factor: (v) => v.expert,
  low_yield_threshold: (v) => v.expert,
  low_yield_reference_kwh: (v) => v.expert,
  low_yield_reference_kwh_per_kwp: (v) => v.expert,
};

export function pvRowVisible(key: string, view: PvView): boolean {
  const when = PV_WHEN[key];
  return !when || when(view);
}

/** Detail fields stay on screen and go quiet while every listed switch is off. */
const QUIET_IF_ALL_OFF: Record<string, readonly string[]> = {
  charge_target_late: ["two_tier_enabled"],
  late_charge_end_h: ["two_tier_enabled"],
  morning_cap_soc: ["morning_cap_enabled"],
  morning_cap_until_h: ["morning_cap_enabled"],
  fast_charge_floor_soc: ["fast_charge_floor_enabled"],
  spreading_target_soc: ["spreading_enabled"],
  gentle_charge_factor: ["gentle_charge_enabled"],
  upper_corridor: ["advanced_corridor"],
  lower_corridor: ["advanced_corridor", "lower_corridor_pause_enabled"],
  delay_min_soc: ["pv_forecast_enabled", "astro_enabled"],
  pv_forecast_threshold_kwh: ["pv_forecast_enabled"],
  pv_forecast_safety_factor: ["pv_forecast_enabled"],
  forward_looking_max_soc: ["forward_looking_enabled"],
  low_yield_threshold: ["low_yield_priority_enabled"],
  low_yield_reference_kwh: ["low_yield_priority_enabled"],
  low_yield_reference_kwh_per_kwp: ["low_yield_priority_enabled"],
  curtailment_activation_w: ["curtailment_guard_enabled"],
  curtailment_release_w: ["curtailment_guard_enabled"],
};

export function rowQuiet(key: string, on: (parent: string) => boolean | undefined): boolean {
  const parents = QUIET_IF_ALL_OFF[key];
  if (!parents) return false;
  const states = parents.map(on);
  if (states.some((state) => state === undefined)) return false;
  return states.every((state) => !state);
}

/** Values that exist only for this switch. They render inside its card. */
export const SWITCH_FIELDS: Record<string, readonly string[]> = {
  fixed_reserve_enabled: ["fixed_reserve_soc"],
  storm_reserve_enabled: [
    "storm_reserve_soc",
    "storm_grid_charge_enabled",
    "storm_min_level",
    "storm_lead_hours",
  ],
  outage_loads_enabled: ["outage_loads_delay_min"],
  seasonal_reserve_enabled: ["reserve_winter_percent", "reserve_equinox_percent", "seasonal_grid_charge_enabled"],
  hard_soc_limit_enabled: ["hard_soc_limit"],
  ht_enabled: ["ht_on", "ht_off", "ht_min", "ht_sockel", "ht_sat", "ht_sun"],
  two_tier_enabled: ["charge_target_late", "late_charge_end_h"],
  astro_enabled: ["charge_start_sunrise_offset_h", "charge_end_sunset_offset_h"],
  morning_cap_enabled: ["morning_cap_soc", "morning_cap_until_h"],
  fast_charge_floor_enabled: ["fast_charge_floor_soc"],
  spreading_enabled: ["spreading_target_soc"],
  gentle_charge_enabled: ["gentle_charge_factor"],
  advanced_corridor: ["upper_corridor"],
  pv_forecast_enabled: ["delay_min_soc", "pv_forecast_threshold_kwh", "pv_forecast_safety_factor"],
  forward_looking_enabled: ["forward_looking_max_soc"],
  low_yield_priority_enabled: ["low_yield_threshold", "low_yield_reference_kwh", "low_yield_reference_kwh_per_kwp"],
  curtailment_guard_enabled: ["curtailment_activation_w", "curtailment_release_w"],
  wallbox_enabled: [
    "wallbox_mode",
    "wallbox_max_price",
    "wallbox_type",
    "wallbox_min_current",
    "wallbox_max_current",
    "wallbox_min_surplus",
    "wallbox_battery_to_car",
    "wallbox_mode_reset",
  ],
  wallbox_priority_enabled: ["wallbox_priority_min_soc"],
  wallbox_discharge_guard_enabled: ["wallbox_discharge_guard_threshold_w"],
  evcc_enabled: ["evcc_discharge_limit_w", "evcc_house_limit_enabled", "evcc_grid_charge_enabled"],
  hp_enabled: ["hp_shadow", "hp_min_surplus", "hp_surplus_delay_minutes", "hp_off_surplus", "hp_subtract_battery", "hp_max_price", "hp_min_run_minutes", "hp_min_pause_minutes"],
  auto_mode_enabled: ["auto_mode_objective"],
  force_discharge: ["force_discharge_power_w"],
  discharge_lock: ["discharge_lock_power_w"],
};

/** Group a visible row list so a switch's own fields are not separate cards. */
export function bundleRows(keys: readonly string[]): { key: string; children: string[] }[] {
  const visible = new Set(keys);
  const nested = new Set<string>();
  for (const [parent, children] of Object.entries(SWITCH_FIELDS)) {
    if (!visible.has(parent)) continue;
    for (const child of children) if (visible.has(child)) nested.add(child);
  }
  return keys
    .filter((key) => !nested.has(key))
    .map((key) => ({
      key,
      children: (SWITCH_FIELDS[key] ?? []).filter((child) => visible.has(child)),
    }));
}

const switchOn = (hass: Hass, key: string): boolean | undefined => {
  const id = S[key];
  const state = id ? hass.states[id]?.state : undefined;
  if (state === "on") return true;
  if (state === "off") return false;
  return undefined;
};

/** Parent switches whose detail fields stay hidden while off (not only greyed). */
const COLLAPSE_WHEN_OFF = new Set(["ht_enabled"]);

function settingBlocks(
  c: ControlCtx,
  keys: readonly string[],
  extraQuiet: (key: string) => boolean = () => false,
): Array<TemplateResult | typeof nothing> {
  const { t } = c.i18n;
  return bundleRows(keys).map(({ key, children }) => {
    if (!children.length) return settingRow(c, key, extraQuiet(key));
    const off = switchOn(c.hass, key) === false;
    if (off && COLLAPSE_WHEN_OFF.has(key)) {
      return html`<div class="ctrl setting-bundle">
        ${settingRow(c, key, false, true)}
        <p class="hint">${t(key === "ht_enabled" ? "htOffHint" : "secHtHint")}</p>
      </div>`;
    }
    const held = (child: string) => {
      const parents = QUIET_IF_ALL_OFF[child];
      const shared = !!parents && (parents.length > 1 || parents[0] !== key);
      return shared ? extraQuiet(child) : off || extraQuiet(child);
    };
    const quietFields = children.every(held);
    return html`<div class="ctrl setting-bundle">
      ${settingRow(c, key, false, true)}
      <div class="bundle-fields ${quietFields ? "quiet" : ""}">
        ${children.map((child) => settingRow(c, child, held(child), true))}
      </div>
    </div>`;
  });
}

const clock = (hass: Hass, key: string): string => {
  const id = S[key];
  const value = id ? num(hass.states[id]) : undefined;
  if (value === undefined) return "–";
  const total = Math.round(value * 60);
  const hour = Math.floor(total / 60) % 24;
  const minute = ((total % 60) + 60) % 60;
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
};

/** The grid-charge part of the tariff area, also shown below the price plan. */
export const PLAN_CONTROLS: readonly SettingsSection[] = (
  SETTINGS_GROUPS.find((group) => group.id === "tariff")?.sections ?? []
).filter((section) => ["secStrategy", "secLimits", "secPlanTune", "secSwitches"].includes(section.title));

const EXPERT_KEY = "e3dc-maestro.settings-expert";
const PLAN_TUNE_KEY = "e3dc-maestro.plan-tune";

/** The price-plan settings start collapsed so the chart stays in view. */
export function loadPlanTuneOpen(): boolean {
  try {
    return localStorage.getItem(PLAN_TUNE_KEY) === "1";
  } catch {
    return false;
  }
}

export function savePlanTuneOpen(open: boolean): void {
  try {
    localStorage.setItem(PLAN_TUNE_KEY, open ? "1" : "0");
  } catch {
    // storage blocked or full: the block still toggles for this session
  }
}

export function loadExpert(): boolean {
  try {
    return localStorage.getItem(EXPERT_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveExpert(on: boolean): void {
  try {
    localStorage.setItem(EXPERT_KEY, on ? "1" : "0");
  } catch {
    // storage blocked or full: the view still switches for this session
  }
}

const PV_OPEN_KEY = "e3dc-maestro.pv-open";

/** Folded PV sections the user has opened. Missing storage means all of them start closed. */
export function loadPvOpen(): Set<string> {
  try {
    const raw = localStorage.getItem(PV_OPEN_KEY);
    if (!raw) return new Set();
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Set();
    return new Set(parsed.filter((item): item is string => typeof item === "string"));
  } catch {
    return new Set();
  }
}

export function savePvOpen(open: ReadonlySet<string>): void {
  try {
    localStorage.setItem(PV_OPEN_KEY, JSON.stringify([...open]));
  } catch {
    // storage blocked or full: the sections still toggle for this session
  }
}

const fmt = (hass: Hass, key: string, digits = 0): string => {
  const id = S[key];
  const value = id ? num(hass.states[id]) : undefined;
  return value === undefined ? "–" : value.toLocaleString(hass.language, { maximumFractionDigits: digits });
};

const tariffPriceFmt = (hass: Hass, key: string): string => {
  const id = S[key];
  const value = id ? num(hass.states[id]) : undefined;
  return formatEurKwh(value, hass.language ?? "de");
};

const fmtSigned = (hass: Hass, key: string, digits = 0): string => {
  const id = S[key];
  const value = id ? num(hass.states[id]) : undefined;
  return value === undefined
    ? "–"
    : value.toLocaleString(hass.language, { maximumFractionDigits: digits, signDisplay: "exceptZero" });
};

/** One sentence for a PV section, from the switches the engine actually reads. */
function pvSummary(hass: Hass, i18n: I18n, title: Key): string {
  const { t } = i18n;
  const on = (key: string) => switchOn(hass, key) === true;
  if (title === "secCorridor") {
    const soc = fmt(hass, "charge_target");
    return on("two_tier_enabled")
      ? t("sumTargetLate", { soc, late: fmt(hass, "charge_target_late"), hour: clock(hass, "late_charge_end_h") })
      : t("sumTarget", { soc });
  }
  if (title === "secWindows") {
    const line =
      switchOn(hass, "astro_enabled") === true
        ? t("sumWindowAstro", {
            start: fmtSigned(hass, "charge_start_sunrise_offset_h", 1),
            end: fmtSigned(hass, "charge_end_sunset_offset_h", 1),
          })
        : t("sumWindowHours", { winter: clock(hass, "winter_minimum_hour"), summer: clock(hass, "summer_charge_end") });
    return on("morning_cap_enabled")
      ? `${line} ${t("sumWindowCap", { soc: fmt(hass, "morning_cap_soc"), hour: clock(hass, "morning_cap_until_h") })}`
      : line;
  }
  if (title === "secShape") {
    const parts: string[] = [];
    if (on("fast_charge_floor_enabled")) parts.push(t("sumPowerFloor", { soc: fmt(hass, "fast_charge_floor_soc") }));
    if (on("spreading_enabled")) parts.push(t("sumPowerSpread", { soc: fmt(hass, "spreading_target_soc") }));
    if (on("gentle_charge_enabled")) parts.push(t("sumPowerGentle", { factor: fmt(hass, "gentle_charge_factor", 2) }));
    if (on("advanced_corridor")) {
      parts.push(t("sumPowerCorridor", { low: fmt(hass, "lower_corridor"), high: fmt(hass, "upper_corridor") }));
    } else if (on("lower_corridor_pause_enabled")) {
      parts.push(t("sumPowerPause", { low: fmt(hass, "lower_corridor") }));
    }
    return parts.length ? parts.join(" ") : t("sumPowerAuto");
  }
  const parts: string[] = [];
  if (on("pv_forecast_enabled")) parts.push(t("sumPvForecast"));
  if (on("forward_looking_enabled")) parts.push(t("sumPvForward", { soc: fmt(hass, "forward_looking_max_soc") }));
  if (on("low_yield_priority_enabled")) parts.push(t("sumPvLow"));
  if (on("curtailment_guard_enabled")) parts.push(t("sumPvCurtail"));
  return parts.length ? parts.join(" ") : t("sumPvNone");
}

const FOLD_CHEVRON = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>`;

function pvSections(c: SettingsCtx, sections: readonly SettingsSection[]): TemplateResult {
  const { t } = c.i18n;
  const view: PvView = { astro: switchOn(c.hass, "astro_enabled"), expert: c.expert };
  const quiet = (key: string) => rowQuiet(key, (parent) => switchOn(c.hass, parent));
  return html`${expertToggle(c)}
    ${sections.map((section) => {
      const rows = section.rows.filter((key) => pvRowVisible(key, view));
      const summary = html`<div class="strategy-summary"><p>${pvSummary(c.hass, c.i18n, section.title)}</p></div>`;
      if (!section.fold) {
        return html`<section class="settings-section">
          <h3>${t(section.title)}</h3>
          <p class="sub">${t(section.hint)}</p>
          ${settingBlocks(c, rows, quiet)}
          ${summary}
        </section>`;
      }
      const open = c.pvOpen.has(section.title);
      return html`<section class="settings-section settings-fold">
        <button type="button" class="group-head ${open ? "open" : ""}" aria-expanded=${open} @click=${() => c.onTogglePv(section.title)}>
          ${FOLD_CHEVRON}
          <span>${t(section.title)}</span>
        </button>
        ${summary}
        ${open
          ? html`<p class="sub">${t(section.hint)}</p>${settingBlocks(c, rows, quiet)}`
          : nothing}
      </section>`;
    })}`;
}

const jumpTo = (id: string) => (e: Event) => {
  e.preventDefault();
  const root = (e.currentTarget as HTMLElement).closest(".settings-detail");
  root?.querySelector(`#${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
};

/** One sentence that says what the chosen strategy does with the current values. */
function strategySummary(c: StrategyCtx, strategy: GridChargeStrategy): TemplateResult {
  const { t } = c.i18n;
  const capId = S.max_grid_charge_kwh;
  const cap = capId ? num(c.hass.states[capId]) : undefined;
  const lines: TemplateResult[] = [];
  if (strategy === "off") {
    lines.push(html`<p>${t("sumOff")}</p>`);
    lines.push(html`<p>${t("sumOffPlanHint")}</p>`);
  }
  if (strategy === "slots") {
    lines.push(html`<p>${t("sumSlots", { soc: fmt(c.hass, "low_slot_target_soc") })}</p>`);
    if (c.lowSlots === 0) {
      lines.push(html`<p>${t("sumSlotsNone")}
        <button type="button" class="text-link" @click=${jumpTo("tariff-slots")}>${t("sumJumpSlots")}</button></p>`);
    }
  }
  if (strategy === "threshold") {
    lines.push(
      html`<p>${t("sumThreshold", { price: tariffPriceFmt(c.hass, "cheap_threshold"), soc: fmt(c.hass, "low_slot_target_soc") })}</p>`,
    );
  }
  if (strategy !== "off" && cap !== undefined && cap > 0) {
    lines.push(html`<p>${t("sumCap", { kwh: fmt(c.hass, "max_grid_charge_kwh", 1) })}</p>`);
  }
  if (isPlanStrategy(strategy)) {
    lines.push(html`<p>${t("sumPlan", { soc: fmt(c.hass, "price_plan_max_soc") })}</p>`);
    lines.push(html`<p>${t(strategy === "dynamic_auto" ? "sumAuto" : "sumExpert")}</p>`);
    const active = S.price_plan_active ? isOn(c.hass.states[S.price_plan_active]) : false;
    lines.push(html`<p>${t(active ? "sumActive" : "sumShadow")}</p>`);
  }
  if (isPlanStrategy(strategy) && c.priceSensor === false && c.modul3) {
    lines.push(html`<p>${t("sumPlanModul3")}</p>`);
  } else if ((strategy === "threshold" || isPlanStrategy(strategy)) && c.priceSensor === false) {
    lines.push(html`<p>${t("sumNoPrice")}
      <button type="button" class="text-link" @click=${jumpTo("tariff-price")}>${t("sumJumpPrice")}</button></p>`);
  }
  return html`<div class="strategy-summary">${lines}</div>`;
}

function expertToggle(c: { i18n: I18n; expert: boolean; onExpert: (on: boolean) => void }): TemplateResult {
  const { t } = c.i18n;
  return html`<div class="ctrl setting-row">
    <div class="txt"><span class="name"><b>${t("expertView")}</b></span><span>${t("expertViewHint")}</span></div>
    <button
      class="switch ${c.expert ? "on" : ""}"
      role="switch"
      aria-checked=${c.expert}
      aria-label=${t("expertView")}
      @click=${() => c.onExpert(!c.expert)}
    ></button>
  </div>`;
}

function strategySections(c: StrategyCtx, sections: readonly SettingsSection[], headings: boolean): TemplateResult[] {
  const { t } = c.i18n;
  const strategy = strategyOf(c.hass);
  const view: StrategyView = { strategy, expert: c.expert };
  return sections.flatMap((section) => {
    const rows = section.rows.filter((key) => rowVisible(key, view));
    const lead = section.title === "secStrategy";
    if (!rows.length && !lead) return [];
    const planLimitsHint = section.title === "secLimits" && isPlanStrategy(strategy);
    return [
      html`<section class="settings-section">
        ${headings ? html`<h3>${t(section.title)}</h3><p class="sub">${t(section.hint)}</p>` : nothing}
        ${planLimitsHint ? html`<p class="hint">${t("secLimitsHintPlan")}</p>` : nothing}
        ${settingBlocks(c, rows)}
        ${lead && strategy ? strategySummary(c, strategy) : nothing}
        ${lead ? expertToggle(c) : nothing}
      </section>`,
    ];
  });
}

export function planControls(c: StrategyCtx & { planTuneOpen: boolean; onTogglePlanTune: () => void }): TemplateResult {
  const { t } = c.i18n;
  const strategy = strategyOf(c.hass);
  const open = c.planTuneOpen;
  return html`<div class="card plan-tune">
    <button
      type="button"
      class="group-head ${open ? "open" : ""}"
      aria-expanded=${open}
      @click=${() => c.onTogglePlanTune()}
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>
      <span>${t("planTune")}</span>
      ${open || !strategy ? nothing : html`<b class="group-sum">${c.i18n.option(strategy)}</b>`}
    </button>
    ${open
      ? html`<p class="hint">${t("planTuneHint")}</p>
        ${strategySections(c, PLAN_CONTROLS, true)}`
      : nothing}
  </div>`;
}

const DEFAULT_SIDEBAR_TITLE = "E3DC Maestro Cockpit";

function lookView(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const copy: Record<ThemeId, { title: Key; hint: Key }> = {
    dark: { title: "themeDark", hint: "themeDarkHint" },
    classic: { title: "themeClassic", hint: "themeClassicHint" },
    e3dc: { title: "themeE3dc", hint: "themeE3dcHint" },
    oled: { title: "themeOled", hint: "themeOledHint" },
    amber: { title: "themeAmber", hint: "themeAmberHint" },
    leitstand: { title: "themeLeitstand", hint: "themeLeitstandHint" },
    tibber: { title: "themeTibber", hint: "themeTibberHint" },
  };
  const flowCopy: Record<FlowStyleId, { title: Key; hint: Key }> = {
    nodes: { title: "flowStyleNodes", hint: "flowStyleNodesHint" },
    blob: { title: "flowStyleBlob", hint: "flowStyleBlobHint" },
    city: { title: "flowStyleCity", hint: "flowStyleCityHint" },
  };
  const showBanner = !c.alertBannerHidden;
  const sidebarTitle =
    typeof c.options.options.sidebar_title === "string" ? (c.options.options.sidebar_title as string) : "";
  const titleLocked = !c.options.isAdmin;
  return html`<p class="hint">${t("setLookHint")}</p>
  <p class="hint theme-preview-banner ${c.themePreviewing ? "on" : ""}" aria-live="polite">${c.themePreviewing ? t("themePreviewHint") : ""}</p>
  <div class="theme-choices" role="radiogroup" aria-label=${t("setLook")}>
    ${THEMES.map(
      (id) => html`<button
        type="button"
        class="theme-choice ${c.theme === id ? "on" : ""}"
        role="radio"
        aria-checked=${c.theme === id}
        @pointerenter=${() => c.onThemePreview(id)}
        @pointerleave=${() => c.onThemePreview(undefined)}
        @focus=${() => c.onThemePreview(id)}
        @blur=${() => c.onThemePreview(undefined)}
        @click=${() => c.onTheme(id)}
      >
        <span class="swatch ${id}" aria-hidden="true">
          <span class="swatch-rail"></span>
          <span class="swatch-stage">
            <span class="swatch-card"></span>
            <span class="swatch-bar"></span>
          </span>
        </span>
        <span class="txt"><b>${t(copy[id].title)}</b><span>${t(copy[id].hint)}</span></span>
      </button>`,
    )}
  </div>
  <div class="look-row">
    <div class="txt"><b>${t("lookMotion")}</b><span>${t("lookMotionHint")}</span></div>
    <button
      class="switch ${c.motion ? "on" : ""}"
      role="switch"
      aria-checked=${c.motion}
      aria-label=${t("lookMotion")}
      @click=${() => c.onMotion(!c.motion)}
    ></button>
  </div>
  <h3 class="look-flow-title">${t("lookDensity")}</h3>
  <p class="hint">${t("lookDensityHint")}</p>
  <div class="look-seg" role="radiogroup" aria-label=${t("lookDensity")}>
    ${DENSITIES.map((id) => {
      const label: Record<DensityId, Key> = {
        compact: "lookDensityCompact",
        normal: "lookDensityNormal",
        airy: "lookDensityAiry",
      };
      return html`<button
        type="button"
        class=${c.density === id ? "on" : ""}
        role="radio"
        aria-checked=${c.density === id}
        @click=${() => c.onDensity(id)}
      >${t(label[id])}</button>`;
    })}
  </div>
  <h3 class="look-flow-title">${t("lookCorners")}</h3>
  <p class="hint">${t("lookCornersHint")}</p>
  <div class="look-seg" role="radiogroup" aria-label=${t("lookCorners")}>
    ${CORNERS.map((id) => {
      const label: Record<CornersId, Key> = {
        auto: "lookCornersAuto",
        soft: "lookCornersSoft",
        medium: "lookCornersMedium",
        sharp: "lookCornersSharp",
      };
      return html`<button
        type="button"
        class=${c.corners === id ? "on" : ""}
        role="radio"
        aria-checked=${c.corners === id}
        @click=${() => c.onCorners(id)}
      >${t(label[id])}</button>`;
    })}
  </div>
  <h3 class="look-flow-title">${t("sidebarTitle")}</h3>
  <p class="hint">${t("sidebarTitleHint")}</p>
  <div class="ctrl setting-row look-sidebar">
    <input
      type="text"
      aria-label=${t("sidebarTitle")}
      maxlength="40"
      placeholder=${DEFAULT_SIDEBAR_TITLE}
      .value=${sidebarTitle}
      ?disabled=${titleLocked || c.pending.has("sidebar_title")}
      @change=${(e: Event) => {
        const next = (e.target as HTMLInputElement).value.trim();
        c.options.onChange("sidebar_title", next || null);
      }}
    />
  </div>
  <h3 class="look-flow-title">${t("flowStyleTitle")}</h3>
  <p class="hint">${t("flowStyleHint")}</p>
  <div class="theme-choices" role="radiogroup" aria-label=${t("flowStyleLabel")}>
    ${FLOW_STYLES.map(
      (id) => html`<button
        type="button"
        class="theme-choice ${c.flowStyle === id ? "on" : ""}"
        role="radio"
        aria-checked=${c.flowStyle === id}
        @click=${() => c.onFlowStyle(id)}
      >
        <span class="swatch flow-${id}" aria-hidden="true"></span>
        <span class="txt"><b>${t(flowCopy[id].title)}</b><span>${t(flowCopy[id].hint)}</span></span>
      </button>`,
    )}
  </div>
  <div class="ctrl setting-row look-banner">
    <div class="txt"><span class="name"><b>${t("alertBannerShow")}</b></span><span>${t("alertBannerShowHint")}</span></div>
    <button
      class="switch ${showBanner ? "on" : ""}"
      role="switch"
      aria-checked=${showBanner}
      aria-label=${t("alertBannerShow")}
      @click=${() => c.onAlertBannerHidden(showBanner)}
    ></button>
  </div>
  <div class="ctrl setting-row look-banner">
    <div class="txt"><span class="name"><b>${t("newsHintsShow")}</b></span><span>${t("newsHintsShowHint")}</span></div>
    <button
      class="switch ${c.newsHintsEnabled ? "on" : ""}"
      role="switch"
      aria-checked=${c.newsHintsEnabled}
      aria-label=${t("newsHintsShow")}
      @click=${() => c.onNewsHintsEnabled(!c.newsHintsEnabled)}
    ></button>
  </div>`;
}

export function settingsView(c: SettingsCtx): TemplateResult {
  const { t } = c.i18n;
  if (c.groupId === SETUP.id) return setupPage(c);
  if (c.groupId === LOOK.id) return lookView(c);
  if (c.groupId === CLASSIC_DASHBOARD.id) return classicGuide(c);
  if (c.groupId === ENERGY_DASHBOARD.id) return energyGuide(c);
  const current = SETTINGS_GROUPS.find((group) => group.id === c.groupId);
  if (current?.id === "pv") {
    return html`<div class="settings-detail">
      ${pvSections(c, current.sections)}
      ${optionSections(c.options, current.id)}
    </div>`;
  }
  if (current?.id === "tariff") {
    const strategyCtx: StrategyCtx = {
      ...c,
      lowSlots: c.options.ready ? c.options.slots.filter((slot) => slot.class_ === "low").length : undefined,
      priceSensor: c.options.ready ? !!c.options.options.price_sensor : undefined,
      modul3: c.options.ready && c.options.options.modul3_enabled === true,
    };
    const strategy = strategyOf(c.hass);
    const charge = current.sections.filter((section) =>
      ["secStrategy", "secLimits", "secPlanTune"].includes(section.title),
    );
    const after = current.sections.filter((section) =>
      ["secHt", "secCosts", "secSwitches"].includes(section.title),
    );
    return html`<div class="settings-detail">
      ${tariffPriceSections(c.options)}
      ${strategySections(strategyCtx, charge, true)}
      ${slotsEditor(c.options, strategy === "slots")}
      ${tariffModul3Sections(c.options)}
      ${strategySections(strategyCtx, after, true)}
    </div>`;
  }
  if (current?.id === "system") {
    return html`<div class="settings-detail">
      ${current.sections.map(
        (section) => html`<section class="settings-section">
          ${current.sections.length > 1 ? html`<h3>${t(section.title)}</h3><p class="sub">${t(section.hint)}</p>` : nothing}
          ${settingBlocks(c, section.rows)}
        </section>`,
      )}
      ${assistSettingsSection(c as AssistSettingsCtx)}
      ${optionSections(c.options, current.id)}
    </div>`;
  }
  if (current) {
    return html`<div class="settings-detail">
      ${current.sections.map(
        (section) => html`<section class="settings-section">
          ${current.sections.length > 1 ? html`<h3>${t(section.title)}</h3><p class="sub">${t(section.hint)}</p>` : nothing}
          ${settingBlocks(c, section.rows)}
        </section>
        ${current.id === "safety" && section.title === "secReserve"
          ? optionSections(
              c.options,
              current.id,
              (block) => block.title === "secAdaptive",
              false,
              html`${settingRow(c, "adaptive_reserve_enabled", false, true)}`,
            )
          : nothing}`,
      )}
      ${optionSections(
        c.options,
        current.id,
        current.id === "safety" ? (block) => block.title !== "secAdaptive" : undefined,
      )}
    </div>`;
  }
  const ready = Object.keys(S).length > 0;
  const phase = c.hass.states[E.phase]?.state;
  const hits = matchingSettings(c.settingsQuery, t, c.hass.language ?? "de", (key) => {
    const entity = c.hass.states[S[key]];
    return entity ? labelOf(entity, key) : undefined;
  });
  const openHit = (groupId: string) => {
    c.onSettingsQuery("");
    c.onOpenGroup(groupId);
  };
  return html`${ladderView(
    c.i18n,
    phase,
    isOn(c.hass.states[E.ctrlPlanControls]),
    isOn(c.hass.states[E.batteryPriority]),
    c.onOpenGroup,
  )}
    <label class="settings-search">
      <span class="sr">${t("settingsSearch")}</span>
      <input
        class="settings-query"
        type="search"
        placeholder=${t("settingsSearch")}
        .value=${c.settingsQuery}
        @input=${(e: Event) => c.onSettingsQuery((e.target as HTMLInputElement).value)}
      />
    </label>
    ${hits
      ? hits.length
        ? html`<div class="settings-hits" role="list">
            ${hits.map(
              (hit) => html`<button type="button" class="settings-hit" role="listitem" @click=${() => openHit(hit.groupId)}>
                <b>${hit.title}</b>
                <span>${hit.path}</span>
              </button>`,
            )}
          </div>`
        : html`<p class="hint">${t("settingsSearchEmpty")}</p>`
      : html`<div class="settings-tiles">
    ${tile(c, SETUP.id, SETUP.icon, SETUP.title, SETUP.hint)}
    ${tile(c, LOOK.id, LOOK.icon, LOOK.title, LOOK.hint)}
    ${tile(c, CLASSIC_DASHBOARD.id, CLASSIC_DASHBOARD.icon, CLASSIC_DASHBOARD.title, CLASSIC_DASHBOARD.hint)}
    ${tile(c, ENERGY_DASHBOARD.id, ENERGY_DASHBOARD.icon, ENERGY_DASHBOARD.title, ENERGY_DASHBOARD.hint)}
    ${ready
      ? SETTINGS_GROUPS.map((group) => (groupHasRows(c, group) ? tile(c, group.id, group.icon, group.title, group.hint) : nothing))
      : html`<p class="hint">${t("settingsPending")}</p>`}
  </div>`}`;
}

/** Tools landing, or one of its pages. */
export function toolsView(c: SettingsCtx): TemplateResult {
  if (c.groupId === SIZING.id) {
    return sizingPage(
      c.options,
      html`${SIZING_EXPANSION.map((key) => settingRow(c, key))}`,
      html`${SIZING_PRICES.map((key) => settingRow(c, key))}`,
    );
  }
  if (c.groupId === TARIFF_REPLAY.id) {
    return html`<div class="settings-detail">${tariffReplaySection(c.options as TariffReplayUiCtx)}</div>`;
  }
  if (c.groupId === MONTHLY_REPORT.id) {
    return html`<div class="settings-detail">${monthlyReportSection(c.options as MonthlyReportUiCtx)}</div>`;
  }
  if (c.groupId === AUDIT.id) {
    return html`<div class="settings-detail">${auditSection(c.options as AuditUiCtx)}</div>`;
  }
  if (c.groupId === SERVICE_CASE.id) {
    return html`<div class="settings-detail">${serviceCaseSection(c.options as ServiceCaseUiCtx)}</div>`;
  }
  const { t } = c.i18n;
  const ready = aiReady(c.hass);
  return html`<section class="tools-section">
    <div class="tools-head"><h2>${t("toolsCalcTitle")}</h2></div>
    <div class="settings-tiles">
      ${tile(c, AUDIT.id, AUDIT.icon, AUDIT.title, AUDIT.hint)}
      ${tile(c, SIZING.id, SIZING.icon, "setSizingTile", "setSizingTileHint")}
      ${tile(c, TARIFF_REPLAY.id, TARIFF_REPLAY.icon, TARIFF_REPLAY.title, TARIFF_REPLAY.hint)}
    </div>
  </section>
  <section class="tools-section ${ready ? "" : "ai-off"}">
    <div class="tools-head"><h2>${t("toolsAiTitle")}</h2><p>${t("toolsAiLead")}</p>${aiStatus(t, ready)}</div>
    <div class="settings-tiles">
      ${tile(c, MONTHLY_REPORT.id, MONTHLY_REPORT.icon, MONTHLY_REPORT.title, MONTHLY_REPORT.hint, "monthlyReportAiLine")}
      ${tile(c, SERVICE_CASE.id, SERVICE_CASE.icon, SERVICE_CASE.title, SERVICE_CASE.hint, "serviceCaseAiLine")}
    </div>
  </section>`;
}
