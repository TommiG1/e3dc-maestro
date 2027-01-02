"""Batteriegesundheit mitschreiben und in der Langzeitstatistik suchen (coordinator mixin, nur Anzeige)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .battery_health import (
    MIN_DEPTH_PCT,
    DischargeDetector,
    assess,
    clean_settings,
    hour_rows,
    measurements_from_hours,
    merge_measurements,
    replace_history,
    valid_measurements,
)
from .const import (
    CONF_BATTERY_CHARGED_TODAY_SENSOR,
    CONF_BATTERY_DISCHARGED_TODAY_SENSOR,
    CONF_SOC_SENSOR,
    DOMAIN,
)
from .consumption_stats import _row_to_utc

_LOGGER = logging.getLogger(__name__)
_SAVE_DELAY_S = 60
_LOOKBACK = timedelta(days=3650)
# Ab dieser Tiefe lohnt es sich, Zelltemperaturen zu lesen, und dann nicht in jedem Takt.
_PROBE_DEPTH = MIN_DEPTH_PCT / 10
_PROBE_EVERY = timedelta(minutes=10)


class CoordinatorBatteryHealthMixin:
    def _init_battery_health(self, hass: Any, entry_id: str) -> None:
        self._health_store: Store = Store(hass, version=1, key=f"{DOMAIN}.battery_health.{entry_id}")
        self._health_detector = DischargeDetector()
        self._health_measurements: list[dict[str, Any]] = []
        self._health_settings: dict[str, Any] = clean_settings(None)
        self._health_scanned: str | None = None
        self._health_loaded = False
        self._health_scanning = False
        self._health_scan_failed = False
        self._health_temps: list[float] = []
        self._health_probed: datetime | None = None

    async def _async_load_battery_health(self) -> None:
        if self._health_loaded:
            return
        try:
            data = await self._health_store.async_load()
        except Exception as err:  # noqa: BLE001
            # Nicht als geladen markieren: ein Speichern würde sonst alles überschreiben.
            _LOGGER.warning("Batteriegesundheit: Laden fehlgeschlagen: %s", err)
            return
        self._health_loaded = True
        if isinstance(data, dict):
            self._health_measurements = valid_measurements(data.get("measurements"))
            self._health_settings = clean_settings(data.get("settings"))
            self._health_scanned = data.get("scanned")
        if self._health_scanned is None:
            self.start_battery_health_scan()

    def _health_data(self) -> dict[str, Any]:
        return {
            "measurements": self._health_measurements,
            "settings": self._health_settings,
            "scanned": self._health_scanned,
        }

    def _save_battery_health(self) -> None:
        # Ein Core-Neustart entlädt die Integration nicht. Das geplante Speichern holt
        # Home Assistant beim Herunterfahren nach.
        if self._health_loaded:
            self._health_store.async_delay_save(self._health_data, _SAVE_DELAY_S)

    async def _async_save_battery_health(self) -> None:
        """Sofort speichern, beim Entladen der Integration."""
        if not self._health_loaded:
            return
        try:
            await self._health_store.async_save(self._health_data())
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Batteriegesundheit: Speichern fehlgeschlagen: %s", err)

    def _tick_battery_health(
        self, now: datetime, soc: float, battery_w: float, counter_kwh: float | None
    ) -> None:
        """Takt einrechnen. Ein Fehler hier darf die Regelung nicht anhalten."""
        if not self._health_loaded:
            return
        try:
            done = self._health_detector.update(
                now, soc, battery_w, max_gap=self.update_interval * 3,
                capacity_kwh=float(self._params.battery_capacity_kwh), counter_kwh=counter_kwh,
            )
            if done is not None:
                done |= self._health_probe(now)
                if self._health_temps:
                    done["temp_min"] = min(self._health_temps)
                    done["temp_max"] = max(self._health_temps)
                self._health_measurements = merge_measurements(self._health_measurements, [done])
                self._log(f"Batteriegesundheit: {done['capacity_kwh']:.2f} kWh gemessen ({done['kind']})")
                self._save_battery_health()
            if self._health_detector.depth < _PROBE_DEPTH:
                self._health_temps = []
                self._health_probed = None
            elif self._health_probed is None or now - self._health_probed >= _PROBE_EVERY:
                self._health_probe(now)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Batteriegesundheit: Takt verworfen: %s", err)

    def _health_probe(self, now: datetime) -> dict[str, Any]:
        """Zelltemperaturen merken, Ladezyklen und gemeldeten SOH zurückgeben."""
        self._health_probed = now
        cycles: list[float] = []
        soh: list[float] = []
        for pack in self._audit_plant().get("packs") or []:
            entities = pack.get("entities") or {}
            for key in ("tempMin", "tempMax"):
                self._health_temps += self._health_value(entities.get(key))
            cycles += self._health_value(entities.get("cycles"))
            for module in pack.get("modules") or []:
                soh += self._health_value((module.get("entities") or {}).get("sohReported"))
        return {"cycles": max(cycles, default=None), "soh": min(soh, default=None)}

    def _health_value(self, entity_id: Any) -> list[float]:
        state = self._audit_state(entity_id)
        try:
            return [] if state is None else [round(float(state.state), 1)]
        except (TypeError, ValueError):
            return []

    def start_battery_health_scan(self) -> bool:
        """Rückblick im Hintergrund starten. ``False``, wenn er schon läuft."""
        if self._health_scanning or not self._health_loaded:
            return False
        self._health_scanning = True
        self._health_scan_failed = False
        self._create_background_task(self._async_scan_battery_health(), "e3dc_maestro_battery_health")
        return True

    async def _async_scan_battery_health(self) -> None:
        try:
            found = await self._async_health_history()
            self._health_measurements = replace_history(self._health_measurements, found)
            self._health_scanned = dt_util.now().isoformat(timespec="seconds")
            self._save_battery_health()
        except Exception as err:  # noqa: BLE001
            self._health_scan_failed = True
            _LOGGER.warning("Batteriegesundheit: Rückblick fehlgeschlagen: %s", err)
        finally:
            self._health_scanning = False

    def _health_source_ids(self) -> list[tuple[str, str, str]]:
        """Ladestand, Lade- und Entladezähler: erst die Quellsensoren, dann die von Maestro."""
        opts = self.entry.options
        registry = er.async_get(self.hass)
        own = [
            registry.async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_{key}")
            for key in ("current_soc", "charged_today", "discharged_today")
        ]
        source = [
            opts.get(key) for key in (
                CONF_SOC_SENSOR, CONF_BATTERY_CHARGED_TODAY_SENSOR, CONF_BATTERY_DISCHARGED_TODAY_SENSOR
            )
        ]
        return [(a, b, c) for a, b, c in (source, own) if a and b and c]

    async def _async_health_history(self) -> list[dict[str, Any]]:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        now = dt_util.utcnow()
        found: list[dict[str, Any]] = []
        for soc, charged, discharged in self._health_source_ids():
            raw = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period, self.hass, now - _LOOKBACK, now, {soc, charged, discharged},
                "hour", {"energy": "kWh"}, {"min", "max", "change"},
            )
            raw = raw or {}
            rows = hour_rows(
                raw.get(soc) or [], raw.get(charged) or [], raw.get(discharged) or [], _row_to_utc
            )
            found = merge_measurements(
                found, measurements_from_hours(rows, float(self._params.battery_capacity_kwh))
            )
        return found

    def set_battery_health_settings(self, raw: dict[str, Any]) -> None:
        self._health_settings = clean_settings(raw)
        self._save_battery_health()

    def set_battery_health_excluded(self, measurement_id: str, excluded: bool) -> bool:
        """Messung aus der Auswertung nehmen oder zurückholen. ``False``, wenn es sie nicht gibt."""
        hit = next((m for m in self._health_measurements if m["id"] == measurement_id), None)
        if hit is None:
            return False
        hit["excluded"] = excluded
        self._save_battery_health()
        return True

    def battery_health_payload(self) -> dict[str, Any]:
        settings = self._health_settings
        return {
            "loaded": self._health_loaded,
            "scanning": self._health_scanning,
            "scan_failed": self._health_scan_failed,
            "scanned": self._health_scanned,
            "settings": settings,
            "measurements": self._health_measurements,
            "result": assess(self._health_measurements, settings["rated_kwh"], settings["warranty_pct"]),
        }
