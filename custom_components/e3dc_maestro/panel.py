"""Register the Maestro cockpit as a sidebar panel."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .panel_options import (
    WS_PANEL_OPTIONS,
    WS_PANEL_OPTIONS_SET,
    ws_panel_options,
    ws_panel_options_set,
)
from .const import (
    E3DC_RSCP_DOMAIN,
    CONF_AUTO_MODE_ENABLED,
    CONF_FORCE_DISCHARGE_POWER_W,
    CONF_DISCHARGE_LOCK_POWER_W,
    CONF_FIXED_RESERVE_ENABLED,
    CONF_FIXED_RESERVE_SOC,
    CONF_FORWARD_LOOKING_ENABLED,
    CONF_INVERTER_POWER,
    CONF_PRICE_PLAN_ACTIVE,
    CONF_PRICE_PLAN_ENABLED,
    CONF_PV_BIAS_CORRECTION_ENABLED,
    CONF_PV_FORECAST_ENABLED,
    CONF_STORM_GRID_CHARGE_ENABLED,
    CONF_STORM_RESERVE_ENABLED,
    CONF_STORM_RESERVE_SOC,
    DOMAIN,
    PAUSE_HOURS,
    farm_controller_entry_ids,
)
from .frontend_cache import async_asset_query

_LOGGER = logging.getLogger(__name__)

# "e3dc-maestro" is taken by the Lovelace strategy dashboard.
PANEL_URL_PATH = "maestro-cockpit"
PANEL_COMPONENT = "e3dc-maestro-panel"
# Distinct from the classic Lovelace title "E3DC Maestro" (path e3dc-maestro).
# Overridable via entry option ``sidebar_title`` (Settings → Appearance).
PANEL_SIDEBAR_TITLE = "E3DC Maestro Cockpit"
# Served by the static path registered in dashboard_frontend.async_setup_frontend.
_PANEL_MODULE = f"/{DOMAIN}/frontend/panel/maestro-panel.js"
_PANEL_FLAG = f"{DOMAIN}_panel_registered"
_WS_FLAG = f"{DOMAIN}_panel_ws_registered"
WS_PANEL_PAUSE = f"{DOMAIN}/pause"
WS_PANEL_ENTITIES = f"{DOMAIN}/panel_entities"
WS_DEBUG_DUMP = f"{DOMAIN}/debug_dump"
WS_WARUM = f"{DOMAIN}/warum"
WS_NEWS_FEED = f"{DOMAIN}/news_feed"
WS_ENERGY_PREVIEW = f"{DOMAIN}/energy_dashboard/preview"
WS_ENERGY_APPLY = f"{DOMAIN}/energy_dashboard/apply"
WS_HISTORY_IMPORT_PREVIEW = f"{DOMAIN}/history_import/preview"
WS_HISTORY_IMPORT_APPLY = f"{DOMAIN}/history_import/apply"
WS_HISTORY_IMPORT_REMOVE = f"{DOMAIN}/history_import/remove"
WS_HISTORY_IMPORT_DASHBOARD_PREVIEW = f"{DOMAIN}/history_import/dashboard_preview"
WS_HISTORY_IMPORT_DASHBOARD_APPLY = f"{DOMAIN}/history_import/dashboard_apply"
WS_HISTORY_IMPORT_DASHBOARD_REMOVE = f"{DOMAIN}/history_import/dashboard_remove"
WS_ASSIST_SENTENCES_STATUS = f"{DOMAIN}/assist_sentences_status"
WS_ASSIST_SENTENCES_INSTALL = f"{DOMAIN}/assist_sentences_install"
WS_TARIFF_REPLAY_GET = f"{DOMAIN}/tariff_replay_get"
WS_TARIFF_REPLAY_RUN = f"{DOMAIN}/tariff_replay_run"
WS_MONTHLY_REPORT_GET = f"{DOMAIN}/monthly_report_get"
WS_MONTHLY_REPORT_RUN = f"{DOMAIN}/monthly_report_run"
WS_BATTERY_HEALTH_GET = f"{DOMAIN}/battery_health_get"
WS_BATTERY_HEALTH_SET = f"{DOMAIN}/battery_health_set"
WS_BATTERY_HEALTH_EXCLUDE = f"{DOMAIN}/battery_health_exclude"
WS_BATTERY_HEALTH_SCAN = f"{DOMAIN}/battery_health_scan"
WS_MONTHLY_REPORT_AI = f"{DOMAIN}/monthly_report_ai"
WS_AUDIT_GET = f"{DOMAIN}/audit_get"
WS_AUDIT_RUN = f"{DOMAIN}/audit_run"
WS_AUDIT_APPLY = f"{DOMAIN}/audit_apply"
WS_AUDIT_UNDO = f"{DOMAIN}/audit_undo"
WS_SERVICE_CASE_BUILD = f"{DOMAIN}/service_case_build"
WS_SERVICE_CASE_PRINT = f"{DOMAIN}/service_case_print"
WS_SERVICE_CASE_AI = f"{DOMAIN}/service_case_ai"
WS_SERVICE_CASE_PROBE = f"{DOMAIN}/service_case_probe"
WS_SERVICE_CASE_PROBE_STEP = f"{DOMAIN}/service_case_probe_step"
_CSV_MAX = 20 * 1024 * 1024
_CSV_TOTAL_MAX = 60 * 1024 * 1024

# Panel key -> (platform, entity description key). unique_id is "<entry_id>_<key>", so
# the panel finds its entities even after the user renamed them. Keys must match
# panel-src/src/entities.ts.
PANEL_ENTITIES: dict[str, tuple[str, str]] = {
    "phase": ("sensor", "phase"),
    "lastAction": ("sensor", "last_action"),
    "explanation": ("sensor", "decision_explanation"),
    "trajectory": ("sensor", "forecast_trajectory"),
    "plan": ("sensor", "price_plan"),
    "soc": ("sensor", "current_soc"),
    "targetSoc": ("sensor", "target_soc"),
    "pv": ("sensor", "pv_power"),
    "additionalPv": ("sensor", "additional_pv_power"),
    "house": ("sensor", "house_power"),
    "grid": ("sensor", "grid_power"),
    "battery": ("sensor", "battery_power"),
    "autonomy": ("sensor", "autonomy_time"),
    "costNet": ("sensor", "netto_kosten_heute"),
    "costToday": ("sensor", "kosten_heute"),
    "feedRevenue": ("sensor", "einspeise_erloes_heute"),
    "wear": ("sensor", "akku_verschleiss_heute"),
    "balance": ("sensor", "bilanz_heute"),
    "gridToBattery": ("sensor", "grid_to_battery_today"),
    "unjustified": ("binary_sensor", "unjustified_grid_charge"),
    "wallboxEnergy": ("sensor", "wallbox_energy_today"),
    "wallboxPower": ("sensor", "wallbox_power"),
    "feedInInterventions": ("sensor", "feed_in_interventions"),
    "feedInAvoided": ("sensor", "feed_in_avoided_today"),
    "curtailAvoided": ("sensor", "curtailment_avoided_today"),
    "feedInLimit": ("binary_sensor", "feed_in_limit_active"),
    "gridCharge": ("binary_sensor", "grid_charge_active"),
    "batteryPriority": ("binary_sensor", "battery_priority_active"),
    "lowYield": ("binary_sensor", "low_yield_day_active"),
    "forecastQuality": ("sensor", "forecast_data_quality"),
    "p10": ("sensor", "pv_forecast_remaining_p10"),
    "yieldToday": ("sensor", "low_yield_today_kwh"),
    "yieldRef": ("sensor", "low_yield_reference_kwh"),
    "yieldRatio": ("sensor", "low_yield_ratio"),
    "deficit": ("sensor", "tomorrow_deficit_kwh"),
    "seasonalReserve": ("sensor", "seasonal_reserve_soc"),
    "stormWarning": ("sensor", "storm_warning"),
    "pvBiasFactor": ("sensor", "pv_bias_factor"),
    "adaptiveReserve": ("sensor", "adaptive_reserve_soc"),
    "htReserve": ("sensor", "adaptive_ht_reserve_soc"),
    "forwardTarget": ("sensor", "forward_looking_target_soc"),
    "astroStart": ("sensor", "astro_charge_start"),
    "seasonalEnd": ("sensor", "seasonal_charge_end"),
    "pvDelayStart": ("sensor", "pv_delay_charge_start"),
    "tomorrowStart": ("sensor", "tomorrow_charge_start"),
    "tomorrowEnd": ("sensor", "tomorrow_charge_end"),
    "autoStrategy": ("sensor", "auto_active_strategy"),
    "autoSaving": ("sensor", "auto_estimated_savings"),
    "targetCharge": ("sensor", "target_charge_power"),
    "sizingStatus": ("sensor", "sizing_status"),
    "sizingMatrix": ("sensor", "sizing_matrix"),
    "sizingScenario": ("sensor", "sizing_scenario"),
    "sizingInverter": ("binary_sensor", "sizing_inverter_upgrade_needed"),
    "btnSizing": ("button", "run_sizing"),
    "saving": ("sensor", "pv_ersparnis_heute"),
    "selfUse": ("sensor", "eigenverbrauch_heute"),
    "importToday": ("sensor", "grid_draw_today"),
    "feedToday": ("sensor", "grid_feed_in_today"),
    "pvToday": ("sensor", "pv_production_today"),
    "pvExtraToday": ("sensor", "pv_additional_today"),
    "houseToday": ("sensor", "house_consumption_today"),
    "chargedToday": ("sensor", "charged_today"),
    "dischargedToday": ("sensor", "discharged_today"),
    "pvTomorrow": ("sensor", "tomorrow_pv_kwh"),
    "reachable": ("binary_sensor", "e3dc_reachable"),
    "gridOutage": ("binary_sensor", "grid_outage"),
    "chargeLock": ("binary_sensor", "charge_block_active"),
    "dischargeLock": ("binary_sensor", "discharge_block_active"),
    "htProtect": ("binary_sensor", "ht_protection_active"),
    "curtail": ("binary_sensor", "curtailment_guard_active"),
    "emergency": ("binary_sensor", "emergency_charge_active"),
    "chargeLimit": ("sensor", "charge_power_limit"),
    "dischargeLimit": ("sensor", "discharge_power_limit"),
    "sentChargeLimit": ("sensor", "sent_charge_power_limit"),
    "sentDischargeLimit": ("sensor", "sent_discharge_power_limit"),
    "forceDischargePower": ("number", CONF_FORCE_DISCHARGE_POWER_W),
    "dischargeLockPower": ("number", CONF_DISCHARGE_LOCK_POWER_W),
    "fixedReserveSoc": ("number", CONF_FIXED_RESERVE_SOC),
    "stormReserveSoc": ("number", CONF_STORM_RESERVE_SOC),
    "inverterPower": ("number", CONF_INVERTER_POWER),
    "ctrlActive": ("switch", "regelung_aktiv"),
    "ctrlPredictive": ("switch", CONF_FORWARD_LOOKING_ENABLED),
    "ctrlPvDelay": ("switch", CONF_PV_FORECAST_ENABLED),
    "ctrlPlanControls": ("switch", CONF_PRICE_PLAN_ACTIVE),
    "ctrlPlanShadow": ("switch", CONF_PRICE_PLAN_ENABLED),
    "ctrlAuto": ("switch", CONF_AUTO_MODE_ENABLED),
    "ctrlSnow": ("switch", "pv_snow"),
    "ctrlPvBias": ("switch", CONF_PV_BIAS_CORRECTION_ENABLED),
    "forceDischarge": ("switch", "force_discharge"),
    "manualDischargeLock": ("switch", "discharge_lock"),
    "fixedReserve": ("switch", CONF_FIXED_RESERVE_ENABLED),
    "stormReserve": ("switch", CONF_STORM_RESERVE_ENABLED),
    "stormGridCharge": ("switch", CONF_STORM_GRID_CHARGE_ENABLED),
    "debug": ("switch", "debug"),
    "debugLog": ("sensor", "debug_log"),
    "btnClear": ("button", "clear_limits"),
    "btnCharge": ("button", "manual_charge"),
    "selWallbox": ("select", "wallbox_type"),
    "selMorning": ("select", "morning_discharge_mode"),
    "selAuto": ("select", "auto_mode_objective"),
    "selTariff": ("select", "tariff_mode"),
    "selStrategy": ("select", "grid_charge_strategy"),
    "sohForecast": ("sensor", "soh_forecast"),
}

# Platforms whose entities are tunable from the settings screen. The key is the
# unique_id suffix ("<entry_id>_<key>"), so renamed entities keep working.
_SETTINGS_DOMAINS = frozenset({"number", "switch", "select", "button"})

# Panel key -> e3dc_rscp translation_key. One value per system, matched on the
# entity registry so renamed entity_ids keep working.
_PLANT_KEYS: dict[str, str] = {
    "mode": "pset-powermode",
    "powerValue": "pset-powervalue",
    "limitsOn": "pset-limit-enabled",
    "limitCharge": "pset-limit-charge",
    "limitDischarge": "pset-limit-discharge",
    "limitDischargeMin": "pset-limit-discharge-minimum",
    "manualCharge": "manual-charge-active",
    "manualEnergy": "manual-charge-energy",
    "pvDerated": "system-pv-derated",
    "emergencyPower": "system-emergency-power-started",
    "emergencyReserve": "system-emergency-reserve-reached",
    "rescueBattery": "system-rescue-battery-enabled",
    "weather": "pset-weatherregulationenabled",
    "weatherWait": "system-wait-for-weather-breakthrough",
    "autarky": "autarky",
    "selfConsumption": "selfconsumption",
    "houseL1": "house-l1",
    "houseL2": "house-l2",
    "houseL3": "house-l3",
    "gridL1": "grid-l1",
    "gridL2": "grid-l2",
    "gridL3": "grid-l3",
    "pviL1": "pvi-l1",
    "pviL2": "pvi-l2",
    "pviL3": "pvi-l3",
    "installedPeak": "system-battery-installed-peak",
    "batteryCapacity": "system-battery-installed-capacity",
    "acMax": "system-ac-maxpower",
    "chargeMax": "system-battery-charge-max",
    "dischargeMax": "system-battery-discharge-max",
    "deratePercent": "system-derate-percent",
    "deratePower": "system-derate-power",
    "extraProduction": "additional-production",
    "extraConsumption": "additional-consumption",
    "errors": "system-saved-errors",
    "gridVoltL1": "grid-voltage-l1",
    "gridVoltL2": "grid-voltage-l2",
    "gridVoltL3": "grid-voltage-l3",
    "emergencyStatus": "emergency-power-status",
}
# One set per MPP tracker. The number is only in the unique_id ("…_pvi-string-2-power").
_STRING_KEYS: dict[str, str] = {
    "power": "pvi-string-power",
    "voltage": "pvi-string-voltage",
    "current": "pvi-string-current",
}
_STRING_UNIQUE_ID = re.compile(r"pvi-string-(\d+)-")
_INVERTER_TEMP_KEY = "pvi-temperature"
_PACK_KEYS: dict[str, str] = {
    "soh": "battery-pack-state-of-health",
    "cycles": "battery-pack-charge-cycles",
    "energy": "battery-pack-usable-remaining-energy",
    "current": "battery-pack-current",
    "voltage": "battery-pack-module-voltage",
    "usableCapacity": "battery-pack-usable-capacity",
    "tempMax": "battery-pack-max-dcb-cell-temperature",
    "tempMin": "battery-pack-min-dcb-cell-temperature",
    "cellVoltMin": "bat-min-cell-voltage",
    "cellVoltMax": "bat-max-cell-voltage",
}
_WALLBOX_KEYS: dict[str, str] = {
    "plug": "wallbox-plug",
    "charging": "wallbox-charging",
    "phases": "wallbox-phases",
    "net": "wallbox-consumption-net",
    "sun": "wallbox-consumption-sun",
    "soc": "wallbox-soc",
    "current": "wallbox-max-charge-current",
}
# Device-reported module health, with hacs-e3dc's calculated SoH as fallback
# for systems that do not report one (e.g. some farm members). Design capacity
# (Ah) times design voltage (V) gives the module's gross energy; summed over all
# modules it matches the installed capacity and also works on S10X, whose
# installed-capacity sensor is wrong (hacs-e3dc#45).
_MODULE_KEYS: dict[str, str] = {
    "sohReported": "battery-module-soh-reported",
    "sohCalc": "battery-module-soh",
    "designCapacity": "battery-module-design-capacity",
    "designVoltage": "battery-module-design-voltage",
}
# System switches and numbers RSCP can write. Same translation may also exist as a sensor.
_GENERAL_CONTROLS: dict[str, str] = {
    "powersave": "pset-powersaving-enabled",
    "weather": "pset-weatherregulationenabled",
}
_WALLBOX_SYSTEM_CONTROLS: dict[str, str] = {
    "batteryBeforeCar": "battery-before-car-mode",
    "batteryToCar": "battery-to-car-mode",
    "enforcePower": "wallbox-enforce-power-assignment",
    "dischargeLimit": "battery-wallbox-discharge-limit",
}
_WALLBOX_CONTROLS: dict[str, str] = {
    "sunMode": "wallbox-sun-mode",
    "schuko": "wallbox-schuko",
    "maxCurrent": "wallbox-max-charge-current",
    "togglePhases": "wallbox-toggle-wallbox-phases",
    "toggleCharging": "wallbox-toggle-wallbox-charging",
}
# hacs-e3dc may ship these with entity_registry_enabled_default=False. The
# plant view reads them. Maestro must not enable another integration's
# registry entries; setup opens a repair that lists any still disabled by
# integration. User opt-outs stay off and raise no repair. Keys that
# hacs-e3dc never creates (additional-production without an external source,
# system-saved-errors) are absent from the registry and are left alone.
_PLANT_ENABLE_KEYS = frozenset({
    "system-derate-power",
    "system-ac-maxpower",
    "system-pv-derated",
    "pset-limit-discharge-minimum",
    "battery-module-soh-reported",
    "system-rescue-battery-enabled",
    "pset-powersaving-enabled",
})
_WRITABLE = frozenset({"switch", "number", "select", "button"})
_PLANT_DEVICE_KEYS = frozenset(
    {
        *_PACK_KEYS.values(),
        *_WALLBOX_KEYS.values(),
        *_MODULE_KEYS.values(),
        *_WALLBOX_CONTROLS.values(),
    }
)


def empty_plant() -> dict[str, Any]:
    return {
        "entities": {},
        "packs": [],
        "wallboxes": [],
        "strings": [],
        "inverterTemps": [],
        "controls": {"general": {}, "wallbox": {}},
        "identity": {},
    }


_READONLY = frozenset({"sensor", "binary_sensor"})


def _prefer_sensor(current: Any | None, candidate: Any) -> Any:
    """A sensor wins over a same-named switch or number so status rows stay read-only."""
    if current is None:
        return candidate
    if getattr(current, "domain", None) not in _READONLY and getattr(candidate, "domain", None) in _READONLY:
        return candidate
    return current


def _prefer_writable(current: Any | None, candidate: Any) -> Any:
    """A switch or number wins over a same-named sensor so the control can be changed."""
    if current is None:
        return candidate
    if getattr(current, "domain", None) not in _WRITABLE and getattr(candidate, "domain", None) in _WRITABLE:
        return candidate
    return current


def _is_farm_entry(ent: Any, farm_entry_ids: frozenset[str]) -> bool:
    entry_id = getattr(ent, "config_entry_id", None)
    return bool(entry_id) and entry_id in farm_entry_ids


def _prefer_farm_then(
    current: Any | None,
    candidate: Any,
    farm_entry_ids: frozenset[str],
    prefer,
) -> Any:
    """Farm-controller entities win over master/slave copies of the same key."""
    if current is None:
        return candidate
    cur_farm = _is_farm_entry(current, farm_entry_ids)
    cand_farm = _is_farm_entry(candidate, farm_entry_ids)
    if cand_farm != cur_farm:
        return candidate if cand_farm else current
    return prefer(current, candidate)


def _writable_ids(fields: dict[str, Any]) -> dict[str, str]:
    return {key: ent.entity_id for key, ent in fields.items() if getattr(ent, "domain", None) in _WRITABLE}


def plant_from_entries(
    reg_entries: list[Any],
    devices: dict[str, dict[str, Any]],
    farm_entry_ids: frozenset[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Group enabled e3dc_rscp registry entries into system, pack, module and control maps.

    When a farm controller entry is present, system scalars and writable system
    controls prefer that entry over master/slave duplicates. Packs, modules and
    wallboxes stay per device so every physical unit remains visible.
    """
    farm_ids = frozenset(farm_entry_ids or ())
    scalar_of = {translation: key for key, translation in _PLANT_KEYS.items()}
    pack_of = {translation: key for key, translation in _PACK_KEYS.items()}
    module_of = {translation: key for key, translation in _MODULE_KEYS.items()}
    wallbox_of = {translation: key for key, translation in _WALLBOX_KEYS.items()}
    general_of = {translation: key for key, translation in _GENERAL_CONTROLS.items()}
    wallbox_system_of = {translation: key for key, translation in _WALLBOX_SYSTEM_CONTROLS.items()}
    wallbox_control_of = {translation: key for key, translation in _WALLBOX_CONTROLS.items()}
    scalars: dict[str, Any] = {}
    packs: dict[str, dict[str, Any]] = {}
    modules: dict[str, dict[str, Any]] = {}
    wallboxes: dict[str, dict[str, Any]] = {}
    wallbox_controls: dict[str, dict[str, Any]] = {}
    general: dict[str, Any] = {}
    wallbox_system: dict[str, Any] = {}
    string_of = {translation: key for key, translation in _STRING_KEYS.items()}
    strings: dict[tuple[str, int], dict[str, str]] = {}
    inverter_temps: list[str] = []
    for ent in reg_entries:
        if getattr(ent, "disabled_by", None) is not None:
            continue
        translation = getattr(ent, "translation_key", None)
        if not translation:
            continue
        device_id = getattr(ent, "device_id", None) or ""
        if translation in scalar_of:
            key = scalar_of[translation]
            scalars[key] = _prefer_farm_then(scalars.get(key), ent, farm_ids, _prefer_sensor)
        if translation in general_of:
            key = general_of[translation]
            general[key] = _prefer_farm_then(general.get(key), ent, farm_ids, _prefer_writable)
        if translation in wallbox_system_of:
            key = wallbox_system_of[translation]
            wallbox_system[key] = _prefer_farm_then(
                wallbox_system.get(key), ent, farm_ids, _prefer_writable
            )
        if translation in string_of:
            match = _STRING_UNIQUE_ID.search(str(getattr(ent, "unique_id", None) or ""))
            if match:
                slot = strings.setdefault((device_id, int(match.group(1))), {})
                slot[string_of[translation]] = ent.entity_id
        elif translation == _INVERTER_TEMP_KEY:
            inverter_temps.append(ent.entity_id)
        if translation in pack_of:
            slot = packs.setdefault(device_id, {})
            key = pack_of[translation]
            slot[key] = _prefer_sensor(slot.get(key), ent)
        elif translation in module_of:
            slot = modules.setdefault(device_id, {})
            key = module_of[translation]
            slot[key] = _prefer_sensor(slot.get(key), ent)
        if translation in wallbox_of:
            slot = wallboxes.setdefault(device_id, {})
            key = wallbox_of[translation]
            slot[key] = _prefer_sensor(slot.get(key), ent)
        if translation in wallbox_control_of and getattr(ent, "domain", None) in _WRITABLE:
            slot = wallbox_controls.setdefault(device_id, {})
            key = wallbox_control_of[translation]
            slot[key] = _prefer_writable(slot.get(key), ent)

    def name_of(device_id: str) -> str:
        return str((devices.get(device_id) or {}).get("name") or "")

    modules_by_parent: dict[str, list[dict[str, Any]]] = {}
    for device_id, fields in modules.items():
        parent = str((devices.get(device_id) or {}).get("via") or device_id)
        modules_by_parent.setdefault(parent, []).append(
            {"name": name_of(device_id), "entities": {key: ent.entity_id for key, ent in fields.items()}}
        )
    for rows in modules_by_parent.values():
        rows.sort(key=lambda row: row["name"])

    pack_rows = []
    for device_id in set(packs) | set(modules_by_parent):
        fields = packs.get(device_id) or {}
        nested = modules_by_parent.get(device_id) or []
        if not fields and not nested:
            continue
        pack_rows.append(
            {
                "name": name_of(device_id),
                "entities": {key: ent.entity_id for key, ent in fields.items()},
                "modules": nested,
            }
        )
    pack_rows.sort(key=lambda row: row["name"])

    box_rows = []
    for device_id in set(wallboxes) | set(wallbox_controls):
        fields = wallboxes.get(device_id) or {}
        controls = wallbox_controls.get(device_id) or {}
        if not fields and not controls:
            continue
        box_rows.append(
            {
                "name": name_of(device_id),
                "entities": {key: ent.entity_id for key, ent in fields.items()},
                "controls": {key: ent.entity_id for key, ent in controls.items()},
            }
        )
    box_rows.sort(key=lambda row: row["name"])

    system = next(
        (
            getattr(scalars[key], "device_id", None)
            for key in ("mode", "autarky", "selfConsumption", "errors")
            if key in scalars and getattr(scalars[key], "device_id", None)
        ),
        None,
    )
    info = devices.get(system) or {} if system else {}
    identity = {
        key: str(info.get(key) or "")
        for key in ("name", "model", "serial", "firmware")
        if info.get(key)
    }
    return {
        "entities": {key: ent.entity_id for key, ent in scalars.items()},
        "packs": pack_rows,
        "wallboxes": box_rows,
        "strings": [{"number": number, "entities": fields} for (_device, number), fields in sorted(strings.items())],
        "inverterTemps": sorted(inverter_temps),
        "controls": {"general": _writable_ids(general), "wallbox": _writable_ids(wallbox_system)},
        "identity": identity,
    }


def _device_facts(hass: HomeAssistant, device_ids: set[str]) -> dict[str, dict[str, Any]]:
    if not device_ids:
        return {}
    registry = dr.async_get(hass)
    facts: dict[str, dict[str, Any]] = {}
    for device_id in device_ids:
        device = registry.async_get(device_id)
        if device is None:
            continue
        facts[device_id] = {
            "name": device.name_by_user or device.name or "",
            "via": device.via_device_id,
            "model": device.model or "",
            "serial": device.serial_number or "",
            "firmware": device.sw_version or "",
        }
    return facts


def _rscp_plant(hass: HomeAssistant, registry: Any) -> dict[str, Any]:
    loaded = [
        entry
        for entry in hass.config_entries.async_entries(E3DC_RSCP_DOMAIN)
        if entry.state == ConfigEntryState.LOADED
    ]
    reg_entries: list[Any] = []
    for entry in loaded:
        reg_entries.extend(er.async_entries_for_config_entry(registry, entry.entry_id))
    device_ids = {
        device_id
        for ent in reg_entries
        if (device_id := getattr(ent, "device_id", None))
        and getattr(ent, "translation_key", None) in _PLANT_DEVICE_KEYS | set(_PLANT_KEYS.values())
        and getattr(ent, "disabled_by", None) is None
    }
    facts = _device_facts(hass, device_ids)
    parents = {via for fact in facts.values() if (via := fact.get("via")) and via not in facts}
    facts.update(_device_facts(hass, parents))
    return plant_from_entries(reg_entries, facts, farm_controller_entry_ids(hass))


async def async_panel_module_url(hass: HomeAssistant) -> str:
    """Panel script URL. The file content is part of it so a new build is a new address.

    The iPad app and many browsers keep the previous script when the path stays
    the same. A content hash in the query forces them to fetch the new file
    without clearing the frontend cache.
    """
    script = Path(__file__).resolve().parent / "frontend" / "panel" / "maestro-panel.js"
    return f"{_PANEL_MODULE}?{await async_asset_query(hass, script)}"


def _settings_for(registry: Any, entry_id: str) -> tuple[dict[str, str], list[str]]:
    """Map every tunable entity of one config entry: unique_id suffix -> entity_id."""
    prefix = f"{entry_id}_"
    settings: dict[str, str] = {}
    disabled: list[str] = []
    for reg_entry in er.async_entries_for_config_entry(registry, entry_id):
        if reg_entry.domain not in _SETTINGS_DOMAINS:
            continue
        unique_id = reg_entry.unique_id or ""
        if not unique_id.startswith(prefix):
            continue
        key = unique_id[len(prefix):]
        if not key or key in settings:
            continue
        settings[key] = reg_entry.entity_id
        if reg_entry.disabled_by is not None:
            disabled.append(key)
    return settings, disabled


def panel_entities(hass: HomeAssistant) -> dict[str, Any]:
    """Resolve the panel keys to the current entity_ids of the (first loaded) Maestro entry."""
    entries = hass.config_entries.async_entries(DOMAIN)
    entry = next((e for e in entries if e.state == ConfigEntryState.LOADED), None)
    if entry is None:
        return {
            "entry_id": None,
            "entities": {},
            "disabled": [],
            "settings": {},
            "settings_disabled": [],
            "plant": empty_plant(),
        }
    registry = er.async_get(hass)
    entities: dict[str, str] = {}
    disabled: list[str] = []
    for key, (platform, description_key) in PANEL_ENTITIES.items():
        entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{description_key}")
        if entity_id is None:
            continue
        entities[key] = entity_id
        reg_entry = registry.async_get(entity_id)
        if reg_entry is not None and reg_entry.disabled_by is not None:
            disabled.append(key)
    settings, settings_disabled = _settings_for(registry, entry.entry_id)
    return {
        "entry_id": entry.entry_id,
        "entities": entities,
        "disabled": disabled,
        "settings": settings,
        "settings_disabled": settings_disabled,
        "plant": _rscp_plant(hass, registry),
    }


@websocket_api.websocket_command({vol.Required("type"): WS_PANEL_ENTITIES})
@callback
def _ws_panel_entities(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], panel_entities(hass))


@websocket_api.websocket_command({vol.Required("type"): WS_PANEL_OPTIONS})
@callback
def _ws_panel_options(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    ws_panel_options(hass, connection, msg)


@websocket_api.websocket_command(
    {vol.Required("type"): WS_PANEL_OPTIONS_SET, vol.Required("values"): dict}
)
@callback
def _ws_panel_options_set(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    ws_panel_options_set(hass, connection, msg)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_PANEL_PAUSE,
        vol.Required("hours"): vol.Any(None, vol.In(PAUSE_HOURS)),
    }
)
@callback
def _ws_panel_pause(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    entries = hass.config_entries.async_entries(DOMAIN)
    entry = next((item for item in entries if item.state == ConfigEntryState.LOADED), None)
    coordinator = None if entry is None else hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    coordinator.pause_for(msg["hours"])
    connection.send_result(msg["id"], {"hours": msg["hours"]})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): WS_DEBUG_DUMP})
@callback
def _ws_debug_dump(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Return a redacted support JSON for GitHub issues (panel download)."""
    from .support_dump import build_support_dump

    entries = hass.config_entries.async_entries(DOMAIN)
    entry = next((item for item in entries if item.state == ConfigEntryState.LOADED), None)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    connection.send_result(msg["id"], build_support_dump(hass, entry, coordinator))


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_WARUM,
        vol.Optional("why_not_phase"): vol.Any(str, None),
        vol.Optional("what_if_params"): vol.Any(dict, None),
        vol.Optional("what_if_state"): vol.Any(dict, None),
        vol.Optional("lookback_at"): vol.Any(str, None),
        vol.Optional("topic"): vol.In(
            [
                "current", "no_discharge", "no_charge", "no_grid_charge",
                "feed_in", "price_plan", "wallbox", "heat_pump", "lookback",
            ]
        ),
        vol.Optional("lang", default="de"): vol.In(["de", "en"]),
    }
)
@callback
def _ws_warum(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Decision path, why-not-phase-X, and what-if for the Warum panel."""
    from .assist import build_live_warum_payload, loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return

    payload = build_live_warum_payload(
        coordinator,
        topic=msg.get("topic"),
        lang=msg.get("lang", "de"),
        why_not_phase=msg.get("why_not_phase"),
        what_if_params=msg.get("what_if_params"),
        what_if_state=msg.get("what_if_state"),
        lookback_at=msg.get("lookback_at"),
    )
    connection.send_result(msg["id"], payload)


@websocket_api.websocket_command({vol.Required("type"): WS_ASSIST_SENTENCES_STATUS})
@callback
def _ws_assist_sentences_status(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Whether Maestro Assist sentence files are installed per language."""
    from .assist import async_sentences_status

    connection.send_result(msg["id"], async_sentences_status(hass))


@websocket_api.websocket_command({vol.Required("type"): WS_ASSIST_SENTENCES_INSTALL})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_assist_sentences_install(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    """Write custom_sentences YAML for Maestro Warum intents and reload conversation."""
    from .assist import async_install_sentences

    connection.send_result(msg["id"], await async_install_sentences(hass))


@websocket_api.websocket_command({vol.Required("type"): WS_TARIFF_REPLAY_GET})
@websocket_api.async_response
async def _ws_tariff_replay_get(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    connection.send_result(msg["id"], await coordinator.async_tariff_replay_get_payload())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_TARIFF_REPLAY_RUN,
        vol.Optional("candidates", default=[]): list,
        vol.Optional("base_fee_current", default=0.0): vol.Coerce(float),
        vol.Optional("markup_current_eur_kwh", default=0.0): vol.Coerce(float),
        vol.Optional("fetch_spot", default=False): bool,
    }
)
@websocket_api.async_response
async def _ws_tariff_replay_run(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .assist import loaded_coordinator
    from .coordinator_tariff_replay import validate_tariff_replay_run

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    from .coordinator_tariff_replay import TariffReplayValidationError

    try:
        validated = validate_tariff_replay_run(msg)
    except TariffReplayValidationError as err:
        connection.send_error(msg["id"], "invalid_payload", str(err))
        return
    await coordinator.async_tariff_replay_run(validated)
    connection.send_result(msg["id"], await coordinator.async_tariff_replay_get_payload())


@websocket_api.websocket_command(
    {vol.Required("type"): WS_MONTHLY_REPORT_GET, vol.Optional("lang", default="de"): str}
)
@websocket_api.async_response
async def _ws_monthly_report_get(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    connection.send_result(msg["id"], coordinator.monthly_report_payload(msg.get("lang", "de")))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_MONTHLY_REPORT_RUN,
        vol.Required("month"): str,
        vol.Optional("lang", default="de"): str,
    }
)
@websocket_api.async_response
async def _ws_monthly_report_run(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    if msg["month"] not in coordinator.selectable_report_months():
        connection.send_error(msg["id"], "invalid_month", "month out of range")
        return
    try:
        report = await coordinator.async_monthly_report_run(msg["month"])
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Monatsbericht fehlgeschlagen: %s", err)
        connection.send_error(msg["id"], "failed", str(err))
        return
    if report is None:
        connection.send_error(msg["id"], "no_data", "No statistics for this month")
        return
    connection.send_result(msg["id"], coordinator.monthly_report_payload(msg.get("lang", "de")))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_MONTHLY_REPORT_AI,
        vol.Required("month"): str,
        vol.Optional("lang", default="de"): vol.In(["de", "en"]),
    }
)
@websocket_api.async_response
async def _ws_monthly_report_ai(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    """KI-Text zum Bericht schreiben lassen. Braucht die Zustimmung in den Optionen."""
    from .assist import loaded_coordinator
    from .coordinator_monthly_report import AiReportError

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    if msg["month"] not in coordinator.selectable_report_months():
        connection.send_error(msg["id"], "invalid_month", "month out of range")
        return
    lang = msg.get("lang", "de")
    try:
        await coordinator.async_ai_report_run(msg["month"], lang)
    except AiReportError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("KI-Bericht fehlgeschlagen: %s", err)
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], coordinator.monthly_report_payload(lang))


@websocket_api.websocket_command(
    {vol.Required("type"): WS_AUDIT_GET, vol.Optional("lang", default="de"): str}
)
@websocket_api.async_response
async def _ws_audit_get(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    connection.send_result(msg["id"], coordinator.audit_payload(msg.get("lang", "de")))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): WS_AUDIT_RUN, vol.Optional("lang", default="de"): str}
)
@websocket_api.async_response
async def _ws_audit_run(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Audit im Hintergrund starten. Den Fortschritt liefert ``audit_get``."""
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    coordinator.start_audit()
    connection.send_result(msg["id"], coordinator.audit_payload(msg.get("lang", "de")))


async def _audit_change(hass: HomeAssistant, connection: Any, msg: dict[str, Any], method: str, *args: Any) -> None:
    from .assist import loaded_coordinator
    from .coordinator_audit import AuditApplyError

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    try:
        reloaded = await getattr(coordinator, method)(*args)
    except AuditApplyError as err:
        connection.send_error(msg["id"], err.code, "Setting not changed")
        return
    connection.send_result(
        msg["id"], {**coordinator.audit_payload(msg.get("lang", "de")), "reloaded": reloaded}
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_AUDIT_APPLY,
        vol.Required("ref"): str,
        vol.Required("expected"): dict,
        vol.Optional("lang", default="de"): str,
    }
)
@websocket_api.async_response
async def _ws_audit_apply(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Werte eines Befunds übernehmen. Sie kommen aus dem gespeicherten Audit, nicht vom Client."""
    await _audit_change(hass, connection, msg, "async_apply_audit", msg["ref"], msg["expected"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_AUDIT_UNDO,
        vol.Required("id_applied"): str,
        vol.Optional("lang", default="de"): str,
    }
)
@websocket_api.async_response
async def _ws_audit_undo(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    await _audit_change(hass, connection, msg, "async_undo_audit", msg["id_applied"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SERVICE_CASE_BUILD,
        vol.Required("case"): vol.In(["battery", "pv", "grid", "commands"]),
        vol.Required("day"): str,
        vol.Optional("note", default=""): str,
        vol.Optional("lang", default="de"): str,
    }
)
@websocket_api.async_response
async def _ws_service_case_build(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Belege zu einem Problem sammeln und als Mappe zurückgeben."""
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    try:
        doc = await coordinator.async_service_case(
            msg["case"], msg["day"], msg.get("note", ""), msg.get("lang", "de")
        )
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "Invalid day")
        return
    connection.send_result(msg["id"], doc)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SERVICE_CASE_PRINT,
        vol.Required("doc"): str,
        vol.Required("letter"): str,
        vol.Optional("hide", default=[]): [str],
        vol.Optional("add", default=[]): [str],
    }
)
@callback
def _ws_service_case_print(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Auswahl für die Druckseite merken. Geöffnet wird sie über einen signierten Pfad."""
    from .assist import loaded_coordinator
    from .service_case_view import service_case_path

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    if not coordinator.service_case_select(msg["doc"], msg["letter"], msg.get("hide", []), msg.get("add", [])):
        connection.send_error(msg["id"], "expired", "Document is gone")
        return
    connection.send_result(msg["id"], {"path": service_case_path(msg["doc"])})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SERVICE_CASE_AI,
        vol.Required("doc"): str,
        vol.Required("prompt"): str,
    }
)
@websocket_api.async_response
async def _ws_service_case_ai(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Den im Panel gezeigten Auftrag an die KI des Nutzers geben."""
    from .assist import loaded_coordinator
    from .coordinator_monthly_report import AiReportError

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    try:
        text = await coordinator.async_service_case_ai(msg["doc"], msg["prompt"])
    except AiReportError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], {"text": text})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SERVICE_CASE_PROBE,
        vol.Required("doc"): str,
        vol.Optional("groups", default=[]): [str],
    }
)
@websocket_api.async_response
async def _ws_service_case_probe(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Untersuchung vorbereiten: Grundbelege und der erste Auftrag zum Nachlesen."""
    await _send_probe(hass, connection, msg, lambda c: c.async_service_case_probe(msg["doc"], msg.get("groups", [])))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SERVICE_CASE_PROBE_STEP,
        vol.Required("doc"): str,
        vol.Optional("answers", default=[]): [str],
    }
)
@websocket_api.async_response
async def _ws_service_case_probe_step(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Eine Runde der Untersuchung. Das Panel ruft sie auf, bis sie fertig ist oder etwas fragt."""
    await _send_probe(
        hass, connection, msg, lambda c: c.async_service_case_probe_step(msg["doc"], msg.get("answers", []))
    )


async def _send_probe(hass: HomeAssistant, connection: Any, msg: dict[str, Any], call: Any) -> None:
    from .assist import loaded_coordinator
    from .coordinator_monthly_report import AiReportError

    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return
    try:
        view = await call(coordinator)
    except AiReportError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], view)


def _health_coordinator(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> Any:
    """Koordinator mit geladenen Messungen, sonst eine Fehlerantwort und ``None``."""
    from .assist import loaded_coordinator

    coordinator = loaded_coordinator(hass)
    if coordinator is None or not coordinator.battery_health_payload()["loaded"]:
        connection.send_error(msg["id"], "not_loaded", "Maestro is not loaded")
        return None
    return coordinator


@websocket_api.websocket_command({vol.Required("type"): WS_BATTERY_HEALTH_GET})
@callback
def _ws_battery_health_get(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    if (coordinator := _health_coordinator(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], coordinator.battery_health_payload())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_BATTERY_HEALTH_SET,
        vol.Required("rated_kwh"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=1, max=500))),
        vol.Required("warranty_pct"): vol.All(vol.Coerce(float), vol.Range(min=1, max=100)),
        vol.Required("warranty_until"): vol.Any(None, str),
    }
)
@callback
def _ws_battery_health_set(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Angaben zur Garantie speichern. Die Regelung liest sie nicht."""
    if (coordinator := _health_coordinator(hass, connection, msg)) is not None:
        coordinator.set_battery_health_settings(msg)
        connection.send_result(msg["id"], coordinator.battery_health_payload())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_BATTERY_HEALTH_EXCLUDE,
        vol.Required("measurement"): str,
        vol.Required("excluded"): bool,
    }
)
@callback
def _ws_battery_health_exclude(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    if (coordinator := _health_coordinator(hass, connection, msg)) is None:
        return
    if not coordinator.set_battery_health_excluded(msg["measurement"], msg["excluded"]):
        connection.send_error(msg["id"], "not_found", "Unknown measurement")
        return
    connection.send_result(msg["id"], coordinator.battery_health_payload())


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): WS_BATTERY_HEALTH_SCAN})
@callback
def _ws_battery_health_scan(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Langzeitstatistik nach früheren Entladungen durchsuchen."""
    if (coordinator := _health_coordinator(hass, connection, msg)) is not None:
        coordinator.start_battery_health_scan()
        connection.send_result(msg["id"], coordinator.battery_health_payload())


@websocket_api.websocket_command({vol.Required("type"): WS_NEWS_FEED})
@websocket_api.async_response
async def _ws_news_feed(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Latest Maestro News item for the cockpit tip (public RSS via HA)."""
    from .news_feed import async_fetch_latest

    connection.send_result(msg["id"], await async_fetch_latest(hass))


@websocket_api.websocket_command({vol.Required("type"): WS_ENERGY_PREVIEW})
@websocket_api.async_response
async def _ws_energy_preview(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    from .energy_dashboard import async_energy_dashboard_preview

    connection.send_result(msg["id"], await async_energy_dashboard_preview(hass))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_ENERGY_APPLY,
        vol.Optional("mode", default="fill"): vol.In(["fill", "replace"]),
    }
)
@websocket_api.async_response
async def _ws_energy_apply(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    from .energy_dashboard import async_energy_dashboard_apply

    connection.send_result(msg["id"], await async_energy_dashboard_apply(hass, msg["mode"]))


_CSV_FIELDS = {
    vol.Optional("csv_texts"): [vol.All(str, vol.Length(max=_CSV_MAX))],
    vol.Optional("csv_text"): vol.All(str, vol.Length(max=_CSV_MAX)),
    vol.Optional("csv"): vol.All(str, vol.Length(max=_CSV_MAX)),  # legacy alias of csv_text
    vol.Optional("mode"): vol.In(["extend", "replace"]),
    vol.Optional("replace"): bool,  # legacy: True -> mode "replace"
}


def _history_import_args(msg: dict[str, Any]) -> tuple[list[str], str] | str:
    """(csv_texts, mode) from a WS message; error code when payload is missing or too large."""
    texts = list(msg.get("csv_texts") or [])
    single = msg.get("csv_text", msg.get("csv"))
    if single is not None:
        texts.append(single)
    if not texts:
        return "csv_missing"
    if sum(len(t) for t in texts) > _CSV_TOTAL_MAX:
        return "csv_too_large"
    mode = msg.get("mode") or ("replace" if msg.get("replace") else "extend")
    return texts, mode


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): WS_HISTORY_IMPORT_PREVIEW, **_CSV_FIELDS})
@websocket_api.async_response
async def _ws_history_import_preview(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    from .csv_history_import import preview

    args = _history_import_args(msg)
    if isinstance(args, str):
        connection.send_error(msg["id"], args, args)
        return
    connection.send_result(msg["id"], await preview(hass, *args))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): WS_HISTORY_IMPORT_APPLY, vol.Optional("expected_hash"): str, **_CSV_FIELDS}
)
@websocket_api.async_response
async def _ws_history_import_apply(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    from .csv_history_import import apply

    args = _history_import_args(msg)
    if isinstance(args, str):
        connection.send_error(msg["id"], args, args)
        return
    connection.send_result(msg["id"], await apply(hass, args[0], msg.get("expected_hash"), args[1]))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_HISTORY_IMPORT_REMOVE,
        vol.Optional("remove_dashboard"): bool,
    }
)
@websocket_api.async_response
async def _ws_history_import_remove(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    from .csv_history_import import remove_history
    from .energy_dashboard import async_history_import_dashboard_remove

    result = await remove_history(hass)
    if msg.get("remove_dashboard") and result.get("ok"):
        dash = await async_history_import_dashboard_remove(hass)
        result["dashboard_removed"] = dash.get("removed") or []
        if dash.get("error"):
            result["errors"] = [*result.get("errors", []), str(dash["error"])]
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): WS_HISTORY_IMPORT_DASHBOARD_PREVIEW})
@websocket_api.async_response
async def _ws_history_import_dashboard_preview(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .energy_dashboard import async_history_import_dashboard_preview

    connection.send_result(msg["id"], await async_history_import_dashboard_preview(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): WS_HISTORY_IMPORT_DASHBOARD_APPLY})
@websocket_api.async_response
async def _ws_history_import_dashboard_apply(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .energy_dashboard import async_history_import_dashboard_apply

    connection.send_result(msg["id"], await async_history_import_dashboard_apply(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): WS_HISTORY_IMPORT_DASHBOARD_REMOVE})
@websocket_api.async_response
async def _ws_history_import_dashboard_remove(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any]
) -> None:
    from .energy_dashboard import async_history_import_dashboard_remove

    connection.send_result(msg["id"], await async_history_import_dashboard_remove(hass))


def effective_sidebar_title(hass: HomeAssistant) -> str:
    """Sidebar label: entry option ``sidebar_title``, else the default."""
    config_entries = getattr(hass, "config_entries", None)
    if config_entries is None:
        return PANEL_SIDEBAR_TITLE
    entries = config_entries.async_entries(DOMAIN)
    # The panel is registered from async_setup_entry, where the entry is still
    # SETUP_IN_PROGRESS. Requiring LOADED there dropped the custom title on every restart.
    active = (ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS)
    entry = next((item for item in entries if item.state in active), None)
    if entry is None:
        return PANEL_SIDEBAR_TITLE
    raw = entry.options.get("sidebar_title")
    if isinstance(raw, str):
        cleaned = raw.strip()
        if cleaned:
            return cleaned[:40]
    return PANEL_SIDEBAR_TITLE


async def async_register_panel(hass: HomeAssistant) -> None:
    """Add the Maestro panel to the sidebar (for all users).

    Re-registers when the script content or sidebar title changed, so a HACS
    update, live deploy, or rename gets a fresh sidebar entry without clearing
    the browser cache.

    Never raises: a panel problem must not keep the control loop from starting.
    """
    if not hass.data.get(_WS_FLAG):
        # HA offers no way to unregister a command, so it stays across entry reloads.
        websocket_api.async_register_command(hass, _ws_panel_entities)
        websocket_api.async_register_command(hass, _ws_panel_options)
        websocket_api.async_register_command(hass, _ws_panel_options_set)
        websocket_api.async_register_command(hass, _ws_panel_pause)
        websocket_api.async_register_command(hass, _ws_debug_dump)
        websocket_api.async_register_command(hass, _ws_warum)
        websocket_api.async_register_command(hass, _ws_news_feed)
        websocket_api.async_register_command(hass, _ws_energy_preview)
        websocket_api.async_register_command(hass, _ws_energy_apply)
        websocket_api.async_register_command(hass, _ws_history_import_preview)
        websocket_api.async_register_command(hass, _ws_history_import_apply)
        websocket_api.async_register_command(hass, _ws_history_import_remove)
        websocket_api.async_register_command(hass, _ws_history_import_dashboard_preview)
        websocket_api.async_register_command(hass, _ws_history_import_dashboard_apply)
        websocket_api.async_register_command(hass, _ws_history_import_dashboard_remove)
        websocket_api.async_register_command(hass, _ws_assist_sentences_status)
        websocket_api.async_register_command(hass, _ws_assist_sentences_install)
        websocket_api.async_register_command(hass, _ws_tariff_replay_get)
        websocket_api.async_register_command(hass, _ws_tariff_replay_run)
        websocket_api.async_register_command(hass, _ws_monthly_report_get)
        websocket_api.async_register_command(hass, _ws_monthly_report_run)
        websocket_api.async_register_command(hass, _ws_monthly_report_ai)
        websocket_api.async_register_command(hass, _ws_audit_get)
        websocket_api.async_register_command(hass, _ws_audit_run)
        websocket_api.async_register_command(hass, _ws_audit_apply)
        websocket_api.async_register_command(hass, _ws_audit_undo)
        websocket_api.async_register_command(hass, _ws_service_case_build)
        websocket_api.async_register_command(hass, _ws_service_case_print)
        websocket_api.async_register_command(hass, _ws_service_case_ai)
        websocket_api.async_register_command(hass, _ws_service_case_probe)
        websocket_api.async_register_command(hass, _ws_service_case_probe_step)
        websocket_api.async_register_command(hass, _ws_battery_health_get)
        websocket_api.async_register_command(hass, _ws_battery_health_set)
        websocket_api.async_register_command(hass, _ws_battery_health_exclude)
        websocket_api.async_register_command(hass, _ws_battery_health_scan)
        hass.data[_WS_FLAG] = True
    module_url = await async_panel_module_url(hass)
    title = effective_sidebar_title(hass)
    # Include title so a rename re-registers even when the JS hash is unchanged.
    fingerprint = (module_url, title)
    registered = hass.data.get(_PANEL_FLAG)
    if registered == fingerprint:
        return
    if registered:
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
        hass.data.pop(_PANEL_FLAG, None)
    try:
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL_PATH,
            webcomponent_name=PANEL_COMPONENT,
            sidebar_title=title,
            sidebar_icon="mdi:battery-charging-high",
            module_url=module_url,
            require_admin=False,
        )
    except ValueError as err:
        _LOGGER.warning("E3DC Maestro: Cockpit-Panel nicht registriert: %s", err)
        return
    hass.data[_PANEL_FLAG] = fingerprint


def async_unregister_panel(hass: HomeAssistant) -> None:
    """Remove the panel from the sidebar."""
    if hass.data.pop(_PANEL_FLAG, None) is not None:
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
