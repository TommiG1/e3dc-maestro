"""Read and patch Maestro options from the cockpit.

The allow-list mirrors the config-flow schemas. Live parameters (fields on
``MaestroParams``) go through ``update_param`` and do not reload. Soft options
(price sensor, Energyforecast, Modul 3, tariff slots, PV forecast sensors) live only on the config
entry and are written without a reload — a full reload drops the cockpit
websocket mid-click. Entity wiring still reloads the integration.
"""
from __future__ import annotations

import re
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (
    AUTO_MODE_OBJECTIVES,
    CONF_EVCC_NOW_VALUE,
    CONF_LOWER_CORRIDOR,
    CONF_SIZING_WALLBOX_ENERGY_SENSOR,
    CONF_UPPER_CORRIDOR,
    CONF_WALLBOX_ENERGY_SENSOR,
    CONF_WALLBOX_MAX_CURRENT,
    CONF_WALLBOX_MIN_CURRENT,
    DEFAULT_EVCC_NOW_VALUE,
    DOMAIN,
    MAX_ADDITIONAL_PRODUCERS,
    TARIFF_MODES,
    WALLBOX_TYPE_E3DC,
    WALLBOX_TYPE_GENERIC,
    as_entity_list,
    sync_wallbox_energy_options,
)
from .control_engine import WALLBOX_MODES
from .grid_outage import MAX_NOTIFY_TARGETS, NOTIFY_DOMAIN, NOTIFY_TARGET
from .coordinator_helpers import refresh_tariff_runtime

WS_PANEL_OPTIONS = f"{DOMAIN}/panel_options"
WS_PANEL_OPTIONS_SET = f"{DOMAIN}/panel_options/set"

_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$")
_SLOT_CLASS = ("high", "low", "normal")

# kind, then bounds or choices. "entity!" cannot be cleared.
_Spec = tuple


def _n(low: float, high: float) -> _Spec:
    return ("number", low, high)


def _entity(required: bool = False) -> _Spec:
    return ("entity", required)


def _entities(max_n: int | None = None) -> _Spec:
    return ("entities", max_n)


_SPECS: dict[str, _Spec] = {
    # Sources
    "soc_sensor": _entity(True),
    "pv_power_sensor": _entity(True),
    "additional_generation_sensor": _entities(MAX_ADDITIONAL_PRODUCERS),
    "additional_energy_total_sensor": _entities(MAX_ADDITIONAL_PRODUCERS),
    "house_power_sensor": _entity(True),
    "grid_power_sensor": _entity(True),
    "grid_power_invert": ("bool",),
    "battery_power_sensor": _entity(True),
    "battery_charged_today_sensor": _entity(),
    "battery_discharged_today_sensor": _entity(),
    "pv_production_today_sensor": _entity(),
    "house_consumption_today_sensor": _entity(),
    # Plant
    "inverter_power": _n(1000, 30000),
    "max_charge_power": _n(500, 15000),
    "min_charge_power": _n(50, 5000),
    "installed_kwp": _n(0.5, 100),
    "feed_in_limit_percent": _n(0, 100),
    "battery_capacity_kwh": _n(1, 100),
    "update_interval": _n(10, 120),
    "advanced_corridor": ("bool",),
    "lower_corridor": _n(0, 5000),
    "upper_corridor": _n(0, 15000),
    "soc_hysteresis_percent": _n(0, 10),
    "reserve_release_margin": _n(1, 10),
    "charge_ramp_w_per_cycle": _n(0, 2000),
    # Season and reserve
    "charge_threshold": _n(0, 50),
    "charge_target": _n(50, 100),
    "winter_minimum_hour": _n(6, 18),
    "summer_maximum_hour": _n(8, 20),
    "summer_charge_end": _n(12, 23),
    "seasonal_reserve_enabled": ("bool",),
    "reserve_winter_percent": _n(0, 80),
    "reserve_equinox_percent": _n(0, 50),
    "seasonal_grid_charge_enabled": ("bool",),
    "adaptive_reserve_enabled": ("bool",),
    "adaptive_reserve_lookback_days": _n(1, 60),
    "adaptive_reserve_min_days": _n(1, 30),
    "adaptive_reserve_safety_factor": _n(1.0, 3.0),
    "adaptive_reserve_max_soc": _n(5, 90),
    "storm_warning_sensor": _entity(),
    "storm_warning_advance_sensor": _entity(),
    "storm_reserve_enabled": ("bool",),
    "storm_reserve_soc": _n(10, 90),
    "storm_grid_charge_enabled": ("bool",),
    "storm_min_level": _n(1, 4),
    "storm_lead_hours": _n(0, 24),
    "outage_loads_enabled": ("bool",),
    "outage_loads_delay_min": _n(1, 120),
    # High tariff
    "ht_enabled": ("bool",),
    "ht_on": _n(0, 23),
    "ht_off": _n(0, 23),
    "ht_min": _n(0, 100),
    "ht_sockel": _n(0, 100),
    "ht_sat": ("bool",),
    "ht_sun": ("bool",),
    # Tariff and price plan
    "tariff_mode": ("select", tuple(TARIFF_MODES)),
    "fixed_buy_price": _n(0, 1),
    "feed_in_price": _n(0, 1),
    "battery_capex_eur": _n(0, 50000),
    "battery_total_cycles": _n(500, 20000),
    "dynamic_tariff_enabled": ("bool",),
    "price_sensor": _entity(),
    "energyforecast_token": ("text", 128),
    "energyforecast_market_zone": (
        "select",
        ("DE-LU", "AT", "FR", "NL", "BE", "PL", "DK1", "DK2", "CH", "CZ", "HU", "SI"),
    ),
    "modul3_enabled": ("bool",),
    "modul3_add_to_curve": ("bool",),
    "modul3_vat": ("select", ("off", "de", "custom")),
    "modul3_vat_percent": _n(0, 100),
    "modul3_zones": ("modul3_zones",),
    "modul3_quarters": ("modul3_quarters",),
    "modul3_tariff_slots": ("bool",),
    "modul3_slots_migrated": ("bool",),
    "cheap_threshold": _n(0, 1),
    "max_grid_charge_kwh": _n(0, 150),
    "low_slot_grid_charge_enabled": ("bool",),
    "low_slot_target_soc": _n(0, 100),
    "low_slot_forecast_based": ("bool",),
    "low_slot_hold_discharge": ("bool",),
    "low_slot_grid_charge_jit": ("bool",),
    "low_slot_grid_charge_even": ("bool",),
    "price_plan_enabled": ("bool",),
    "price_plan_active": ("bool",),
    "price_plan_max_soc": _n(10, 100),
    "price_plan_min_spread": _n(0, 0.5),
    "price_plan_efficiency": _n(0.5, 1),
    "price_plan_safety_factor": _n(1, 2),
    "tariff_slots": ("slots",),
    # Wallbox, EVCC, heat pump
    "wallbox_enabled": ("bool",),
    "wallbox_type": ("select", (WALLBOX_TYPE_E3DC, WALLBOX_TYPE_GENERIC)),
    "wallbox_power_sensor": _entity(),
    "wallbox_energy_sensor": _entity(),
    "wallbox_soc_sensor": _entity(),
    "wallbox_range_sensor": _entity(),
    "wallbox_car_capacity_sensor": _entity(),
    "wallbox_car_extra_sensors": _entities(4),
    "wallbox_car_style": ("select", ("hatch", "compact", "sedan", "fastback", "suv", "sport")),
    "wallbox_plug_entity": _entity(),
    "wallbox_included_in_house": ("bool",),
    "wallbox_min_current": _n(6, 32),
    "wallbox_max_current": _n(6, 32),
    "wallbox_phases": ("select", ("1", "3")),
    "wallbox_phases_entity": _entity(),
    "wallbox_min_surplus": _n(0, 10000),
    "wallbox_mode": ("select", tuple(WALLBOX_MODES)),
    "wallbox_max_price": _n(0, 1),
    "wallbox_battery_to_car": ("bool",),
    "wallbox_mode_reset": ("bool",),
    "wallbox_current_entity": _entity(),
    "wallbox_service_on": ("action",),
    "wallbox_service_off": ("action",),
    "evcc_enabled": ("bool",),
    "evcc_charging_entity": _entity(),
    "evcc_mode_entity": _entity(),
    "evcc_now_value": ("text",),
    "evcc_discharge_limit_w": _n(0, 15000),
    "evcc_house_limit_enabled": ("bool",),
    "evcc_grid_charge_enabled": ("bool",),
    "hp_enabled": ("bool",),
    "hp_switch_entity": _entity(),
    "hp_service_on": ("action",),
    "hp_service_off": ("action",),
    "hp_min_surplus": _n(0, 10000),
    "hp_subtract_battery": ("bool",),
    "hp_off_surplus": _n(-5000, 10000),
    "hp_surplus_delay_minutes": _n(0, 60),
    "hp_shadow": ("bool",),
    "hp_max_price": _n(0, 1),
    "hp_time_start": ("time",),
    "hp_time_end": ("time",),
    "hp_min_run_minutes": _n(0, 120),
    "hp_min_pause_minutes": _n(0, 120),
    "watchdog_timeout": _n(0, 60),
    # Push bei Netzausfall: notify-Dienste (Companion-Apps), leer = aus.
    "outage_notify_targets": ("notify_targets",),
    # Forecast and charge shape
    "pv_forecast_enabled": ("bool",),
    "pv_bias_correction_enabled": ("bool",),
    "pv_forecast_sensor": _entity(),
    "tomorrow_pv_sensor": _entity(),
    "pv_forecast_sensor_day2": _entity(),
    "pv_forecast_sensor_day3": _entity(),
    "pv_forecast_threshold_kwh": _n(0, 100),
    "pv_forecast_safety_factor": _n(1, 3),
    "delay_min_soc": _n(0, 80),
    "spreading_enabled": ("bool",),
    "spreading_target_soc": _n(50, 100),
    "forward_looking_enabled": ("bool",),
    "forward_looking_max_soc": _n(60, 100),
    "low_yield_priority_enabled": ("bool",),
    "pv_forecast_today_sensor": _entity(),
    "low_yield_threshold": _n(0.1, 1),
    "low_yield_reference_kwh": _n(0, 500),
    "low_yield_reference_kwh_per_kwp": _n(1, 10),
    "morning_cap_enabled": ("bool",),
    "morning_cap_soc": _n(10, 80),
    "morning_cap_until_h": _n(0, 14),
    "gentle_charge_enabled": ("bool",),
    "gentle_charge_factor": _n(0.05, 1),
    "auto_mode_enabled": ("bool",),
    "auto_mode_objective": ("select", tuple(AUTO_MODE_OBJECTIVES)),
    # Sizing advisor
    "sizing_pv_energy_sensor": _entities(),
    "sizing_house_energy_sensor": _entity(),
    "sizing_house_from_balance": ("bool",),
    "sizing_grid_import_energy_sensor": _entity(),
    "sizing_grid_export_energy_sensor": _entity(),
    "sizing_battery_charge_energy_sensor": _entity(),
    "sizing_battery_discharge_energy_sensor": _entity(),
    "sizing_wallbox_energy_sensor": _entity(),
    "sizing_heat_pump_energy_sensor": _entity(),
    "sizing_analysis_days": _n(30, 730),
    "sizing_electricity_price_eur_kwh": _n(0.05, 2),
    "sizing_feed_in_price_eur_kwh": _n(0, 1),
    "sizing_battery_price_eur_kwh": _n(100, 5000),
    "sizing_pv_price_eur_per_kwp": _n(200, 5000),
    "sizing_inverter_upgrade_price_eur": _n(0, 20000),
    "sizing_round_trip_efficiency": _n(0.5, 1),
    "sizing_max_battery_sweep_kwh": _n(5, 200),
    "sizing_battery_step_kwh": _n(0.5, 10),
    "sizing_max_pv_expansion_kwp": _n(0, 200),
    "sizing_pv_step_kwp": _n(0.5, 10),
    # Display only. Stored on the entry so every browser shows the same flow.
    "flow_consumers": ("consumers",),
    # KI-Bericht: Zustimmung und KI-Aufgabe (leer = Standard von Home Assistant).
    "ai_report_enabled": ("bool",),
    "ai_report_entity": _entity(),
    # Sidebar label for the cockpit panel (empty = default "E3DC Maestro Cockpit").
    "sidebar_title": ("text", 40),
}

# Display-only: cockpit reads these from entry options; no coordinator reload.
_DISPLAY_OPTIONS = frozenset({
    "flow_consumers",
    "wallbox_soc_sensor",
    "wallbox_range_sensor",
    "wallbox_car_capacity_sensor",
    "wallbox_car_extra_sensors",
    "wallbox_car_style",
    "wallbox_plug_entity",
    "sidebar_title",
    "ai_report_enabled",
    "ai_report_entity",
})
# Not on MaestroParams; coordinator reads them from entry.options each cycle.
# Must not trigger a full integration reload (that breaks the cockpit WS).
_SOFT_OPTIONS = frozenset({
    "price_sensor",
    "energyforecast_token",
    "energyforecast_market_zone",
    "modul3_enabled",
    "modul3_add_to_curve",
    "modul3_vat",
    "modul3_vat_percent",
    "modul3_zones",
    "modul3_quarters",
    "modul3_tariff_slots",
    "modul3_slots_migrated",
    "tariff_slots",
    "pv_forecast_sensor",
    "pv_forecast_today_sensor",
    "tomorrow_pv_sensor",
    "pv_forecast_sensor_day2",
    "pv_forecast_sensor_day3",
    "storm_warning_sensor",
    "storm_warning_advance_sensor",
    "outage_notify_targets",
})
_CONSUMER_ICONS = frozenset({"wallbox", "heater", "climate", "heatpump", "meter"})
_CONSUMER_ENTITY = re.compile(r"wallbox|evcc|easee|go-?e", re.IGNORECASE)


class PanelOptionsError(Exception):
    """One or more option values failed validation. ``errors`` maps key to reason."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(f"{key}: {reason}" for key, reason in errors.items()))
        self.errors = errors


def entity_known(hass: HomeAssistant, entity_id: str) -> bool:
    """True when the entity is in the state machine or the entity registry."""
    if hass.states.get(entity_id) is not None:
        return True
    try:
        registry = er.async_get(hass)
    except Exception:  # noqa: BLE001 — registry is optional in unit tests
        return False
    get = getattr(registry, "async_get", None)
    if not callable(get):
        return False
    try:
        found = get(entity_id)
    except Exception:  # noqa: BLE001
        return False
    return found is not None and not isinstance(found, type)


def _number(value: Any, low: float, high: float) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "number"
    if not low <= float(value) <= high:
        return "range"
    return None


def _entity_id(value: Any, known) -> str | None:
    if not isinstance(value, str) or not value:
        return "entity"
    return None if known(value) else "unknown_entity"


def _slot(value: Any) -> str | None:
    if not isinstance(value, dict):
        return "slot"
    days = value.get("weekdays")
    if not isinstance(days, list) or not days or not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
        return "weekdays"
    if _number(value.get("start_h"), 0, 24) or _number(value.get("end_h"), 0, 24):
        return "hours"
    if value.get("class_") not in _SLOT_CLASS:
        return "class"
    reserve = value.get("min_reserve_soc")
    if reserve is not None and _number(reserve, 0, 100):
        return "reserve"
    return None


def _flow_consumers(value: Any, known) -> tuple[list[dict[str, str]] | None, str | None]:
    """Clean the live-flow consumer list. Empty is valid."""
    if not isinstance(value, list) or len(value) > 6:
        return None, "consumers"
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            return None, "consumers"
        entity_id = item.get("entityId")
        mode = item.get("mode")
        if not isinstance(entity_id, str) or not entity_id.startswith("sensor."):
            return None, "consumers"
        if entity_id in seen:
            continue
        if mode not in ("included", "separate"):
            return None, "consumers"
        if not known(entity_id):
            return None, "unknown_entity"
        name = item.get("name")
        name = name.strip()[:40] if isinstance(name, str) and name.strip() else entity_id
        icon = item.get("icon")
        if icon not in _CONSUMER_ICONS:
            icon = "wallbox" if _CONSUMER_ENTITY.search(entity_id) else "meter"
        row_id = item.get("id")
        row_id = row_id[:64] if isinstance(row_id, str) and row_id else entity_id
        cleaned.append({"id": row_id, "entityId": entity_id, "name": name, "mode": mode, "icon": icon})
        seen.add(entity_id)
    return cleaned, None


def _notify_targets(hass: HomeAssistant, value: Any) -> tuple[list[str] | None, str | None]:
    """Clean the push target list. Every name must be an existing notify service."""
    if not isinstance(value, list) or len(value) > MAX_NOTIFY_TARGETS:
        return None, "notify_targets"
    cleaned: list[str] = []
    for item in value:
        if not isinstance(item, str) or not NOTIFY_TARGET.match(item):
            return None, "notify_targets"
        if not hass.services.has_service(NOTIFY_DOMAIN, item):
            return None, "unknown_service"
        if item not in cleaned:
            cleaned.append(item)
    return cleaned, None


def _check(spec: _Spec, value: Any, known) -> str | None:
    kind = spec[0]
    if kind == "number":
        return _number(value, spec[1], spec[2])
    if kind == "bool":
        return None if isinstance(value, bool) else "bool"
    if kind == "select":
        return None if value in spec[1] else "choice"
    if kind == "entity":
        return _entity_id(value, known)
    if kind == "entities":
        if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
            return "entities"
        max_n = spec[1] if len(spec) > 1 else None
        if max_n is not None and len(value) > max_n:
            return "entities"
        missing = [item for item in value if not known(item)]
        return "unknown_entity" if missing else None
    if kind == "time":
        return None if isinstance(value, str) and _TIME.match(value) else "time"
    if kind == "text":
        max_len = int(spec[1]) if len(spec) > 1 else 64
        return None if isinstance(value, str) and len(value) <= max_len else "text"
    if kind == "action":
        return None if isinstance(value, dict) else "action"
    if kind == "slots":
        if not isinstance(value, list):
            return "slots"
        for slot in value:
            reason = _slot(slot)
            if reason:
                return reason
        return None
    if kind == "modul3_zones":
        # Validated in validate_panel_options (needs cleaned payload).
        return None
    if kind == "modul3_quarters":
        # Validated in validate_panel_options (needs cleaned payload).
        return None
    return "type"


def validate_panel_options(hass: HomeAssistant, values: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Return cleaned values and a map of key to error code."""
    if not isinstance(values, dict) or not values:
        return {}, {"values": "empty"}
    cleaned: dict[str, Any] = {}
    errors: dict[str, str] = {}
    known = lambda entity_id: entity_known(hass, entity_id)  # noqa: E731
    for key, value in values.items():
        spec = _SPECS.get(key)
        if spec is None:
            errors[key] = "unknown"
            continue
        if value is None:
            if key == CONF_EVCC_NOW_VALUE:
                cleaned[key] = DEFAULT_EVCC_NOW_VALUE
                continue
            clearable = spec[0] in {
                "entity", "entities", "action", "text", "slots",
                "modul3_zones", "modul3_quarters", "notify_targets",
            }
            if not clearable or (spec[0] == "entity" and spec[1]):
                errors[key] = "required"
            else:
                cleaned[key] = None
            continue
        if spec[0] == "text" and isinstance(value, str):
            value = value.strip()
            if not value:
                if key == CONF_EVCC_NOW_VALUE:
                    cleaned[key] = DEFAULT_EVCC_NOW_VALUE
                else:
                    cleaned[key] = None
                continue
        if spec[0] == "consumers":
            parsed, reason = _flow_consumers(value, known)
            if reason:
                errors[key] = reason
            else:
                cleaned[key] = parsed
            continue
        if spec[0] == "notify_targets":
            parsed, reason = _notify_targets(hass, value)
            if reason:
                errors[key] = reason
            else:
                # An empty list means "no push": drop the option.
                cleaned[key] = parsed or None
            continue
        if spec[0] == "modul3_zones":
            from .modul3 import clean_modul3_zones

            parsed, reason = clean_modul3_zones(value)
            if reason:
                errors[key] = reason
            else:
                cleaned[key] = parsed
            continue
        if spec[0] == "modul3_quarters":
            from .modul3 import clean_modul3_quarters

            parsed, reason = clean_modul3_quarters(value)
            if reason:
                errors[key] = reason
            else:
                cleaned[key] = parsed
            continue
        if spec[0] == "entities":
            if isinstance(value, str):
                value = as_entity_list(value)
            elif isinstance(value, list):
                value = as_entity_list(value)
            else:
                errors[key] = "entities"
                continue
            # Empty producer lists stay as [] (explicit clear; do not re-seed).
            if not value and key in {
                "additional_generation_sensor",
                "additional_energy_total_sensor",
            }:
                cleaned[key] = []
                continue
        reason = _check(spec, value, known)
        if reason:
            errors[key] = reason
        else:
            cleaned[key] = value

    entry = _loaded_entry(hass)
    merged = {**(entry.options if entry is not None else {}), **cleaned}
    if (
        CONF_LOWER_CORRIDOR not in errors
        and CONF_UPPER_CORRIDOR not in errors
        and (low := merged.get(CONF_LOWER_CORRIDOR)) is not None
        and (high := merged.get(CONF_UPPER_CORRIDOR)) is not None
        and low > high
    ):
        errors[CONF_LOWER_CORRIDOR] = "order"
    if (
        CONF_WALLBOX_MIN_CURRENT not in errors
        and CONF_WALLBOX_MAX_CURRENT not in errors
        and (min_a := merged.get(CONF_WALLBOX_MIN_CURRENT)) is not None
        and (max_a := merged.get(CONF_WALLBOX_MAX_CURRENT)) is not None
        and min_a > max_a
    ):
        errors[CONF_WALLBOX_MIN_CURRENT] = "order"

    return cleaned, errors


def option_errors(hass: HomeAssistant, values: dict[str, Any]) -> dict[str, str]:
    """Range and type errors for the keys this module knows. Other keys are left out."""
    return validate_panel_options(hass, {k: v for k, v in values.items() if k in _SPECS})[1]


def _loaded_entry(hass: HomeAssistant):
    entries = hass.config_entries.async_entries(DOMAIN)
    return next((entry for entry in entries if entry.state == ConfigEntryState.LOADED), None)


def _store_options(hass: HomeAssistant, entry: Any, coordinator: Any, values: dict[str, Any], *, reload: bool) -> None:
    """Write options. Display settings skip the integration reload."""
    new_options = dict(entry.options)
    for key, value in values.items():
        if value is None:
            new_options.pop(key, None)
        else:
            new_options[key] = value
    if coordinator is not None:
        coordinator._skip_reload = not reload
    try:
        hass.config_entries.async_update_entry(entry, options=new_options)
    finally:
        if coordinator is not None and not reload:
            coordinator._skip_reload = False


def apply_panel_options(hass: HomeAssistant, values: dict[str, Any]) -> dict[str, Any]:
    """Validate and store a partial options update for the loaded Maestro entry."""
    cleaned, errors = validate_panel_options(hass, values)
    if errors:
        raise PanelOptionsError(errors)
    entry = _loaded_entry(hass)
    if entry is None:
        raise PanelOptionsError({"entry": "not_loaded"})
    # Keep Loads energy sensor and Sizing/Energy-dashboard sensor in lockstep.
    if CONF_WALLBOX_ENERGY_SENSOR in cleaned or CONF_SIZING_WALLBOX_ENERGY_SENSOR in cleaned:
        merged = dict(entry.options)
        for key, value in cleaned.items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        # Clearing either key clears both.
        if cleaned.get(CONF_WALLBOX_ENERGY_SENSOR) is None and CONF_WALLBOX_ENERGY_SENSOR in cleaned:
            merged.pop(CONF_WALLBOX_ENERGY_SENSOR, None)
            merged.pop(CONF_SIZING_WALLBOX_ENERGY_SENSOR, None)
            cleaned[CONF_SIZING_WALLBOX_ENERGY_SENSOR] = None
        elif cleaned.get(CONF_SIZING_WALLBOX_ENERGY_SENSOR) is None and CONF_SIZING_WALLBOX_ENERGY_SENSOR in cleaned:
            merged.pop(CONF_WALLBOX_ENERGY_SENSOR, None)
            merged.pop(CONF_SIZING_WALLBOX_ENERGY_SENSOR, None)
            cleaned[CONF_WALLBOX_ENERGY_SENSOR] = None
        else:
            synced = sync_wallbox_energy_options(merged)
            cleaned[CONF_WALLBOX_ENERGY_SENSOR] = synced.get(CONF_WALLBOX_ENERGY_SENSOR)
            cleaned[CONF_SIZING_WALLBOX_ENERGY_SENSOR] = synced.get(CONF_SIZING_WALLBOX_ENERGY_SENSOR)
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    display = {key: value for key, value in cleaned.items() if key in _DISPLAY_OPTIONS}
    soft = {key: value for key, value in cleaned.items() if key in _SOFT_OPTIONS}
    live = {
        key: value
        for key, value in cleaned.items()
        if key not in _DISPLAY_OPTIONS and key not in _SOFT_OPTIONS
    }
    if display:
        _store_options(hass, entry, coordinator, display, reload=False)
    if soft:
        # Drop legacy Modul-3 VAT bool once the new select is written.
        if any(key.startswith("modul3_") for key in soft):
            soft = {**soft, "modul3_apply_vat": None}
        _store_options(hass, entry, coordinator, soft, reload=False)
        if coordinator is not None and any(key.startswith(("pv_forecast", "tomorrow_pv")) for key in soft):
            coordinator._forecast_fingerprint = None
            # The weak-day latch only moves down within a day; a new
            # day-forecast sensor must be able to set it fresh.
            if "pv_forecast_today_sensor" in soft:
                coordinator._low_yield_latch_date = None
        # Slot list and Modul 3 (live slots, quarters) feed the schedule the
        # engine uses this tick; a stale copy would keep charging in old
        # windows. The optimizer override is a separate params copy.
        if coordinator is not None and (
            "tariff_slots" in soft or any(key.startswith("modul3_") for key in soft)
        ):
            options = dict(entry.options)
            for key, value in soft.items():
                if value is None:
                    options.pop(key, None)
                else:
                    options[key] = value
            for params in (
                getattr(coordinator, "_params", None),
                getattr(coordinator, "_auto_params", None),
            ):
                if params is not None:
                    refresh_tariff_runtime(params, options)
    if not live:
        return {
            "entry_id": entry.entry_id,
            "reloaded": False,
            "sidebar_title_changed": "sidebar_title" in display,
        }
    cleaned = live
    needs_reload = coordinator is None or any(
        not hasattr(getattr(coordinator, "_params", None), key) for key in cleaned
    )
    if needs_reload:
        new_options = dict(entry.options)
        for key, value in cleaned.items():
            if value is None:
                new_options.pop(key, None)
            else:
                new_options[key] = value
        if coordinator is not None:
            coordinator._skip_reload = False
        hass.config_entries.async_update_entry(entry, options=new_options)
        return {
            "entry_id": entry.entry_id,
            "reloaded": True,
            "sidebar_title_changed": "sidebar_title" in display,
        }
    for key, value in cleaned.items():
        coordinator.update_param(key, value)
    return {
        "entry_id": entry.entry_id,
        "reloaded": False,
        "sidebar_title_changed": "sidebar_title" in display,
    }


def panel_options_payload(hass: HomeAssistant, *, admin: bool = True) -> dict[str, Any]:
    """Current options of the loaded entry. Unknown to non-setup users as an empty payload."""
    entry = _loaded_entry(hass)
    if entry is None:
        return {"entry_id": None, "options": {}, "modul3": None}
    from homeassistant.util import dt as dt_util

    from .modul3 import (
        modul3_runtime_status,
        normalize_modul3_vat_options,
        parse_modul3_profile,
    )

    options = normalize_modul3_vat_options(dict(entry.options))
    if not admin:
        from .support_dump import redact_options

        options = redact_options(options)
    return {
        "entry_id": entry.entry_id,
        "options": options,
        "modul3": modul3_runtime_status(parse_modul3_profile(options), dt_util.now()),
    }


def _admin(connection: Any) -> bool:
    user = getattr(connection, "user", None)
    return bool(user and getattr(user, "is_admin", False))


def ws_panel_options(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], panel_options_payload(hass, admin=_admin(connection)))


def ws_panel_options_set(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    if not _admin(connection):
        connection.send_error(msg["id"], "unauthorized", "admin required")
        return
    try:
        result = apply_panel_options(hass, msg.get("values") or {})
    except PanelOptionsError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    if result.get("sidebar_title_changed"):
        from .panel import async_register_panel

        hass.async_create_task(async_register_panel(hass))
    connection.send_result(msg["id"], result)
