"""Constants for E3DC Maestro."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DOMAIN = "e3dc_maestro"
NAME = "E3DC Maestro"


def _load_manifest_version() -> str:
    """Read version from manifest.json (single source of truth)."""
    manifest_path = Path(__file__).with_name("manifest.json")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "0.0.0"
    return str(data.get("version", "0.0.0"))


VERSION = _load_manifest_version()

# Integration expects e3dc_rscp to be configured
E3DC_RSCP_DOMAIN = "e3dc_rscp"
# hacs-e3dc config entry flag for the farming controller (aggregated farm).
RSCP_CONF_FARMCONTROLLER = "farmcontroller"


def farm_controller_entry_ids(hass: Any) -> frozenset[str]:
    """Return e3dc_rscp config entry ids that are farm controllers."""
    return frozenset(
        entry.entry_id
        for entry in hass.config_entries.async_entries(E3DC_RSCP_DOMAIN)
        if (getattr(entry, "data", None) or {}).get(RSCP_CONF_FARMCONTROLLER)
    )

# Services provided by e3dc_rscp that we call
SERVICE_SET_POWER_LIMITS = "set_power_limits"
SERVICE_CLEAR_POWER_LIMITS = "clear_power_limits"
SERVICE_SET_POWER_MODE = "set_power_mode"
SERVICE_MANUAL_CHARGE = "manual_charge"
SERVICE_SET_WALLBOX_CURRENT = "set_wallbox_max_charge_current"

# Power modes
POWER_MODE_NORMAL = "normal"
POWER_MODE_IDLE = "idle"
POWER_MODE_CHARGE = "charge"
POWER_MODE_CHARGE_FROM_GRID = "charge from grid"
POWER_MODE_DISCHARGE = "discharge"

# Config entry keys – source entities (Step 1)
CONF_SOC_SENSOR = "soc_sensor"
CONF_PV_POWER_SENSOR = "pv_power_sensor"
CONF_ADDITIONAL_GENERATION_SENSOR = "additional_generation_sensor"
CONF_HOUSE_POWER_SENSOR = "house_power_sensor"
CONF_GRID_POWER_SENSOR = "grid_power_sensor"          # positive = feed-in
CONF_GRID_POWER_INVERT = "grid_power_invert"          # bool: True = invert sign (sensor liefert positiv = Bezug)
CONF_BATTERY_POWER_SENSOR = "battery_power_sensor"    # positive = charging
CONF_BATTERY_CHARGED_TODAY_SENSOR = "battery_charged_today_sensor"        # kWh, optional native daily counter
CONF_BATTERY_DISCHARGED_TODAY_SENSOR = "battery_discharged_today_sensor"  # kWh, optional native daily counter
CONF_PV_PRODUCTION_TODAY_SENSOR = "pv_production_today_sensor"            # kWh, optional RSCP _solar_production_today
CONF_HOUSE_CONSUMPTION_TODAY_SENSOR = "house_consumption_today_sensor"    # kWh, optional RSCP _house_consumption_today
CONF_ADDITIONAL_ENERGY_TOTAL_SENSOR = "additional_energy_total_sensor"    # kWh lifetime, optional RSCP _additional_total
# Additional producers: list of entity_ids (legacy single string still accepted).
MAX_ADDITIONAL_PRODUCERS = 8
# RSCP entity-id suffixes for native day counters (prefix is device-specific).
RSCP_SUFFIX_SOLAR_PRODUCTION_TODAY = "_solar_production_today"
RSCP_SUFFIX_HOUSE_CONSUMPTION_TODAY = "_house_consumption_today"
RSCP_SUFFIX_ADDITIONAL_TOTAL = "_additional_total"
RSCP_SUFFIX_ADDITIONAL_PRODUCTION = "_additional_production"

# Every entity_id suffix above and in config_flow maps to a hacs-e3dc
# translation_key. The key is language and rename proof, so it wins over the
# suffix; the suffix stays as fallback for entries without a translation_key.
RSCP_TRANSLATION_BY_SUFFIX: dict[str, str] = {
    "_state_of_charge": "soc",
    "_solar_production": "solar-production",
    "_house_consumption": "house-consumption",
    "_transfer_to_from_grid": "grid-netchange",
    "_battery_net_change": "battery-netchange",
    "_battery_charge_today": "db-day-battery-charge",
    "_battery_discharge_today": "db-day-battery-discharge",
    RSCP_SUFFIX_SOLAR_PRODUCTION_TODAY: "db-day-solar-production",
    RSCP_SUFFIX_HOUSE_CONSUMPTION_TODAY: "db-day-house-consumption",
    "_wallbox_consumption": "wallbox-consumption",
    RSCP_SUFFIX_ADDITIONAL_PRODUCTION: "additional-production",
    RSCP_SUFFIX_ADDITIONAL_TOTAL: r"additional-\d+-total",
    "_installed_peak_power": "system-battery-installed-peak",
    "_maximum_ac_power": "system-ac-maxpower",
    "_system_maximum_charge": "system-battery-charge-max",
    "_system_maximum_discharge": "system-battery-discharge-max",
    "_derate_feed_above": "system-derate-percent",
    "_installed_battery_capacity": "system-battery-installed-capacity",
}


def rscp_select(rows: Any, suffix: str) -> list[str]:
    """Pick entity_ids for a RSCP suffix from ``(entity_id, translation_key)`` rows.

    Rows matching the translation_key come first; only without such a row does
    the entity_id suffix decide. Row order is kept.
    """
    rows = list(rows)
    pattern = RSCP_TRANSLATION_BY_SUFFIX.get(suffix)
    if pattern:
        by_key = [
            eid for eid, key in rows if key and re.fullmatch(pattern, key)
        ]
        if by_key:
            return by_key
    return [eid for eid, _ in rows if eid.endswith(suffix)]


def as_entity_list(value: Any, *, max_items: int | None = None) -> list[str]:
    """Normalize a config value to a deduplicated list of entity_ids."""
    if isinstance(value, str):
        items = [value] if value else []
    elif isinstance(value, (list, tuple)):
        items = []
        seen: set[str] = set()
        for item in value:
            if isinstance(item, str) and item and item not in seen:
                items.append(item)
                seen.add(item)
    else:
        items = []
    if max_items is not None:
        return items[:max_items]
    return items

# Config entry keys – system (Step 2)
CONF_INVERTER_POWER = "inverter_power"                # W, e.g. 12000
CONF_MAX_CHARGE_POWER = "max_charge_power"            # W, e.g. 3000
CONF_FEED_IN_LIMIT_PERCENT = "feed_in_limit_percent"  # % of installed kWp
CONF_INSTALLED_KWP = "installed_kwp"                  # kWp, e.g. 10.0
CONF_MIN_CHARGE_POWER = "min_charge_power"            # W, e.g. 300
CONF_UPDATE_INTERVAL = "update_interval"              # seconds, default 30
CONF_REGELUNG_AKTIV = "regelung_aktiv"                # Hauptschalter, bleibt über Neustart
CONF_REGELUNG_PAUSE_UNTIL = "regelung_pause_until"    # Unix-Zeit, danach geht der Schalter wieder an
PAUSE_HOURS = (1, 3, 6, 12, 24)

# Config entry keys – season / corridor (Step 3)
CONF_CHARGE_THRESHOLD = "charge_threshold"            # % SoC, e.g. 15
CONF_CHARGE_TARGET = "charge_target"                  # % SoC, e.g. 85
CONF_WINTER_MINIMUM_HOUR = "winter_minimum_hour"      # hour of day, e.g. 11
CONF_SUMMER_MAXIMUM_HOUR = "summer_maximum_hour"      # hour of day, e.g. 14
CONF_SUMMER_CHARGE_END = "summer_charge_end"          # fractional hour, e.g. 18.5
CONF_ADVANCED_CORRIDOR = "advanced_corridor"          # bool, show advanced params
CONF_LOWER_CORRIDOR = "lower_corridor"                # W
CONF_UPPER_CORRIDOR = "upper_corridor"                # W
CONF_FAST_CHARGE_FLOOR_ENABLED = "fast_charge_floor_enabled"  # bool
CONF_FAST_CHARGE_FLOOR_SOC = "fast_charge_floor_soc"          # % SoC – Schnelllade-Boden
CONF_CHARGE_RAMP_DISABLED = "charge_ramp_disabled"            # bool – Rampe aus

# Config entry keys – HT/NT peak protection (Step 4)
CONF_HT_ENABLED = "ht_enabled"
CONF_HT_ON = "ht_on"                                  # hour local time (HA tz), e.g. 6
CONF_HT_OFF = "ht_off"                                # hour local time (HA tz), e.g. 21
CONF_HT_MIN = "ht_min"                                # % SoC at winter solstice
CONF_HT_SOCKEL = "ht_sockel"                          # % SoC at equinox
CONF_HT_SAT = "ht_sat"                                # bool
CONF_HT_SUN = "ht_sun"                                # bool

# Config entry keys – dynamic tariffs (Step 5)
CONF_DYNAMIC_TARIFF_ENABLED = "dynamic_tariff_enabled"
CONF_PRICE_SENSOR = "price_sensor"                    # entity_id
# Optional: Energyforecast.de verlängert die Preiskurve hinter Tibber/aWATTar.
CONF_ENERGYFORECAST_TOKEN = "energyforecast_token"    # API-Token, leer = aus
CONF_ENERGYFORECAST_MARKET_ZONE = "energyforecast_market_zone"  # z. B. DE-LU
# §14a Modul 3 – zeitvariable Netzentgelte (NT/ST/HT), Schicht auf die Preiskurve.
CONF_MODUL3_ENABLED = "modul3_enabled"
CONF_MODUL3_ADD_TO_CURVE = "modul3_add_to_curve"      # False wenn Sensor schon All-in inkl. NE
CONF_MODUL3_VAT = "modul3_vat"                        # off|de|at|ch|custom
CONF_MODUL3_VAT_PERCENT = "modul3_vat_percent"        # % bei custom (0–100)
CONF_MODUL3_APPLY_VAT = "modul3_apply_vat"            # legacy bool → de/off
CONF_MODUL3_ZONES = "modul3_zones"                    # {nt|st|ht: {price_ct_kwh, windows}}
CONF_MODUL3_QUARTERS = "modul3_quarters"              # [1..4], mind. 2; fehlend = alle vier
CONF_MODUL3_TARIFF_SLOTS = "modul3_tariff_slots"      # bool: NT/HT live als Tarif-Slots
CONF_CHEAP_THRESHOLD = "cheap_threshold"              # €/kWh
CONF_MAX_GRID_CHARGE_KWH = "max_grid_charge_kwh"      # Sicherheitsgrenze pro Tag, 0 = keine
# Aktive Netzladung im low-Slot (NT-Fenster). Unabhängig vom tariff_mode:
# lädt AKTIV aus dem Netz bis zum Ziel-SoC.
CONF_LOW_SLOT_GRID_CHARGE_ENABLED = "low_slot_grid_charge_enabled"  # bool
CONF_LOW_SLOT_TARGET_SOC = "low_slot_target_soc"                    # % SoC-Ziel
# Prognosebasierte Netzlade-Menge: statt fixem Ziel-SoC wird nur so viel
# nachgeladen, wie bis zum nächsten günstigen Fenster nötig ist
# (low_slot_target_soc wirkt dann als Obergrenze).
CONF_LOW_SLOT_FORECAST_BASED = "low_slot_forecast_based"           # bool
CONF_LOW_SLOT_HOLD_DISCHARGE = "low_slot_hold_discharge"           # bool
# Just-in-Time: Netzladung erst gegen Ende des günstigen Fensters (Issue #33).
CONF_LOW_SLOT_GRID_CHARGE_JIT = "low_slot_grid_charge_jit"         # bool
# Ohne JIT: Netzladung gleichmäßig über das günstige Fenster verteilen.
CONF_LOW_SLOT_GRID_CHARGE_EVEN = "low_slot_grid_charge_even"       # bool

# Preisplan (dynamische Netzladung + Entlade-Sperre anhand der Preiskurve).
# Schattenmodus: berechnet/zeigt den Plan, steuert nichts.
CONF_PRICE_PLAN_ENABLED = "price_plan_enabled"                      # bool
CONF_PRICE_PLAN_ACTIVE = "price_plan_active"                        # bool – Plan steuert den Akku
CONF_PRICE_PLAN_MAX_SOC = "price_plan_max_soc"                      # % Obergrenze
CONF_PRICE_PLAN_MIN_SPREAD = "price_plan_min_spread"                # €/kWh
CONF_PRICE_PLAN_EFFICIENCY = "price_plan_efficiency"                # 0–1
CONF_PRICE_PLAN_SAFETY_FACTOR = "price_plan_safety_factor"          # Verbrauch ×

# Netzladung-Strategie: eine Auswahl statt der einzelnen Schalter oben.
# Gespeichert wird sie nur, um "automatisch" von "Experte" zu unterscheiden;
# die übrigen Stufen ergeben sich aus den Schaltern.
CONF_GRID_CHARGE_STRATEGY = "grid_charge_strategy"
GRID_CHARGE_OFF = "off"
GRID_CHARGE_SLOTS = "slots"              # HT/NT-Fenster aus den Tarif-Slots
GRID_CHARGE_THRESHOLD = "threshold"      # dynamischer Preis unter der Günstig-Schwelle
GRID_CHARGE_PLAN_AUTO = "dynamic_auto"   # Preisplan mit festen Werten
GRID_CHARGE_PLAN_EXPERT = "dynamic_expert"
GRID_CHARGE_STRATEGIES = [
    GRID_CHARGE_OFF,
    GRID_CHARGE_SLOTS,
    GRID_CHARGE_THRESHOLD,
    GRID_CHARGE_PLAN_AUTO,
    GRID_CHARGE_PLAN_EXPERT,
]

# Phase C: generic tariff slot list (replaces the single HT-window).
# Stored under entry options as a list of dicts:
#   {"weekdays": [0,1,2,3,4], "start_h": 5, "end_h": 21,
#    "class_": "high", "min_reserve_soc": 50}
CONF_TARIFF_SLOTS = "tariff_slots"

# Config entry keys – wallbox (Step 6)
CONF_WALLBOX_ENABLED = "wallbox_enabled"
CONF_WALLBOX_TYPE = "wallbox_type"                    # "e3dc" | "generic"
CONF_WALLBOX_SERVICE_ON = "wallbox_service_on"
CONF_WALLBOX_SERVICE_OFF = "wallbox_service_off"
CONF_WALLBOX_CURRENT_ENTITY = "wallbox_current_entity"  # number/input_number (A), nur generic
CONF_WALLBOX_MIN_CURRENT = "wallbox_min_current"      # A
CONF_WALLBOX_MAX_CURRENT = "wallbox_max_current"      # A
CONF_WALLBOX_PHASES = "wallbox_phases"                # 1 or 3
CONF_WALLBOX_PHASES_ENTITY = "wallbox_phases_entity"  # optional live phase count
CONF_WALLBOX_MIN_SURPLUS = "wallbox_min_surplus"      # W
# Wallbox-Netzschutz: oberstes Ziel = kein Netzbezug, während eine Wallbox lädt
# (z. B. openWB PV-Laden). Die Akku-Entladung bleibt voll freigegeben, damit
# Defizite aus dem Hausakku gedeckt werden – nicht aus dem Netz. Der Akku darf
# das Auto dabei mitversorgen; Netzbezug vermeiden hat Vorrang vor Akkuschutz.
CONF_WALLBOX_DISCHARGE_GUARD_ENABLED = "wallbox_discharge_guard_enabled"      # bool
CONF_WALLBOX_DISCHARGE_GUARD_THRESHOLD_W = "wallbox_discharge_guard_threshold_w"  # W

# Wallbox-Vorrang: Wartet ein angestecktes Auto auf Solarstrom, begrenzt Maestro
# die PV-Akkuladung so, dass der Überschuss zuerst bei der Wallbox ankommt.
CONF_WALLBOX_PRIORITY_ENABLED = "wallbox_priority_enabled"        # bool
CONF_WALLBOX_PRIORITY_MIN_SOC = "wallbox_priority_min_soc"        # %
CONF_WALLBOX_MODE = "wallbox_mode"                                # solar | solar_grid | now | off
CONF_WALLBOX_MAX_PRICE = "wallbox_max_price"                      # €/kWh in options; None in params
CONF_WALLBOX_BATTERY_TO_CAR = "wallbox_battery_to_car"            # bool
CONF_WALLBOX_MODE_RESET = "wallbox_mode_reset"                    # bool (options only)

# Wallbox power source (separater Verbrauchszähler)
# Trennt EV-Ladeverbrauch vom Hausverbrauch, damit Optimizer/EWMA/Forecast
# nicht durch Ladespitzen verfälscht werden.
CONF_WALLBOX_PROVIDER = "wallbox_provider"                  # none|e3dc|openwb|goe|custom (UI-Hinweis)
CONF_WALLBOX_POWER_SENSOR = "wallbox_power_sensor"          # entity_id, W
CONF_WALLBOX_ENERGY_SENSOR = "wallbox_energy_sensor"        # entity_id, kWh (Tag oder Gesamt)
CONF_WALLBOX_SOC_SENSOR = "wallbox_soc_sensor"              # entity_id, % Fahrzeug-SoC (Anzeige im Flow)
CONF_WALLBOX_PLUG_ENTITY = "wallbox_plug_entity"            # binary_sensor: Stecker angesteckt (Flow-Icon)
CONF_WALLBOX_INCLUDED_IN_HOUSE = "wallbox_included_in_house"  # bool: True = Hausverbrauchszähler enthält Wallbox bereits
# Riemann-Fallback: unveränderte Rohleistung länger als so viele Sekunden → 0 W für Energie.
WALLBOX_POWER_FREEZE_SECONDS = 900
# Nach einem fehlgeschlagenen Wallbox-Befehl erst so spät erneut versuchen.
WALLBOX_RETRY_SECONDS = 120
# Unter der Startschwelle erst nach so vielen Sekunden stoppen (Cloud-Flackern).
WALLBOX_STOP_HYSTERESIS_SECONDS = 120
# e3dc_rscp meldet "Laden abgebrochen" erst beim nächsten Poll: so lange nicht erneut toggeln.
WALLBOX_TOGGLE_COOLDOWN_SECONDS = 120

# Config entry keys – heat pump (Step 7)
CONF_HP_ENABLED = "hp_enabled"
CONF_HP_SWITCH_ENTITY = "hp_switch_entity"
CONF_HP_SERVICE_ON = "hp_service_on"
CONF_HP_SERVICE_OFF = "hp_service_off"
CONF_HP_MIN_SURPLUS = "hp_min_surplus"                # W
CONF_HP_MAX_PRICE = "hp_max_price"                    # €/kWh
CONF_HP_TIME_START = "hp_time_start"                  # HH:MM
CONF_HP_TIME_END = "hp_time_end"                      # HH:MM
CONF_HP_MIN_RUN_MINUTES = "hp_min_run_minutes"
CONF_HP_MIN_PAUSE_MINUTES = "hp_min_pause_minutes"
CONF_HP_SUBTRACT_BATTERY = "hp_subtract_battery"      # bool, Opt-in
CONF_HP_OFF_SURPLUS = "hp_off_surplus"                # W, Aus-Schwelle bei laufender WP
CONF_HP_SURPLUS_DELAY_MINUTES = "hp_surplus_delay_minutes"
CONF_HP_SHADOW = "hp_shadow"                          # bool, rechnet ohne zu schalten

# KI-Bericht: ab Werk aus, weil Monatswerte an den gewählten KI-Dienst gehen.
CONF_AI_REPORT_ENABLED = "ai_report_enabled"
CONF_AI_REPORT_ENTITY = "ai_report_entity"

# Config entry keys – PV forecast (charge delay)
CONF_PV_BIAS_CORRECTION_ENABLED = "pv_bias_correction_enabled"
CONF_PV_FORECAST_ENABLED = "pv_forecast_enabled"
CONF_PV_FORECAST_SENSOR = "pv_forecast_sensor"        # entity_id, value = remaining kWh today
CONF_PV_FORECAST_SENSOR_DAY2 = "pv_forecast_sensor_day2"  # optional: hourly forecast for tomorrow (Solcast: prognose_morgen)
CONF_PV_FORECAST_SENSOR_DAY3 = "pv_forecast_sensor_day3"  # optional, display only: hourly forecast for the day after tomorrow (Solcast: prognose_tag_3)
CONF_PV_FORECAST_THRESHOLD_KWH = "pv_forecast_threshold_kwh"  # min remaining kWh to delay
CONF_BATTERY_CAPACITY_KWH = "battery_capacity_kwh"    # usable capacity for sizing
CONF_PV_FORECAST_SAFETY_FACTOR = "pv_forecast_safety_factor"  # forecast_remaining >= required * factor
CONF_DELAY_MIN_SOC = "delay_min_soc"                  # % SoC; below this floor pv_delay/astro_wait must not block charging
# Attribut des Restprognose-Sensors mit der konservativen P10-Schätzung
# (Solcast: "estimate10"). Wird für das Spreading-Gate genutzt: nur wenn selbst
# die pessimistische Restprognose den Akku-Restbedarf deckt, wird gedrosselt.
PV_FORECAST_P10_ATTR = "estimate10"

# Config entry keys – Schwacher-PV-Tag (Akku-Priorität an bewölkten Tagen)
CONF_PV_FORECAST_TODAY_SENSOR = "pv_forecast_today_sensor"  # entity_id, value = Tagessumme heute (kWh)
CONF_LOW_YIELD_PRIORITY_ENABLED = "low_yield_priority_enabled"  # bool
CONF_LOW_YIELD_THRESHOLD = "low_yield_threshold"                # 0–1; ≤ Schwelle → schwacher Tag
CONF_LOW_YIELD_REFERENCE_KWH = "low_yield_reference_kwh"        # kWh, 0 = automatisch
CONF_LOW_YIELD_REFERENCE_KWH_PER_KWP = "low_yield_reference_kwh_per_kwp"  # kWh/kWp Faktor
DEFAULT_LOW_YIELD_PRIORITY_ENABLED = True
DEFAULT_LOW_YIELD_THRESHOLD = 0.5
DEFAULT_LOW_YIELD_REFERENCE_KWH = 0.0
DEFAULT_LOW_YIELD_REFERENCE_KWH_PER_KWP = 5.5
# Low-Yield: Lade-Limit nur ändern wenn Überschuss um mehr als X W schwankt
# Config entry keys – F1+: Vorausschauende Ladung (Forward-Looking)
# Hebt das Ladeziel intelligent an, wenn morgen wenig PV erwartet wird,
# damit heutiger Überschuss in den Akku statt ins Netz fließt.
CONF_FORWARD_LOOKING_ENABLED = "forward_looking_enabled"           # bool
CONF_TOMORROW_PV_SENSOR = "tomorrow_pv_sensor"                     # entity_id, value = morgen PV in kWh
CONF_FORWARD_LOOKING_MAX_SOC = "forward_looking_max_soc"           # % – Obergrenze für dynamisches Ziel
DEFAULT_FORWARD_LOOKING_ENABLED = False
DEFAULT_FORWARD_LOOKING_MAX_SOC = 100.0

# Config entry keys – SoC hysteresis + charge ramp (A1/A2)
CONF_SOC_HYSTERESIS_PERCENT = "soc_hysteresis_percent"  # % – dead-band to suppress SoC noise
CONF_RESERVE_RELEASE_MARGIN = "reserve_release_margin"  # % – margin above hold before discharge releases
CONF_CHARGE_RAMP_W_PER_CYCLE = "charge_ramp_w_per_cycle"  # W – max step per control cycle

# Schnee auf den Modulen: ISO-Zeitpunkt des Einschaltens, fehlt = aus
CONF_PV_SNOW_SINCE = "pv_snow_since"

# Config entry keys – seasonal emergency reserve (B1)
CONF_SEASONAL_RESERVE_ENABLED = "seasonal_reserve_enabled"  # bool
CONF_SEASONAL_GRID_CHARGE_ENABLED = "seasonal_grid_charge_enabled"  # bool
CONF_FIXED_RESERVE_ENABLED = "fixed_reserve_enabled"        # bool, feste Reserve aus dem Cockpit
CONF_FIXED_RESERVE_SOC = "fixed_reserve_soc"                # % SoC der festen Reserve
CONF_RESERVE_WINTER_PERCENT = "reserve_winter_percent"       # % SoC at winter solstice
CONF_RESERVE_EQUINOX_PERCENT = "reserve_equinox_percent"     # % SoC at equinox

# Config entry keys – Phase D: verbrauchsadaptive Reserven
CONF_ADAPTIVE_RESERVE_ENABLED = "adaptive_reserve_enabled"            # bool
CONF_ADAPTIVE_RESERVE_LOOKBACK_DAYS = "adaptive_reserve_lookback_days"  # days
CONF_ADAPTIVE_RESERVE_MIN_DAYS = "adaptive_reserve_min_days"          # required days
CONF_ADAPTIVE_RESERVE_SAFETY_FACTOR = "adaptive_reserve_safety_factor"  # multiplier
CONF_ADAPTIVE_RESERVE_MIN_SOC = "adaptive_reserve_min_soc"            # % floor
CONF_ADAPTIVE_RESERVE_MAX_SOC = "adaptive_reserve_max_soc"            # % cap

# DWD-Unwetterreserve (storm reserve)
CONF_STORM_WARNING_SENSOR = "storm_warning_sensor"
CONF_STORM_WARNING_ADVANCE_SENSOR = "storm_warning_advance_sensor"
CONF_STORM_RESERVE_ENABLED = "storm_reserve_enabled"
CONF_STORM_RESERVE_SOC = "storm_reserve_soc"
CONF_STORM_GRID_CHARGE_ENABLED = "storm_grid_charge_enabled"
CONF_STORM_MIN_LEVEL = "storm_min_level"
CONF_STORM_LEAD_HOURS = "storm_lead_hours"
DEFAULT_STORM_RESERVE_ENABLED = False
DEFAULT_STORM_RESERVE_SOC = 50.0
DEFAULT_STORM_GRID_CHARGE_ENABLED = False
DEFAULT_STORM_MIN_LEVEL = 3
DEFAULT_STORM_LEAD_HOURS = 6.0

# Config entry keys – spreading / Ladeverteilung (E2)
CONF_SPREADING_ENABLED = "spreading_enabled"        # bool
CONF_SPREADING_TARGET_SOC = "spreading_target_soc"  # % SoC, default 100

# Config entry keys – curtailment guard (E3/Phase 1)
CONF_CURTAILMENT_GUARD_ENABLED = "curtailment_guard_enabled"  # bool
CONF_CURTAILMENT_ACTIVATION_W = "curtailment_activation_w"   # W – hysteresis on-threshold
CONF_CURTAILMENT_RELEASE_W = "curtailment_release_w"         # W – hysteresis off-threshold

# Config entry keys – lower-corridor pause (Phase 2)
CONF_LOWER_CORRIDOR_PAUSE_ENABLED = "lower_corridor_pause_enabled"  # bool

# Config entry keys – Two-Tier Ladeende (Phase 4)
CONF_TWO_TIER_ENABLED = "two_tier_enabled"            # bool
CONF_CHARGE_TARGET_LATE = "charge_target_late"        # % SoC – spätes Ziel (z.B. 95 %)
CONF_LATE_CHARGE_END_H = "late_charge_end_h"          # Stunde – Ende Spät-Ladezeit (z.B. 20.0)

# Config entry keys – Morning Pre-Discharge (Phase 6 / Plan Phase 3)
CONF_MORNING_DISCHARGE_MODE = "morning_discharge_mode"           # off | passive | active_house | active_grid
CONF_MORNING_UNLOAD_SOC = "morning_unload_soc"                   # % SoC Entlade-Ziel (default 40)
CONF_MORNING_UNLOAD_START_SOC = "morning_unload_start_soc"       # % SoC Einschalt-Schwelle (default 60)
CONF_PRE_DISCHARGE_OFFSET_H = "pre_discharge_offset_h"           # Stunden vor Ladeende-Start (default 4)
CONF_PRE_DISCHARGE_MAX_POWER_W = "pre_discharge_max_power_w"     # W max. Entladeleistung (default 2000)
CONF_PRE_DISCHARGE_SAFETY_FACTOR = "pre_discharge_safety_factor" # Prognose-Sicherheitsfaktor (default 1.3)
CONF_PRE_DISCHARGE_TIBBER_AUTO = "pre_discharge_tibber_auto"     # bool: Tibber-gesteuerte Auto-Hochstufung
CONF_MORNING_GRID_EXPORT_THRESHOLD = "morning_grid_export_threshold"  # €/kWh – Preis für active_grid-Hochstufung

# Manual force-discharge (dashboard switch)
CONF_FORCE_DISCHARGE_POWER_W = "force_discharge_power_w"          # W Entladeleistung bei manueller Erzwingung (default 3000)
DEFAULT_FORCE_DISCHARGE_POWER_W = 3000

# Manual discharge lock (dashboard switch): NORMAL + max discharge cap
CONF_DISCHARGE_LOCK_POWER_W = "discharge_lock_power_w"            # W max. Entladeleistung bei manueller Sperre (default 0 = voll sperren)
DEFAULT_DISCHARGE_LOCK_POWER_W = 0

# Morning discharge mode choices
MORNING_DISCHARGE_OFF = "off"
MORNING_DISCHARGE_PASSIVE = "passive"
MORNING_DISCHARGE_ACTIVE_HOUSE = "active_house"
MORNING_DISCHARGE_ACTIVE_GRID = "active_grid"

# Config entry keys – EVCC integration (D1)
CONF_EVCC_ENABLED = "evcc_enabled"                  # bool
CONF_EVCC_CHARGING_ENTITY = "evcc_charging_entity"  # entity_id (boolean/binary_sensor)
CONF_EVCC_MODE_ENTITY = "evcc_mode_entity"          # entity_id (string state: "now", "pv", …)
CONF_EVCC_NOW_VALUE = "evcc_now_value"              # state-Wert der als 'Now' gilt (z. B. "sofortladen")
CONF_EVCC_DISCHARGE_LIMIT_W = "evcc_discharge_limit_w"  # max Entladeleistung bei EVCC Now-Modus (W, 0 = sperren)
CONF_EVCC_HOUSE_LIMIT_ENABLED = "evcc_house_limit_enabled"  # bool: Entladung bei Sofortladen folgt dem Hausverbrauch
CONF_EVCC_GRID_CHARGE_ENABLED = "evcc_grid_charge_enabled"  # bool: Akku bei Sofortladen aus dem Netz laden

# Config entry keys – failsafes (Step 8)
CONF_WATCHDOG_TIMEOUT = "watchdog_timeout"            # minutes, 0 = disabled
# Push bei Netzausfall: Namen von notify-Diensten (z. B. "mobile_app_pixel"), leer = kein Push
CONF_OUTAGE_NOTIFY_TARGETS = "outage_notify_targets"
# Wallbox und Wärmepumpe im Notstrom: standardmäßig angehalten, auf Wunsch
# nach einer Startverzögerung ab Beginn des Netzausfalls wieder erlaubt.
CONF_OUTAGE_LOADS_ENABLED = "outage_loads_enabled"
CONF_OUTAGE_LOADS_DELAY_MIN = "outage_loads_delay_min"
DEFAULT_OUTAGE_LOADS_ENABLED = False
DEFAULT_OUTAGE_LOADS_DELAY_MIN = 15.0

# Wallbox type choices
WALLBOX_TYPE_E3DC = "e3dc"
WALLBOX_TYPE_GENERIC = "generic"

# Wallbox power-source provider choices (UI-Hint, wirkt nur in config_flow)
WALLBOX_PROVIDER_NONE = "none"
WALLBOX_PROVIDER_E3DC = "e3dc"
WALLBOX_PROVIDER_OPENWB = "openwb"
WALLBOX_PROVIDER_GOE = "goe"
WALLBOX_PROVIDER_CUSTOM = "custom"
WALLBOX_PROVIDERS = [
    WALLBOX_PROVIDER_NONE,
    WALLBOX_PROVIDER_E3DC,
    WALLBOX_PROVIDER_OPENWB,
    WALLBOX_PROVIDER_GOE,
    WALLBOX_PROVIDER_CUSTOM,
]
DEFAULT_WALLBOX_PROVIDER = WALLBOX_PROVIDER_NONE
# E3DC: eigener Powermeter → NICHT im Hausverbrauch enthalten (Default False)
# openWB / go-e: typisch hinter dem Haus-/EVU-Zähler → Default True
DEFAULT_WALLBOX_INCLUDED_IN_HOUSE = False

# Control phases (states of the phase sensor)
PHASE_OFF = "off"
PHASE_MANUAL = "manual"
PHASE_EMERGENCY = "emergency"                    # SoC < charge_threshold
PHASE_FEED_IN_LIMIT = "feed_in_limit"            # Einspeisedrosselung
PHASE_RESERVE_PROTECTION = "reserve_protection"  # Saisonale Notstromreserve (B1)
PHASE_EVCC_PAUSE = "evcc_pause"                  # EVCC lädt im Now-Modus (D1)
PHASE_HT_PROTECTION = "ht_protection"            # Hochtarif-Schutz
PHASE_CORRIDOR = "corridor"                      # saisonaler Ladekorridor
PHASE_PV_DELAY = "pv_delay"                      # Ladeverzögerung wegen guter PV-Prognose
PHASE_MORNING_DISCHARGE = "morning_discharge"    # Morgen-Vorentladung (Phase 3/6)
PHASE_SPREADING = "spreading"                    # zeitbasierte Ladeverteilung (E2)
PHASE_CURTAILMENT_GUARD = "curtailment_guard"    # Abregelschutz aktiv (E3/Phase 1)
PHASE_ASTRO_WAIT = "astro_wait"                  # Warten auf Sonne (Phase 7)
PHASE_MORNING_CAP = "morning_cap"                # F0: Morning-SoC-Cap aktiv
PHASE_HARD_SOC_LIMIT = "hard_soc_limit"          # G0: Fester Max-SoC-Deckel (Akku-Schonung)
PHASE_FAST_FLOOR = "fast_floor"                  # Schnelllade-Boden: voller PV-Überschuss bis Floor-SoC
PHASE_GRID_CHARGE = "grid_charge"                # aktive Netzladung im low-Slot (NT-Fenster)
PHASE_GRID_HOLD = "grid_hold"                    # Ziel erreicht: Akku halten, Haus aus günstigem Netz
PHASE_FORCE_DISCHARGE = "force_discharge"        # manueller Schalter im Dashboard
PHASE_DISCHARGE_LOCK = "discharge_lock"          # manuelle Entladesperre im Dashboard
PHASE_IDLE = "idle"                              # kein Bedarf

# ── Anti-flapping: feed-in-limit hysteresis ───────────────────────────────────
# Neue Aktivierung erst ab diesem Überschuss (W) oberhalb des Limits.
# Verhindert, dass reines Messrauschen (z.B. 4–150 W) die Phase triggert.
FEED_IN_TRIGGER_EXCESS_W: float = 150.0
# Phase wird gehalten solange excess > dieser Schwelle (0 = sofortiger Abbruch).
FEED_IN_RELEASE_EXCESS_W: float = 0.0
# Sekunden, in denen pv_delay nach feed_in_limit unterdrückt wird (Anti-Pendeln).
FEED_IN_PV_DELAY_COOLDOWN_S: float = 60.0

# ── Anti-flapping: EWMA-Glättung der Leistungswerte ──────────────────────────
# Zeitkonstante τ [s] für Exponential-Weighted-Moving-Average auf PV/Last.
EWMA_TAU_S: float = 60.0
# Sprünge > dieser Schwelle [W] setzen den EWMA sofort zurück (z.B. Wallbox-Start).
EWMA_JUMP_THRESHOLD_W: float = 2000.0

# ── F1: Forecast-Anker-Glättung (separat von der Regel-EWMA oben) ───────────
# Der 24h-SoC-Forecast nutzt Haus-/Akku-Leistung als Startanker. Mit der
# kurzen Regel-EWMA (60 s) flackert der Anker bei normalem Lastrauschen
# (z.B. ±300 W Herd/WP) noch genug, um den simulierten min_soc nahe der
# "wird leer"-Schwelle alle paar Sekunden um 10–25 pp kippen zu lassen.
# Eine eigene, deutlich trägere EWMA (10 min) nur für den Forecast-Anker
# behält die Regel-EWMA unverändert schnell, glättet aber die Anzeige.
FORECAST_ANCHOR_TAU_S: float = 600.0

ALL_PHASES = [
    PHASE_OFF,
    PHASE_MANUAL,
    PHASE_EMERGENCY,
    PHASE_FEED_IN_LIMIT,
    PHASE_RESERVE_PROTECTION,
    PHASE_EVCC_PAUSE,
    PHASE_HT_PROTECTION,
    PHASE_FORCE_DISCHARGE,
    PHASE_DISCHARGE_LOCK,
    PHASE_MORNING_DISCHARGE,
    PHASE_ASTRO_WAIT,
    PHASE_MORNING_CAP,
    PHASE_HARD_SOC_LIMIT,
    PHASE_FAST_FLOOR,
    PHASE_GRID_CHARGE,
    PHASE_GRID_HOLD,
    PHASE_CORRIDOR,
    PHASE_PV_DELAY,
    PHASE_SPREADING,
    PHASE_CURTAILMENT_GUARD,
    PHASE_IDLE,
]

# Default values
DEFAULT_INVERTER_POWER = 12000
DEFAULT_MAX_CHARGE_POWER = 3000
DEFAULT_MIN_CHARGE_POWER = 300
DEFAULT_FEED_IN_LIMIT_PERCENT = 70.0
DEFAULT_INSTALLED_KWP = 10.0
DEFAULT_CHARGE_THRESHOLD = 0  # 0 = Notladung aus, kein Netzbezug nach dem Setup
DEFAULT_CHARGE_TARGET = 85
DEFAULT_WINTER_MINIMUM_HOUR = 11
DEFAULT_SUMMER_MAXIMUM_HOUR = 14
DEFAULT_SUMMER_CHARGE_END = 18.5
DEFAULT_HT_ON = 5
DEFAULT_HT_OFF = 21
DEFAULT_HT_MIN = 50
DEFAULT_HT_SOCKEL = 10
DEFAULT_CHEAP_THRESHOLD = 0.10
DEFAULT_ENERGYFORECAST_MARKET_ZONE = "DE-LU"
DEFAULT_MODUL3_ENABLED = False
DEFAULT_MODUL3_ADD_TO_CURVE = True
DEFAULT_MODUL3_APPLY_VAT = False
DEFAULT_MODUL3_QUARTERS = (1, 2, 3, 4)
DEFAULT_MODUL3_TARIFF_SLOTS = False
DEFAULT_MAX_GRID_CHARGE_KWH = 0.0
DEFAULT_LOW_SLOT_GRID_CHARGE_ENABLED = False
DEFAULT_LOW_SLOT_TARGET_SOC = 60.0
DEFAULT_LOW_SLOT_FORECAST_BASED = False
DEFAULT_LOW_SLOT_HOLD_DISCHARGE = True
DEFAULT_LOW_SLOT_GRID_CHARGE_JIT = True
DEFAULT_LOW_SLOT_GRID_CHARGE_EVEN = False
DEFAULT_PRICE_PLAN_ENABLED = False
DEFAULT_PRICE_PLAN_ACTIVE = False
DEFAULT_PRICE_PLAN_MAX_SOC = 90.0
DEFAULT_PRICE_PLAN_MIN_SPREAD = 0.03
DEFAULT_PRICE_PLAN_EFFICIENCY = 0.90
DEFAULT_PRICE_PLAN_SAFETY_FACTOR = 1.15
DEFAULT_WALLBOX_MIN_CURRENT = 6
DEFAULT_WALLBOX_MAX_CURRENT = 16
DEFAULT_WALLBOX_PHASES = "3"  # SelectSelector erwartet str (options=["1","3"])
DEFAULT_WALLBOX_MIN_SURPLUS = 1400
# Wallbox-Netzschutz standardmäßig aktiv: hält die Entladung offen, solange das
# Auto lädt → Defizit aus dem Akku statt aus dem Netz. Trigger-Schwelle =
# Ladeleistung, ab der ein Auto als "aktiv ladend" gilt.
DEFAULT_WALLBOX_DISCHARGE_GUARD_ENABLED = True
DEFAULT_WALLBOX_DISCHARGE_GUARD_THRESHOLD_W = 1000
# Wallbox-Vorrang ist opt-in; unter dem Mindest-SoC hat der Akku wieder Vorrang.
DEFAULT_WALLBOX_PRIORITY_ENABLED = False
DEFAULT_WALLBOX_PRIORITY_MIN_SOC = 20
DEFAULT_WALLBOX_MODE = "solar"
DEFAULT_WALLBOX_MAX_PRICE = 0.0
DEFAULT_WALLBOX_BATTERY_TO_CAR = False
DEFAULT_WALLBOX_MODE_RESET = True
DEFAULT_HP_MIN_SURPLUS = 2000
DEFAULT_HP_MAX_PRICE = 0.15
DEFAULT_HP_MIN_RUN_MINUTES = 20
DEFAULT_HP_MIN_PAUSE_MINUTES = 15
DEFAULT_HP_SUBTRACT_BATTERY = False
DEFAULT_HP_OFF_SURPLUS = 0
DEFAULT_HP_SURPLUS_DELAY_MINUTES = 5
DEFAULT_HP_SHADOW = False
DEFAULT_WATCHDOG_TIMEOUT = 10
DEFAULT_UPDATE_INTERVAL = 30
DEFAULT_LOWER_CORRIDOR = 500
DEFAULT_UPPER_CORRIDOR = 1500
DEFAULT_PV_BIAS_CORRECTION_ENABLED = False
DEFAULT_PV_FORECAST_THRESHOLD_KWH = 5.0
DEFAULT_BATTERY_CAPACITY_KWH = 10.0
DEFAULT_PV_FORECAST_SAFETY_FACTOR = 1.2
DEFAULT_DELAY_MIN_SOC = 0.0  # 0 = Floor deaktiviert (altes Verhalten)
DEFAULT_FAST_CHARGE_FLOOR_ENABLED = False
DEFAULT_FAST_CHARGE_FLOOR_SOC = 40.0
DEFAULT_SOC_HYSTERESIS_PERCENT = 2.0
DEFAULT_RESERVE_RELEASE_MARGIN = 3.0
MIN_RESERVE_RELEASE_MARGIN = 1.0  # 0 would let charge and discharge alternate again (Issue #69)
DEFAULT_CHARGE_RAMP_W_PER_CYCLE = 200
DEFAULT_SEASONAL_GRID_CHARGE_ENABLED = False
DEFAULT_RESERVE_WINTER_PERCENT = 30
DEFAULT_RESERVE_EQUINOX_PERCENT = 15
DEFAULT_ADAPTIVE_RESERVE_ENABLED = False
DEFAULT_ADAPTIVE_RESERVE_LOOKBACK_DAYS = 14
DEFAULT_ADAPTIVE_RESERVE_MIN_DAYS = 7
DEFAULT_ADAPTIVE_RESERVE_SAFETY_FACTOR = 1.3
DEFAULT_ADAPTIVE_RESERVE_MIN_SOC = 5.0
DEFAULT_ADAPTIVE_RESERVE_MAX_SOC = 35.0
DEFAULT_EVCC_NOW_VALUE = "now"  # openWB: "Instant Charging"
DEFAULT_EVCC_DISCHARGE_LIMIT_W = 0  # 0 = Entladung vollständig sperren
DEFAULT_SPREADING_TARGET_SOC = 100.0
DEFAULT_CURTAILMENT_GUARD_ENABLED = True
DEFAULT_CURTAILMENT_ACTIVATION_W = 1500  # W above which guard activates
DEFAULT_CURTAILMENT_RELEASE_W = 500      # W below which guard deactivates
DEFAULT_LOWER_CORRIDOR_PAUSE_ENABLED = True
DEFAULT_TWO_TIER_ENABLED = False
DEFAULT_CHARGE_TARGET_LATE = 95.0
DEFAULT_LATE_CHARGE_END_H = 20.0
DEFAULT_MORNING_DISCHARGE_MODE = "off"
DEFAULT_MORNING_UNLOAD_SOC = 40.0
DEFAULT_MORNING_UNLOAD_START_SOC = 60.0
DEFAULT_PRE_DISCHARGE_OFFSET_H = 4.0
DEFAULT_PRE_DISCHARGE_MAX_POWER_W = 2000
DEFAULT_PRE_DISCHARGE_SAFETY_FACTOR = 1.3
DEFAULT_PRE_DISCHARGE_TIBBER_AUTO = False
DEFAULT_MORNING_GRID_EXPORT_THRESHOLD = 0.15

# Phase 7: Astro-Modus
CONF_ASTRO_ENABLED = "astro_enabled"
CONF_ASTRO_LATITUDE = "astro_latitude"
CONF_ASTRO_LONGITUDE = "astro_longitude"
CONF_CHARGE_END_SUNSET_OFFSET_H = "charge_end_sunset_offset_h"
CONF_CHARGE_START_SUNRISE_OFFSET_H = "charge_start_sunrise_offset_h"
DEFAULT_ASTRO_ENABLED = False
DEFAULT_ASTRO_LATITUDE = 48.0
DEFAULT_ASTRO_LONGITUDE = 11.0
DEFAULT_CHARGE_END_SUNSET_OFFSET_H = -2.0   # 2h vor Sonnenuntergang
DEFAULT_CHARGE_START_SUNRISE_OFFSET_H = 2.0  # 2h nach Sonnenaufgang

# F0: Flat-Curve / Morning-Cap + Gentle-Charge
CONF_MORNING_CAP_ENABLED = "morning_cap_enabled"           # bool
CONF_MORNING_CAP_SOC = "morning_cap_soc"                   # % SoC ceiling until cap_until_h
CONF_MORNING_CAP_UNTIL_H = "morning_cap_until_h"           # hour local time (HA tz), e.g. 10.0
CONF_GENTLE_CHARGE_ENABLED = "gentle_charge_enabled"       # bool
CONF_GENTLE_CHARGE_FACTOR = "gentle_charge_factor"         # 0.1–1.0 multiplier
DEFAULT_MORNING_CAP_ENABLED = False
DEFAULT_MORNING_CAP_SOC = 30.0
DEFAULT_MORNING_CAP_UNTIL_H = 9.0
DEFAULT_GENTLE_CHARGE_ENABLED = False
DEFAULT_GENTLE_CHARGE_FACTOR = 0.35

# G0: Hard SoC Limit (Akku-Schonung mit Curtailment-Bypass)
CONF_HARD_SOC_LIMIT_ENABLED = "hard_soc_limit_enabled"   # bool
CONF_HARD_SOC_LIMIT = "hard_soc_limit"                   # % SoC absoluter Deckel
DEFAULT_HARD_SOC_LIMIT_ENABLED = False
DEFAULT_HARD_SOC_LIMIT = 80.0

# F3: Auto-Optimierungs-Modus
CONF_AUTO_MODE_ENABLED = "auto_mode_enabled"               # bool
CONF_AUTO_MODE_OBJECTIVE = "auto_mode_objective"           # self_consumption | cost | co2
DEFAULT_AUTO_MODE_ENABLED = False
DEFAULT_AUTO_MODE_OBJECTIVE = "self_consumption"
AUTO_MODE_OBJECTIVES = ["self_consumption", "cost", "co2"]

# Tariff mode + cost tracking (v0.2.0)
# tariff_mode steuert, ob Strategien aktiviert werden dürfen, die Netzenergie
# in den Akku einspeisen (Forward-Looking, gentle_charge bei TARIFF_LOW, …).
#  - "fixed":   Fester Tarif → Netzladung kategorisch verboten (außer Notfall,
#               Feed-in-Limit-Schutz, Curtailment-Guard)
#  - "dynamic": Dynamischer Tarif → Netzladung bei TARIFF_LOW erlaubt
CONF_TARIFF_MODE = "tariff_mode"
CONF_FIXED_BUY_PRICE = "fixed_buy_price"        # €/kWh Strombezug bei festem Tarif
CONF_FEED_IN_PRICE = "feed_in_price"            # €/kWh Einspeisevergütung
CONF_BATTERY_CAPEX_EUR = "battery_capex_eur"    # € Anschaffungskosten Speicher (für Wear-Cost)
CONF_BATTERY_TOTAL_CYCLES = "battery_total_cycles"  # Lebensdauer-Vollzyklen lt. Hersteller

TARIFF_MODE_FIXED = "fixed"
TARIFF_MODE_DYNAMIC = "dynamic"
TARIFF_MODES = [TARIFF_MODE_FIXED, TARIFF_MODE_DYNAMIC]

DEFAULT_TARIFF_MODE = TARIFF_MODE_FIXED
DEFAULT_FIXED_BUY_PRICE = 0.30
DEFAULT_FEED_IN_PRICE = 0.08
DEFAULT_BATTERY_CAPEX_EUR = 8000.0
DEFAULT_BATTERY_TOTAL_CYCLES = 5000.0

# Untergrenze, ab der "unjustified_grid_charge" anschlägt (kWh/Tag).
# Verhindert False-Positives durch winzige Mess-Restbeiträge.
UNJUSTIFIED_GRID_CHARGE_THRESHOLD_KWH = 0.5

# Manual charge rate-limit
MANUAL_CHARGE_MIN_INTERVAL_HOURS = 2

# Coordinator data keys
DATA_SOC = "soc"
DATA_PV_POWER = "pv_power"
DATA_HOUSE_POWER = "house_power"
DATA_GRID_POWER = "grid_power"
DATA_BATTERY_POWER = "battery_power"
DATA_WALLBOX_POWER = "wallbox_power"

# Statistics keys
STAT_CHARGED_TODAY = "charged_today_kwh"
STAT_DISCHARGED_TODAY = "discharged_today_kwh"
STAT_FEED_IN_INTERVENTIONS = "feed_in_interventions_today"
STAT_CURTAILMENT_AVOIDED = "curtailment_avoided_today_kwh"
STAT_FEED_IN_AVOIDED = "feed_in_avoided_today_kwh"
STAT_PV_SAVED = "pv_saved_today_kwh"
# v0.2.0: cost tracking + sanity check
STAT_GRID_DRAW_TODAY = "grid_draw_today_kwh"          # kWh aus dem Netz bezogen
STAT_GRID_FEED_IN_TODAY = "grid_feed_in_today_kwh"    # kWh ins Netz eingespeist
STAT_PV_PRODUCTION_TODAY = "pv_production_today_kwh"  # kWh PV-Ertrag heute (Haupt + Zusatz)
STAT_PV_ADDITIONAL_TODAY = "pv_additional_today_kwh"  # kWh Zusatz-PV heute (externer Zähler)
STAT_PV_ADDITIONAL_INTEGRATED = "pv_additional_integrated_kwh"  # Leistung ohne Energiezähler
STAT_HOUSE_CONSUMPTION_TODAY = "house_consumption_today_kwh"  # kWh Hausverbrauch (Zähler)
STAT_GRID_TO_BATTERY_TODAY = "grid_to_battery_today_kwh"  # kWh Netz → Akku (Sanity)
# Anteil von STAT_GRID_TO_BATTERY_TODAY mit berechtigter Phase (Reserve, Notladung, …).
STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY = "grid_to_battery_justified_today_kwh"
STAT_BATTERY_THROUGHPUT_TODAY = "battery_throughput_today_kwh"  # für Wear-Cost
# v0.3.0: zeitvariable €-Akkumulation + Eigenverbrauch + Verschleiß
STAT_COST_TODAY_EUR = "cost_today_eur"                # Bezugskosten heute (€), Abrechnungspreis
STAT_COST_TODAY_SIM_EUR = "cost_today_sim_eur"        # Bezugskosten heute (€), Simulation dynamisch
STAT_FEED_IN_REVENUE_TODAY_EUR = "feed_in_revenue_today_eur"  # Einspeise-Erlös heute (€)
STAT_PV_SELF_CONSUMPTION_TODAY = "pv_self_consumption_today_kwh"  # PV direkt → Haus (kWh)
STAT_PV_SAVINGS_TODAY_EUR = "pv_savings_today_eur"   # vermiedener Bezug (€), Abrechnungspreis
STAT_PV_SAVINGS_TODAY_SIM_EUR = "pv_savings_today_sim_eur"  # vermiedener Bezug (€), Simulation dynamisch
STAT_BATTERY_WEAR_TODAY_EUR = "battery_wear_today_eur"  # Akku-Verschleiß heute (€)
# Wallbox-Energieverbrauch separat (kWh, total_increasing)
STAT_WALLBOX_ENERGY_TODAY = "wallbox_energy_today_kwh"

# ── Battery & PV Sizing Advisor ──────────────────────────────────────────────

# Config entry keys – sizing advisor step
CONF_SIZING_PV_ENERGY_SENSOR = "sizing_pv_energy_sensor"
CONF_SIZING_HOUSE_ENERGY_SENSOR = "sizing_house_energy_sensor"
CONF_SIZING_HOUSE_FROM_BALANCE = "sizing_house_from_balance"
DEFAULT_SIZING_HOUSE_FROM_BALANCE = False
# Volatile toggle – never persisted. When set at save-time the sizing sensors
# are re-imported from the HA Energy Dashboard, overwriting stored values.
CONF_SIZING_IMPORT_FROM_ENERGY_DASHBOARD = "sizing_import_from_energy_dashboard"
CONF_SIZING_GRID_IMPORT_ENERGY_SENSOR = "sizing_grid_import_energy_sensor"
CONF_SIZING_GRID_EXPORT_ENERGY_SENSOR = "sizing_grid_export_energy_sensor"
CONF_SIZING_BATTERY_CHARGE_ENERGY_SENSOR = "sizing_battery_charge_energy_sensor"
CONF_SIZING_BATTERY_DISCHARGE_ENERGY_SENSOR = "sizing_battery_discharge_energy_sensor"
CONF_SIZING_WALLBOX_ENERGY_SENSOR = "sizing_wallbox_energy_sensor"        # optional; synced with CONF_WALLBOX_ENERGY_SENSOR
CONF_SIZING_HEAT_PUMP_ENERGY_SENSOR = "sizing_heat_pump_energy_sensor"    # optional


def wallbox_energy_sensor_id(options: dict) -> str | None:
    """Prefer Loads wiring, fall back to sizing/Energy-dashboard option."""
    for key in (CONF_WALLBOX_ENERGY_SENSOR, CONF_SIZING_WALLBOX_ENERGY_SENSOR):
        value = options.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def sync_wallbox_energy_options(options: dict) -> dict:
    """Keep wallbox_energy_sensor and sizing_wallbox_energy_sensor aligned.

    Loads wiring wins when both differ. Returns a new dict (may be unchanged).
    """
    out = dict(options)
    primary = out.get(CONF_WALLBOX_ENERGY_SENSOR)
    sizing = out.get(CONF_SIZING_WALLBOX_ENERGY_SENSOR)
    primary_ok = isinstance(primary, str) and bool(primary.strip())
    sizing_ok = isinstance(sizing, str) and bool(sizing.strip())
    if primary_ok:
        cleaned = primary.strip()
        out[CONF_WALLBOX_ENERGY_SENSOR] = cleaned
        out[CONF_SIZING_WALLBOX_ENERGY_SENSOR] = cleaned
    elif sizing_ok:
        cleaned = sizing.strip()
        out[CONF_WALLBOX_ENERGY_SENSOR] = cleaned
        out[CONF_SIZING_WALLBOX_ENERGY_SENSOR] = cleaned
    return out
CONF_SIZING_ANALYSIS_DAYS = "sizing_analysis_days"
CONF_SIZING_ELECTRICITY_PRICE_EUR_KWH = "sizing_electricity_price_eur_kwh"
CONF_SIZING_FEED_IN_PRICE_EUR_KWH = "sizing_feed_in_price_eur_kwh"
CONF_SIZING_BATTERY_PRICE_EUR_KWH = "sizing_battery_price_eur_kwh"
CONF_SIZING_PV_PRICE_EUR_PER_KWP = "sizing_pv_price_eur_per_kwp"
CONF_SIZING_INVERTER_UPGRADE_PRICE_EUR = "sizing_inverter_upgrade_price_eur"
CONF_SIZING_ROUND_TRIP_EFFICIENCY = "sizing_round_trip_efficiency"
CONF_SIZING_MAX_BATTERY_SWEEP_KWH = "sizing_max_battery_sweep_kwh"
CONF_SIZING_BATTERY_STEP_KWH = "sizing_battery_step_kwh"
CONF_SIZING_MAX_PV_EXPANSION_KWP = "sizing_max_pv_expansion_kwp"
CONF_SIZING_PV_STEP_KWP = "sizing_pv_step_kwp"

# Defaults – sizing advisor
DEFAULT_SIZING_ANALYSIS_DAYS = 365
DEFAULT_SIZING_ELECTRICITY_PRICE = 0.30        # €/kWh
DEFAULT_SIZING_FEED_IN_PRICE = 0.08            # €/kWh
DEFAULT_SIZING_BATTERY_PRICE_EUR_KWH = 600.0   # €/kWh usable capacity
DEFAULT_SIZING_PV_PRICE_EUR_PER_KWP = 1200.0   # €/kWp installed
DEFAULT_SIZING_INVERTER_UPGRADE_PRICE_EUR = 1500.0  # € lump sum when WR upgrade needed
DEFAULT_SIZING_ROUND_TRIP_EFFICIENCY = 0.92    # round-trip (charge × discharge)
DEFAULT_SIZING_MAX_BATTERY_SWEEP_KWH = 30.0
DEFAULT_SIZING_BATTERY_STEP_KWH = 2.5
DEFAULT_SIZING_MAX_PV_EXPANSION_KWP = 20.0
DEFAULT_SIZING_PV_STEP_KWP = 2.0

# Simulation constants
SIZING_C_RATE = 0.5   # max charge/discharge per hour as fraction of capacity (0.5 C)
# WR upgrade is triggered when (installed_kwp + extra_kwp) exceeds inverter_kw by this factor
SIZING_INVERTER_UPGRADE_THRESHOLD = 1.2
# Max battery lifetime in years for payback viability check
SIZING_MAX_PAYBACK_YEARS = 15.0
