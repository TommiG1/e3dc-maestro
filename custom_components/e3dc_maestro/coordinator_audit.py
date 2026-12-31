"""Audit: Messwerte sammeln, im Hintergrund rechnen, Ergebnis speichern (coordinator mixin)."""
from __future__ import annotations

import logging
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .audit import YEAR_DAYS, AuditInput, run_audit
from .audit_text import audit_view
from .battery_sizing import SizingDataLoader
from .const import (
    CONF_BATTERY_CHARGED_TODAY_SENSOR,
    CONF_BATTERY_DISCHARGED_TODAY_SENSOR,
    CONF_BATTERY_POWER_SENSOR,
    CONF_GRID_POWER_INVERT,
    CONF_GRID_POWER_SENSOR,
    CONF_HOUSE_CONSUMPTION_TODAY_SENSOR,
    CONF_HOUSE_POWER_SENSOR,
    CONF_PRICE_SENSOR,
    CONF_PV_POWER_SENSOR,
    CONF_PV_PRODUCTION_TODAY_SENSOR,
    CONF_SIZING_ROUND_TRIP_EFFICIENCY,
    CONF_SOC_SENSOR,
    CONF_STORM_WARNING_SENSOR,
    CONF_TARIFF_MODE,
    CONF_WALLBOX_POWER_SENSOR,
    DEFAULT_SIZING_ROUND_TRIP_EFFICIENCY,
    DOMAIN,
    TARIFF_MODE_DYNAMIC,
)
from .consumption_stats import _row_to_utc
from .spot_history import async_price_sensor_history

_LOGGER = logging.getLogger(__name__)

# Das zweite Jahr dient nur der Gegenprobe.
_HISTORY_DAYS = 2 * YEAR_DAYS
_RECENT_DAYS = 30
_REQUIRED_SENSORS = (
    CONF_SOC_SENSOR,
    CONF_PV_POWER_SENSOR,
    CONF_HOUSE_POWER_SENSOR,
    CONF_GRID_POWER_SENSOR,
    CONF_BATTERY_POWER_SENSOR,
)
_POWER_SENSORS = {
    "pv": CONF_PV_POWER_SENSOR,
    "house": CONF_HOUSE_POWER_SENSOR,
    "grid": CONF_GRID_POWER_SENSOR,
    "battery": CONF_BATTERY_POWER_SENSOR,
    "wallbox": CONF_WALLBOX_POWER_SENSOR,
}
_COUNTER_SENSORS = {
    "pv": CONF_PV_PRODUCTION_TODAY_SENSOR,
    "house": CONF_HOUSE_CONSUMPTION_TODAY_SENSOR,
    "charge": CONF_BATTERY_CHARGED_TODAY_SENSOR,
    "discharge": CONF_BATTERY_DISCHARGED_TODAY_SENSOR,
}
# Geräteangabe -> Faktor je Einheit
_DEVICE_UNITS = {
    "chargeMax": {"W": 1.0, "kW": 1000.0},
    "acMax": {"W": 1.0, "kW": 1000.0},
    "installedPeak": {"W": 0.001, "Wp": 0.001, "kW": 1.0, "kWp": 1.0},
    "deratePercent": {"%": 1.0},
}


class CoordinatorAuditMixin:
    def _init_audit(self, hass: Any, entry_id: str) -> None:
        self._audit_store: Store = Store(hass, version=1, key=f"{DOMAIN}.audit.{entry_id}")
        self.audit_result: dict[str, Any] | None = None
        self.audit_running: bool = False
        self.audit_progress: int = 0
        self.audit_error: str | None = None

    async def _async_load_audit(self) -> None:
        try:
            data = await self._audit_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Audit: Laden fehlgeschlagen: %s", err)
            return
        result = data.get("result") if isinstance(data, dict) else None
        if isinstance(result, dict) and isinstance(result.get("checks"), list):
            self.audit_result = result

    def start_audit(self) -> bool:
        """Lauf im Hintergrund starten. ``False``, wenn schon einer läuft."""
        if self.audit_running:
            return False
        self.audit_running = True
        self.audit_progress = 0
        self.audit_error = None
        self._create_background_task(self._async_run_audit(), "e3dc_maestro_audit")
        return True

    async def _async_run_audit(self) -> None:
        try:
            inp = await self._async_audit_input()
            result = await self.hass.async_add_executor_job(
                run_audit, inp, self._set_audit_progress, lambda: self._shutting_down
            )
            self.audit_result = result
            await self._audit_store.async_save({"result": result})
        except Exception as err:  # noqa: BLE001
            if not self._shutting_down:
                _LOGGER.warning("Audit fehlgeschlagen: %s", err, exc_info=True)
            self.audit_error = "failed"
        finally:
            self.audit_running = False

    def _set_audit_progress(self, percent: int) -> None:
        self.audit_progress = percent

    async def _async_audit_input(self) -> AuditInput:
        opts = self.entry.options
        now = dt_util.now()
        records = await SizingDataLoader(self.hass, opts).load_hourly_records(_HISTORY_DAYS)
        prices = None
        price_sensor = opts.get(CONF_PRICE_SENSOR)
        if (
            records
            and opts.get(CONF_TARIFF_MODE) == TARIFF_MODE_DYNAMIC
            and isinstance(price_sensor, str)
            and price_sensor
        ):
            prices = await async_price_sensor_history(
                self.hass, price_sensor, records[0].timestamp, now
            )

        plant = self._audit_plant()
        device = {
            key: value
            for key, units in _DEVICE_UNITS.items()
            if (value := self._audit_device_value(plant.get(key), units)) is not None
        }
        power, counters, consumers, consumer_count = await self._async_audit_recent(now)
        log_state = self.hass.states.get(plant["errors"]) if plant.get("errors") else None
        log = log_state.attributes.get("items") if log_state else None
        rescue = self.hass.states.get(plant["rescueBattery"]) if plant.get("rescueBattery") else None
        storm_sensor = opts.get(CONF_STORM_WARNING_SENSOR)
        # Kopien: Der Lauf rechnet in einem Thread, während die Regelung weiterarbeitet.
        params = replace(self._active_params)
        config = self.hass.config
        home = None
        if config.latitude is not None and config.longitude is not None:
            home = (float(config.latitude), float(config.longitude))
        return AuditInput(
            params=params,
            options=dict(opts),
            records=records,
            tz=self._tariff_replay_tz(),
            now=now,
            max_discharge_w=float(self._refresh_max_discharge_power() or params.inverter_power),
            default_efficiency=float(
                opts.get(CONF_SIZING_ROUND_TRIP_EFFICIENCY, DEFAULT_SIZING_ROUND_TRIP_EFFICIENCY)
            ),
            measured_capacity_kwh=self._capacity.measured_kwh(),
            device=device,
            has_emergency_power=bool(plant.get("emergencyPower")),
            rescue_battery_on=None if rescue is None else rescue.state == "on",
            sensors=[self._audit_sensor(key, opts.get(key), now) for key in _REQUIRED_SENSORS],
            power=power,
            counters=counters,
            consumers=consumers,
            consumer_count=consumer_count,
            has_additional_total=bool(self._additional_total_entity_ids(opts)),
            home=home,
            prices=prices,
            device_log=[i for i in log if isinstance(i, dict)] if isinstance(log, list) else None,
            journal=deepcopy(self._report_journal),
            storm_sensor_ok=self._audit_state(storm_sensor) is not None if storm_sensor else None,
            control_active=bool(self.regelung_aktiv),
        )

    def _audit_plant(self) -> dict[str, str]:
        from .panel import _rscp_plant  # lazy: panel importiert den Koordinator-Stack

        try:
            return dict(_rscp_plant(self.hass, er.async_get(self.hass)).get("entities") or {})
        except Exception as err:  # noqa: BLE001 — ohne e3dc_rscp entfallen nur die Gerätevergleiche
            _LOGGER.debug("Audit: Anlagendaten nicht lesbar: %s", err)
            return {}

    def _audit_state(self, entity_id: Any) -> Any:
        state = self.hass.states.get(entity_id) if isinstance(entity_id, str) and entity_id else None
        return None if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else state

    def _audit_device_value(self, entity_id: Any, units: dict[str, float]) -> float | None:
        state = self._audit_state(entity_id)
        factor = units.get(str(state.attributes.get("unit_of_measurement"))) if state else None
        try:
            value = float(state.state) * factor if state and factor else 0.0
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    def _audit_sensor(self, key: str, entity_id: Any, now: datetime) -> dict[str, Any]:
        state = self._audit_state(entity_id)
        try:
            value = float(state.state) if state else None
        except (TypeError, ValueError):
            value = None
        # Ein voller Akku ändert seinen Wert stundenlang nicht, meldet ihn aber weiter.
        seen = getattr(state, "last_reported", None) or getattr(state, "last_updated", None)
        return {
            "key": key,
            "state": value,
            "unit": state.attributes.get("unit_of_measurement") if state else None,
            "age_min": (now - seen).total_seconds() / 60 if isinstance(seen, datetime) else None,
        }

    async def _async_audit_recent(
        self, now: datetime
    ) -> tuple[dict[str, Any], dict[str, Any], list[Any], int]:
        """Stundenwerte der letzten 30 Tage: Leistungen in W, Zähler in kWh."""
        opts = self.entry.options
        start = now - timedelta(days=_RECENT_DAYS)
        power_ids = {k: opts.get(conf) for k, conf in _POWER_SENSORS.items()}
        additional = self._additional_power_entity_ids(opts)
        configured = opts.get("flow_consumers")
        consumers = [
            c["entityId"]
            for c in (configured if isinstance(configured, list) else [])
            if isinstance(c, dict) and isinstance(c.get("entityId"), str) and c.get("mode") == "included"
        ]
        means = await self._async_audit_stats(
            [*power_ids.values(), *additional, *consumers], start, now, "mean"
        )
        sign = -1.0 if opts.get(CONF_GRID_POWER_INVERT, False) else 1.0
        power = {k: means.get(eid, {}) for k, eid in power_ids.items()}
        power["grid"] = {h: v * sign for h, v in power["grid"].items()}
        extra: dict[datetime, float] = {}
        for entity_id in additional:
            for hour, value in means.get(entity_id, {}).items():
                extra[hour] = extra.get(hour, 0.0) + value
        power["additional"] = extra

        counter_ids = {k: opts.get(conf) for k, conf in _COUNTER_SENSORS.items()}
        changes = await self._async_audit_stats(list(counter_ids.values()), start, now, "change")
        counters = {k: changes.get(eid, {}) for k, eid in counter_ids.items()}
        return power, counters, [means.get(e, {}) for e in consumers], len(consumers)

    async def _async_audit_stats(
        self, entity_ids: list[Any], start: datetime, end: datetime, field: str
    ) -> dict[str, dict[datetime, float]]:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        ids = {e for e in entity_ids if isinstance(e, str) and e}
        if not ids:
            return {}
        raw = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            ids,
            "hour",
            {"power": "W", "energy": "kWh"},
            {field},
        )
        out: dict[str, dict[datetime, float]] = {}
        for entity_id in ids:
            hours = {}
            for row in (raw or {}).get(entity_id) or []:
                hour, value = _row_to_utc(row.get("start")), row.get(field)
                if hour is not None and value is not None:
                    hours[hour] = float(value)
            out[entity_id] = hours
        return out

    def audit_payload(self, lang: str) -> dict[str, Any]:
        return {
            "running": self.audit_running,
            "progress": self.audit_progress,
            "error": self.audit_error,
            "result": audit_view(self.audit_result, lang) if self.audit_result else None,
        }
