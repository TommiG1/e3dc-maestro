"""Binary sensor platform for E3DC Maestro."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    PHASE_CURTAILMENT_GUARD,
    PHASE_EMERGENCY,
    PHASE_FEED_IN_LIMIT,
    PHASE_GRID_CHARGE,
    PHASE_HT_PROTECTION,
    STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY,
    STAT_GRID_TO_BATTERY_TODAY,
    TARIFF_MODE_FIXED,
)
from .coordinator import E3DCMaestroCoordinator
from .grid_charge_justify import (
    grid_to_battery_charge_attrs,
    is_unjustified_grid_charge,
)
from .sensor import _device_info
from .sensor_device import set_stable_entity_id


@dataclass(frozen=True, kw_only=True)
class MaestroBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Any = None


BINARY_SENSOR_DESCRIPTIONS: tuple[MaestroBinarySensorDescription, ...] = (
    MaestroBinarySensorDescription(
        key="e3dc_reachable",
        name="E3DC erreichbar",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=lambda coord: coord.last_update_success,
    ),
    MaestroBinarySensorDescription(
        key="grid_outage",
        name="Netzausfall erkannt",
        icon="mdi:transmission-tower-off",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda coord: coord.grid_outage_active,
    ),
    MaestroBinarySensorDescription(
        key="feed_in_limit_active",
        name="Einspeisedrosselung aktiv",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda coord: coord.last_phase == PHASE_FEED_IN_LIMIT,
    ),
    MaestroBinarySensorDescription(
        key="ht_protection_active",
        name="Entladeschutz aktiv",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda coord: coord.last_phase == PHASE_HT_PROTECTION,
    ),
    MaestroBinarySensorDescription(
        key="emergency_charge_active",
        name="Notfallladung aktiv",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda coord: coord.last_phase == PHASE_EMERGENCY,
    ),
    MaestroBinarySensorDescription(
        key="grid_charge_active",
        name="Netzladung aktiv",
        icon="mdi:transmission-tower-import",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda coord: coord.last_phase == PHASE_GRID_CHARGE,
    ),
    MaestroBinarySensorDescription(
        key="curtailment_guard_active",
        name="Abregelschutz aktiv",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda coord: coord._curtailment_guard_active,
    ),
    MaestroBinarySensorDescription(
        key="charge_block_active",
        name="Ladesperre aktiv",
        icon="mdi:battery-lock",
        value_fn=lambda coord: bool(
            coord.last_decision
            and coord.last_decision.charge_power_limit is not None
            and coord.last_decision.charge_power_limit <= 0
        ),
    ),
    MaestroBinarySensorDescription(
        key="discharge_block_active",
        name="Entladesperre aktiv",
        icon="mdi:battery-off",
        value_fn=lambda coord: bool(
            coord.last_decision
            and coord.last_decision.discharge_power_limit is not None
            and coord.last_decision.discharge_power_limit <= 0
        ),
    ),
    MaestroBinarySensorDescription(
        key="low_yield_day_active",
        name="Schwacher PV-Tag",
        icon="mdi:weather-cloudy-clock",
        value_fn=lambda coord: coord.low_yield_day_active,
    ),
    # v0.3.16: Ganztags-Flag oben zeigt nur "Tag als PV-schwach erkannt" –
    # dieser Sensor zeigt, ob die Akku-Priorität AKTUELL greift (Bedarfsgate).
    MaestroBinarySensorDescription(
        key="battery_priority_active",
        name="Akku-Priorität aktiv",
        icon="mdi:battery-charging-high",
        value_fn=lambda coord: bool(
            coord.last_decision and coord.last_decision.battery_priority
        ),
    ),
    # Sanity-Check: Netz→Akku bei Festtarif ohne berechtigte Phase (Reserve etc.).
    MaestroBinarySensorDescription(
        key="unjustified_grid_charge",
        name="Netzladung ohne Rechtfertigung",
        icon="mdi:alert-circle-outline",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda coord: is_unjustified_grid_charge(
            tariff_mode=getattr(coord._params, "tariff_mode", TARIFF_MODE_FIXED),
            total_kwh=float(coord.stats.get(STAT_GRID_TO_BATTERY_TODAY, 0) or 0),
            justified_kwh=float(
                coord.stats.get(STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY, 0) or 0
            ),
            last_phase=coord.last_phase,
        ),
    ),
    # Sizing Advisor: WR upgrade needed for recommended OR current slider scenario
    MaestroBinarySensorDescription(
        key="sizing_inverter_upgrade_needed",
        name="Advisor: WR-Upgrade empfohlen",
        icon="mdi:swap-horizontal-bold",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda coord: (
            getattr(coord, "sizing_scenario_wr_upgrade", False)
            or (
                coord.sizing_analysis
                and coord.sizing_analysis.recommended_economic
                and (
                    coord.sizing_analysis.recommended_economic.battery_kwh > 0
                    or coord.sizing_analysis.recommended_economic.pv_kwp > 0
                )
                and any(
                    coord.sizing_analysis.matrix[bi][pi].inverter_upgrade_needed
                    for bi in range(len(coord.sizing_analysis.battery_sizes_kwh))
                    for pi in range(len(coord.sizing_analysis.pv_sizes_kwp))
                    if round(coord.sizing_analysis.battery_sizes_kwh[bi], 2)
                    == round(coord.sizing_analysis.recommended_economic.battery_kwh, 2)
                    and round(coord.sizing_analysis.pv_sizes_kwp[pi], 2)
                    == round(coord.sizing_analysis.recommended_economic.pv_kwp, 2)
                )
            )
        ) or None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: E3DCMaestroCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        MaestroBinarySensor(coordinator, desc) for desc in BINARY_SENSOR_DESCRIPTIONS
    )


class MaestroBinarySensor(CoordinatorEntity[E3DCMaestroCoordinator], BinarySensorEntity):
    entity_description: MaestroBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: E3DCMaestroCoordinator, description: MaestroBinarySensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = _device_info(coordinator)
        set_stable_entity_id(self, "binary_sensor")

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key != "unjustified_grid_charge":
            return None
        coord = self.coordinator
        params = coord._params
        return grid_to_battery_charge_attrs(
            total_kwh=float(coord.stats.get(STAT_GRID_TO_BATTERY_TODAY, 0) or 0),
            justified_kwh=float(
                coord.stats.get(STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY, 0) or 0
            ),
            last_phase=coord.last_phase,
            tariff_mode=getattr(params, "tariff_mode", TARIFF_MODE_FIXED),
            fixed_reserve_enabled=bool(getattr(params, "fixed_reserve_enabled", False)),
            seasonal_reserve_enabled=bool(
                getattr(params, "seasonal_reserve_enabled", False)
            ),
        )
