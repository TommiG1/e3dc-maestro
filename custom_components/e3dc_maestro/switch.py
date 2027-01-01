"""Switch platform for E3DC Maestro."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_ADAPTIVE_RESERVE_ENABLED,
    CONF_ADVANCED_CORRIDOR,
    CONF_CURTAILMENT_GUARD_ENABLED,
    CONF_EVCC_ENABLED,
    CONF_EVCC_GRID_CHARGE_ENABLED,
    CONF_EVCC_HOUSE_LIMIT_ENABLED,
    CONF_CHARGE_RAMP_DISABLED,
    CONF_FAST_CHARGE_FLOOR_ENABLED,
    CONF_HP_ENABLED,
    CONF_HP_SHADOW,
    CONF_HP_SUBTRACT_BATTERY,
    CONF_HT_ENABLED,
    CONF_HT_SAT,
    CONF_HT_SUN,
    CONF_LOWER_CORRIDOR_PAUSE_ENABLED,
    CONF_OUTAGE_LOADS_ENABLED,
    CONF_PRE_DISCHARGE_TIBBER_AUTO,
    CONF_PRICE_PLAN_ENABLED,
    CONF_PRICE_PLAN_ACTIVE,
    CONF_DYNAMIC_TARIFF_ENABLED,
    CONF_LOW_SLOT_FORECAST_BASED,
    CONF_LOW_SLOT_HOLD_DISCHARGE,
    CONF_LOW_SLOT_GRID_CHARGE_EVEN,
    CONF_LOW_SLOT_GRID_CHARGE_JIT,
    CONF_LOW_SLOT_GRID_CHARGE_ENABLED,
    CONF_SPREADING_ENABLED,
    CONF_ASTRO_ENABLED,
    CONF_MORNING_CAP_ENABLED,
    CONF_GENTLE_CHARGE_ENABLED,
    CONF_AUTO_MODE_ENABLED,
    CONF_HARD_SOC_LIMIT_ENABLED,
    CONF_FORWARD_LOOKING_ENABLED,
    CONF_LOW_YIELD_PRIORITY_ENABLED,
    CONF_PV_BIAS_CORRECTION_ENABLED,
    CONF_PV_FORECAST_ENABLED,
    CONF_SEASONAL_RESERVE_ENABLED,
    CONF_SEASONAL_GRID_CHARGE_ENABLED,
    CONF_FIXED_RESERVE_ENABLED,
    CONF_STORM_GRID_CHARGE_ENABLED,
    CONF_STORM_RESERVE_ENABLED,
    CONF_TWO_TIER_ENABLED,
    CONF_WALLBOX_BATTERY_TO_CAR,
    CONF_WALLBOX_DISCHARGE_GUARD_ENABLED,
    CONF_WALLBOX_ENABLED,
    CONF_WALLBOX_MODE_RESET,
    CONF_WALLBOX_PRIORITY_ENABLED,
    DEFAULT_WALLBOX_MODE_RESET,
    DOMAIN,
)
from .coordinator import E3DCMaestroCoordinator
from .sensor import _device_info
from .sensor_device import set_stable_entity_id


@dataclass(frozen=True, kw_only=True)
class MaestroSwitchDescription(SwitchEntityDescription):
    param_key: str | None = None      # coordinator param to read/write
    on_fn: Any = None                 # called on turn_on
    off_fn: Any = None                # called on turn_off
    # Keep entity_id when the display name changes (dashboards / automations).
    stable_object_id: str | None = None


SWITCH_DESCRIPTIONS: tuple[MaestroSwitchDescription, ...] = (
    MaestroSwitchDescription(
        key="regelung_aktiv",
        name="Regelung aktiv",
        icon="mdi:tune",
        on_fn=lambda coord: coord.set_regelung_aktiv(True),
        off_fn=lambda coord: coord.set_regelung_aktiv(False),
    ),
    MaestroSwitchDescription(
        key="force_discharge",
        name="Erzwungene Entladung",
        icon="mdi:battery-arrow-down",
        on_fn=lambda coord: coord.set_force_discharge(True),
        off_fn=lambda coord: coord.set_force_discharge(False),
    ),
    MaestroSwitchDescription(
        key="discharge_lock",
        name="Entladesperre",
        icon="mdi:battery-off",
        on_fn=lambda coord: coord.set_discharge_lock(True),
        off_fn=lambda coord: coord.set_discharge_lock(False),
    ),
    MaestroSwitchDescription(
        key="pv_snow",
        name="Schnee auf den Modulen",
        icon="mdi:snowflake",
        on_fn=lambda coord: coord.set_pv_snow(True),
        off_fn=lambda coord: coord.set_pv_snow(False),
    ),
    MaestroSwitchDescription(
        key=CONF_PV_BIAS_CORRECTION_ENABLED,
        name="PV-Prognose-Korrektur",
        icon="mdi:chart-bell-curve-cumulative",
        param_key=CONF_PV_BIAS_CORRECTION_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_PV_BIAS_CORRECTION_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_PV_BIAS_CORRECTION_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_FIXED_RESERVE_ENABLED,
        name="Notstromreserve",
        icon="mdi:battery-lock",
        param_key=CONF_FIXED_RESERVE_ENABLED,
        on_fn=lambda coord: coord.set_fixed_reserve(True),
        off_fn=lambda coord: coord.set_fixed_reserve(False),
    ),
    MaestroSwitchDescription(
        key=CONF_STORM_RESERVE_ENABLED,
        name="Unwetterreserve",
        icon="mdi:weather-lightning",
        param_key=CONF_STORM_RESERVE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_STORM_RESERVE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_STORM_RESERVE_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_STORM_GRID_CHARGE_ENABLED,
        name="Unwetterreserve aus dem Netz laden",
        icon="mdi:transmission-tower",
        param_key=CONF_STORM_GRID_CHARGE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_STORM_GRID_CHARGE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_STORM_GRID_CHARGE_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_OUTAGE_LOADS_ENABLED,
        name="Großverbraucher im Notstrom",
        icon="mdi:ev-plug-type2",
        param_key=CONF_OUTAGE_LOADS_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_OUTAGE_LOADS_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_OUTAGE_LOADS_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_HT_ENABLED,
        name="Entladeschutz",
        icon="mdi:clock-alert",
        param_key=CONF_HT_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_HT_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_HT_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_HT_SAT,
        name="Entladeschutz Samstag",
        icon="mdi:calendar-weekend",
        param_key=CONF_HT_SAT,
        on_fn=lambda coord: coord.update_param(CONF_HT_SAT, True),
        off_fn=lambda coord: coord.update_param(CONF_HT_SAT, False),
    ),
    MaestroSwitchDescription(
        key=CONF_HT_SUN,
        name="Entladeschutz Sonntag",
        icon="mdi:calendar-weekend-outline",
        param_key=CONF_HT_SUN,
        on_fn=lambda coord: coord.update_param(CONF_HT_SUN, True),
        off_fn=lambda coord: coord.update_param(CONF_HT_SUN, False),
    ),
    MaestroSwitchDescription(
        key=CONF_WALLBOX_ENABLED,
        name="Wallbox-Regelung",
        icon="mdi:ev-station",
        param_key=CONF_WALLBOX_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_WALLBOX_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_WALLBOX_ENABLED, False),
    ),
    # Wallbox-Netzschutz: Entladung offen halten → kein Netzbezug beim Auto-Laden
    MaestroSwitchDescription(
        key=CONF_WALLBOX_DISCHARGE_GUARD_ENABLED,
        name="Wallbox-Netzschutz",
        icon="mdi:transmission-tower-off",
        param_key=CONF_WALLBOX_DISCHARGE_GUARD_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_WALLBOX_DISCHARGE_GUARD_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_WALLBOX_DISCHARGE_GUARD_ENABLED, False),
    ),
    # Wallbox-Vorrang: Überschuss zuerst ans wartende Auto, Rest in den Akku
    MaestroSwitchDescription(
        key=CONF_WALLBOX_PRIORITY_ENABLED,
        name="Wallbox-Vorrang",
        icon="mdi:ev-station",
        param_key=CONF_WALLBOX_PRIORITY_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_WALLBOX_PRIORITY_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_WALLBOX_PRIORITY_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_WALLBOX_BATTERY_TO_CAR,
        name="Akku darf Auto mitversorgen",
        icon="mdi:battery-charging",
        param_key=CONF_WALLBOX_BATTERY_TO_CAR,
        on_fn=lambda coord: coord.update_param(CONF_WALLBOX_BATTERY_TO_CAR, True),
        off_fn=lambda coord: coord.update_param(CONF_WALLBOX_BATTERY_TO_CAR, False),
    ),
    MaestroSwitchDescription(
        key=CONF_WALLBOX_MODE_RESET,
        name="Wallbox: Sofort nach Abstecken zurücksetzen",
        icon="mdi:ev-plug-type2",
        param_key=CONF_WALLBOX_MODE_RESET,
        on_fn=lambda coord: coord.update_param(CONF_WALLBOX_MODE_RESET, True),
        off_fn=lambda coord: coord.update_param(CONF_WALLBOX_MODE_RESET, False),
    ),
    MaestroSwitchDescription(
        key=CONF_HP_ENABLED,
        name="Wärmepumpen-Regelung",
        icon="mdi:heat-pump",
        param_key=CONF_HP_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_HP_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_HP_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_HP_SUBTRACT_BATTERY,
        name="WP Überschuss ohne Akkuladung",
        icon="mdi:battery-arrow-down-outline",
        param_key=CONF_HP_SUBTRACT_BATTERY,
        on_fn=lambda coord: coord.update_param(CONF_HP_SUBTRACT_BATTERY, True),
        off_fn=lambda coord: coord.update_param(CONF_HP_SUBTRACT_BATTERY, False),
    ),
    MaestroSwitchDescription(
        key=CONF_HP_SHADOW,
        name="WP Schattenmodus",
        icon="mdi:eye-outline",
        param_key=CONF_HP_SHADOW,
        on_fn=lambda coord: coord.update_param(CONF_HP_SHADOW, True),
        off_fn=lambda coord: coord.update_param(CONF_HP_SHADOW, False),
    ),
    MaestroSwitchDescription(
        key="debug",
        name="Debug-Logging",
        icon="mdi:bug",
        on_fn=lambda coord: coord.set_debug_enabled(True),
        off_fn=lambda coord: coord.set_debug_enabled(False),
    ),
    # B1: Saisonale Notstromreserve
    MaestroSwitchDescription(
        key=CONF_SEASONAL_RESERVE_ENABLED,
        name="Saisonale Notstromreserve",
        icon="mdi:battery-alert",
        param_key=CONF_SEASONAL_RESERVE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_SEASONAL_RESERVE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_SEASONAL_RESERVE_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_SEASONAL_GRID_CHARGE_ENABLED,
        name="Saisonale Reserve aus dem Netz laden",
        icon="mdi:transmission-tower",
        param_key=CONF_SEASONAL_GRID_CHARGE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_SEASONAL_GRID_CHARGE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_SEASONAL_GRID_CHARGE_ENABLED, False),
    ),
    # Phase D: verbrauchsadaptive Reserve
    MaestroSwitchDescription(
        key=CONF_ADAPTIVE_RESERVE_ENABLED,
        name="Adaptive Reserve (Verbrauchsmittel)",
        icon="mdi:chart-line-variant",
        param_key=CONF_ADAPTIVE_RESERVE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_ADAPTIVE_RESERVE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_ADAPTIVE_RESERVE_ENABLED, False),
    ),
    # D1: Sofortladen → Akku-Schutz (EVCC/openWB/go-e/…)
    MaestroSwitchDescription(
        key=CONF_EVCC_ENABLED,
        name="Sofortladen: Akku-Schutz",
        icon="mdi:car-electric",
        param_key=CONF_EVCC_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_EVCC_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_EVCC_ENABLED, False),
        stable_object_id="e3dc_maestro_evcc_integration",
    ),
    MaestroSwitchDescription(
        key=CONF_EVCC_HOUSE_LIMIT_ENABLED,
        name="Sofortladen: Akku versorgt nur das Haus",
        icon="mdi:home-battery",
        param_key=CONF_EVCC_HOUSE_LIMIT_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_EVCC_HOUSE_LIMIT_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_EVCC_HOUSE_LIMIT_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_EVCC_GRID_CHARGE_ENABLED,
        name="Sofortladen: Akku aus dem Netz laden",
        icon="mdi:battery-charging-high",
        param_key=CONF_EVCC_GRID_CHARGE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_EVCC_GRID_CHARGE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_EVCC_GRID_CHARGE_ENABLED, False),
    ),
    # E3/Phase 1: Curtailment Guard
    MaestroSwitchDescription(
        key=CONF_CURTAILMENT_GUARD_ENABLED,
        name="Abregelschutz",
        icon="mdi:shield-sun",
        param_key=CONF_CURTAILMENT_GUARD_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_CURTAILMENT_GUARD_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_CURTAILMENT_GUARD_ENABLED, False),
    ),
    # Phase 2: Untere-Korridor-Pause
    MaestroSwitchDescription(
        key=CONF_LOWER_CORRIDOR_PAUSE_ENABLED,
        name="Korridor-Pause (min. Ladeleistung)",
        icon="mdi:pause-circle-outline",
        param_key=CONF_LOWER_CORRIDOR_PAUSE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_LOWER_CORRIDOR_PAUSE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_LOWER_CORRIDOR_PAUSE_ENABLED, False),
    ),
    # Erweiterter Korridor: SoC-Delta → Leistung linear zw. unterem/oberem Korridor
    MaestroSwitchDescription(
        key=CONF_ADVANCED_CORRIDOR,
        name="Erweiterter Ladekorridor",
        icon="mdi:chart-sankey",
        param_key=CONF_ADVANCED_CORRIDOR,
        on_fn=lambda coord: coord.update_param(CONF_ADVANCED_CORRIDOR, True),
        off_fn=lambda coord: coord.update_param(CONF_ADVANCED_CORRIDOR, False),
    ),
    # Schnelllade-Boden: bis floor_soc ohne Korridor-Cap mit vollem PV-Überschuss
    MaestroSwitchDescription(
        key=CONF_FAST_CHARGE_FLOOR_ENABLED,
        name="Schnelllade-Boden",
        icon="mdi:battery-charging-50",
        param_key=CONF_FAST_CHARGE_FLOOR_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_FAST_CHARGE_FLOOR_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_FAST_CHARGE_FLOOR_ENABLED, False),
    ),
    # Rampe aus: keine Tagesrampe, voller PV-Überschuss in den Akku bis Ladeende-Ziel
    MaestroSwitchDescription(
        key=CONF_CHARGE_RAMP_DISABLED,
        name="Tagesrampe aus",
        icon="mdi:chart-line-variant",
        param_key=CONF_CHARGE_RAMP_DISABLED,
        on_fn=lambda coord: coord.update_param(CONF_CHARGE_RAMP_DISABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_CHARGE_RAMP_DISABLED, False),
    ),
    # Phase 4: Two-Tier Ladeende
    MaestroSwitchDescription(
        key=CONF_TWO_TIER_ENABLED,
        name="Spät-Ladung (Two-Tier)",
        icon="mdi:battery-charging-high",
        param_key=CONF_TWO_TIER_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_TWO_TIER_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_TWO_TIER_ENABLED, False),
    ),
    # Phase 6: Morning Pre-Discharge – Tibber Auto
    MaestroSwitchDescription(
        key=CONF_PRE_DISCHARGE_TIBBER_AUTO,
        name="Vorentladung Tibber-Auto",
        icon="mdi:lightning-bolt-circle",
        param_key=CONF_PRE_DISCHARGE_TIBBER_AUTO,
        on_fn=lambda coord: coord.update_param(CONF_PRE_DISCHARGE_TIBBER_AUTO, True),
        off_fn=lambda coord: coord.update_param(CONF_PRE_DISCHARGE_TIBBER_AUTO, False),
    ),
    MaestroSwitchDescription(
        key=CONF_DYNAMIC_TARIFF_ENABLED,
        name="Dynamische Tarife",
        icon="mdi:cash-clock",
        param_key=CONF_DYNAMIC_TARIFF_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_DYNAMIC_TARIFF_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_DYNAMIC_TARIFF_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_LOW_SLOT_GRID_CHARGE_ENABLED,
        name="Aktive Netzladung im low-Slot",
        icon="mdi:transmission-tower-import",
        param_key=CONF_LOW_SLOT_GRID_CHARGE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_GRID_CHARGE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_GRID_CHARGE_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_LOW_SLOT_FORECAST_BASED,
        name="Netzlade-Menge prognosebasiert",
        icon="mdi:weather-partly-cloudy",
        param_key=CONF_LOW_SLOT_FORECAST_BASED,
        on_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_FORECAST_BASED, True),
        off_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_FORECAST_BASED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_LOW_SLOT_HOLD_DISCHARGE,
        name="Entladung im low-Slot nach Ziel sperren",
        icon="mdi:battery-lock",
        param_key=CONF_LOW_SLOT_HOLD_DISCHARGE,
        on_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_HOLD_DISCHARGE, True),
        off_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_HOLD_DISCHARGE, False),
    ),
    MaestroSwitchDescription(
        key=CONF_LOW_SLOT_GRID_CHARGE_JIT,
        name="Netzladung Just-in-Time",
        icon="mdi:timer-sand",
        param_key=CONF_LOW_SLOT_GRID_CHARGE_JIT,
        on_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_GRID_CHARGE_JIT, True),
        off_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_GRID_CHARGE_JIT, False),
    ),
    MaestroSwitchDescription(
        key=CONF_LOW_SLOT_GRID_CHARGE_EVEN,
        name="Netzladung gleichmäßig verteilen",
        icon="mdi:chart-line-variant",
        param_key=CONF_LOW_SLOT_GRID_CHARGE_EVEN,
        on_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_GRID_CHARGE_EVEN, True),
        off_fn=lambda coord: coord.update_param(CONF_LOW_SLOT_GRID_CHARGE_EVEN, False),
    ),
    # Preisplan: Berechnung (Schalter „Schattenmodus“, Entity-ID bleibt stabil) und Steuerung
    MaestroSwitchDescription(
        key=CONF_PRICE_PLAN_ENABLED,
        name="Preisplan (Schattenmodus)",
        icon="mdi:chart-timeline-variant",
        param_key=CONF_PRICE_PLAN_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_PRICE_PLAN_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_PRICE_PLAN_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_PRICE_PLAN_ACTIVE,
        name="Preisplan steuert Akku",
        icon="mdi:robot-outline",
        param_key=CONF_PRICE_PLAN_ACTIVE,
        on_fn=lambda coord: coord.update_param(CONF_PRICE_PLAN_ACTIVE, True),
        off_fn=lambda coord: coord.update_param(CONF_PRICE_PLAN_ACTIVE, False),
    ),
    # E2: Ladeverteilung (Spreading)
    MaestroSwitchDescription(
        key=CONF_SPREADING_ENABLED,
        name="Ladeverteilung (Spreading)",
        icon="mdi:chart-bell-curve-cumulative",
        param_key=CONF_SPREADING_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_SPREADING_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_SPREADING_ENABLED, False),
    ),
    # Phase 7: Astro-Modus
    MaestroSwitchDescription(
        key=CONF_ASTRO_ENABLED,
        name="Astro-Modus (Sonnenüberwachung)",
        icon="mdi:white-balance-sunny",
        param_key=CONF_ASTRO_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_ASTRO_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_ASTRO_ENABLED, False),
    ),
    # F0: Morning-Cap + Gentle-Charge
    MaestroSwitchDescription(
        key=CONF_MORNING_CAP_ENABLED,
        name="Morning-Cap (SoC-Deckel morgens)",
        icon="mdi:battery-clock-outline",
        param_key=CONF_MORNING_CAP_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_MORNING_CAP_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_MORNING_CAP_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_GENTLE_CHARGE_ENABLED,
        name="Schonladung (reduzierte Ladeleistung)",
        icon="mdi:leaf-circle-outline",
        param_key=CONF_GENTLE_CHARGE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_GENTLE_CHARGE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_GENTLE_CHARGE_ENABLED, False),
    ),
    MaestroSwitchDescription(
        key=CONF_AUTO_MODE_ENABLED,
        name="Auto-Optimierung",
        icon="mdi:brain",
        param_key=CONF_AUTO_MODE_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_AUTO_MODE_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_AUTO_MODE_ENABLED, False),
    ),
    # G0: Hard SoC Limit (Akku-Schonung)
    MaestroSwitchDescription(
        key=CONF_HARD_SOC_LIMIT_ENABLED,
        name="Hard-SoC-Limit (Akku-Deckel)",
        icon="mdi:battery-lock",
        param_key=CONF_HARD_SOC_LIMIT_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_HARD_SOC_LIMIT_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_HARD_SOC_LIMIT_ENABLED, False),
    ),
    # F1+: Forward-Looking (vorausschauende Ladung)
    MaestroSwitchDescription(
        key=CONF_FORWARD_LOOKING_ENABLED,
        name="Vorausschauende Ladung",
        icon="mdi:weather-partly-cloudy",
        param_key=CONF_FORWARD_LOOKING_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_FORWARD_LOOKING_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_FORWARD_LOOKING_ENABLED, False),
    ),
    # PV-Prognose-Verzögerung
    MaestroSwitchDescription(
        key=CONF_PV_FORECAST_ENABLED,
        name="PV-Prognose-Verzögerung",
        icon="mdi:sun-clock",
        param_key=CONF_PV_FORECAST_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_PV_FORECAST_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_PV_FORECAST_ENABLED, False),
    ),
    # Schwacher-PV-Tag: Akku-Priorität an bewölkten Tagen
    MaestroSwitchDescription(
        key=CONF_LOW_YIELD_PRIORITY_ENABLED,
        name="Schwacher-PV-Tag-Priorität",
        icon="mdi:weather-cloudy-clock",
        param_key=CONF_LOW_YIELD_PRIORITY_ENABLED,
        on_fn=lambda coord: coord.update_param(CONF_LOW_YIELD_PRIORITY_ENABLED, True),
        off_fn=lambda coord: coord.update_param(CONF_LOW_YIELD_PRIORITY_ENABLED, False),
    ),
)

_STRATEGY_SWITCHES = frozenset({
    CONF_LOW_SLOT_GRID_CHARGE_ENABLED,
    CONF_DYNAMIC_TARIFF_ENABLED,
    CONF_PRICE_PLAN_ENABLED,
    CONF_PRICE_PLAN_ACTIVE,
})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: E3DCMaestroCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        MaestroSwitch(coordinator, desc) for desc in SWITCH_DESCRIPTIONS
    )


class MaestroSwitch(CoordinatorEntity[E3DCMaestroCoordinator], SwitchEntity):
    entity_description: MaestroSwitchDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: E3DCMaestroCoordinator, description: MaestroSwitchDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = _device_info(coordinator)
        set_stable_entity_id(self, "switch")

    @property
    def is_on(self) -> bool:
        key = self.entity_description.key
        if key == "regelung_aktiv":
            return self.coordinator.regelung_aktiv
        if key == "force_discharge":
            return self.coordinator.force_discharge
        if key == "discharge_lock":
            return self.coordinator.discharge_lock
        if key == "debug":
            return self.coordinator.debug_enabled
        if key == "pv_snow":
            return self.coordinator.pv_snow_since is not None
        if self.entity_description.param_key:
            key = self.entity_description.param_key
            if hasattr(self.coordinator._params, key):
                return bool(getattr(self.coordinator._params, key, False))
            return bool(
                self.coordinator.entry.options.get(key, DEFAULT_WALLBOX_MODE_RESET)
                if key == CONF_WALLBOX_MODE_RESET
                else self.coordinator.entry.options.get(key, False)
            )
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key == "pv_snow":
            since = self.coordinator.pv_snow_since
            return {"since": since.isoformat()} if since else None
        if self.entity_description.key != "regelung_aktiv":
            return None
        until = self.coordinator.regelung_pause_until
        if self.coordinator.regelung_aktiv or until is None:
            return None
        return {"pause_until": until}

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.entity_description.on_fn(self.coordinator)
        self._write_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.entity_description.off_fn(self.coordinator)
        self._write_state()

    def _write_state(self) -> None:
        self.async_write_ha_state()
        # The strategy select is derived from these switches.
        if self.entity_description.key in _STRATEGY_SWITCHES:
            self.coordinator.async_update_listeners()
