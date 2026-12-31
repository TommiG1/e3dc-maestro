"""Audit: Messwerte sammeln, im Hintergrund rechnen, Ergebnis speichern (coordinator mixin)."""
from __future__ import annotations

import logging
import re
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .audit import run_audit
from .audit_base import YEAR_DAYS, AuditInput, same_setting
from .audit_more import FORECAST_KEYS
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
    DEFAULT_SIZING_ELECTRICITY_PRICE,
    DEFAULT_SIZING_FEED_IN_PRICE,
    DEFAULT_SIZING_ROUND_TRIP_EFFICIENCY,
    DOMAIN,
    TARIFF_MODE_DYNAMIC,
)
from .consumption_stats import _row_to_utc
from .coordinator_tariff_replay import build_current_spec
from .modul3 import parse_modul3_profile
from .pv_bias import accuracy as pv_accuracy
from .pv_snow import snow_since
from .spot_history import async_price_sensor_history
from .tariff_replay import hourly_prices

_LOGGER = logging.getLogger(__name__)

# Das zweite Jahr dient nur der Gegenprobe.
_HISTORY_DAYS = 2 * YEAR_DAYS
_RECENT_DAYS = 30
# Einstellungen, in denen eine Entität steht
_LINK_KEY = re.compile(r"_(sensor|entity|sensor_day[23])$")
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


_KEEP_APPLIED = 20
# Vorgaben für Optionen, die ohne Eintrag trotzdem einen Wert haben
_OPTION_DEFAULTS = {
    "sizing_electricity_price_eur_kwh": DEFAULT_SIZING_ELECTRICITY_PRICE,
    "sizing_feed_in_price_eur_kwh": DEFAULT_SIZING_FEED_IN_PRICE,
}


class AuditApplyError(Exception):
    """Änderung nicht übernommen. ``code`` geht ans Panel."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class CoordinatorAuditMixin:
    def _init_audit(self, hass: Any, entry_id: str) -> None:
        self._audit_store: Store = Store(hass, version=1, key=f"{DOMAIN}.audit.{entry_id}")
        self.audit_result: dict[str, Any] | None = None
        self.audit_running: bool = False
        self.audit_progress: int = 0
        self.audit_error: str | None = None
        # Aus dem Audit übernommene Änderungen mit den Werten davor, neueste zuerst
        self.audit_applied: list[dict[str, Any]] = []

    async def _async_load_audit(self) -> None:
        try:
            data = await self._audit_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Audit: Laden fehlgeschlagen: %s", err)
            return
        if not isinstance(data, dict):
            return
        applied = data.get("applied")
        if isinstance(applied, list):
            self.audit_applied = [a for a in applied if isinstance(a, dict)]
        result = data.get("result")
        if isinstance(result, dict) and isinstance(result.get("checks"), list):
            self.audit_result = result

    async def _async_save_audit(self) -> None:
        await self._audit_store.async_save({"result": self.audit_result, "applied": self.audit_applied})

    def _audit_current(self, key: str) -> Any:
        """Eingestellter Wert von jetzt, ohne die Automatik."""
        if hasattr(self._params, key):
            return getattr(self._params, key)
        return self.entry.options.get(key, _OPTION_DEFAULTS.get(key))

    def _audit_wanted(self, ref: str) -> dict[str, Any]:
        """Offene Änderungen eines Befunds. Die Werte kommen nur aus dem gespeicherten Ergebnis."""
        kind, _, item = ref.partition(":")
        rows, field = {"step": ("steps", "changes"), "check": ("checks", "fix")}.get(kind, ("", ""))
        for row in (self.audit_result or {}).get(rows) or []:
            if row.get("id") == item:
                wanted = row.get(field) or {}
                return {k: v for k, v in wanted.items() if not same_setting(self._audit_current(k), v)}
        return {}

    def _audit_write(self, values: dict[str, Any]) -> bool:
        """Einstellungen schreiben wie die Schalter und Regler. ``True``, wenn Maestro neu lädt."""
        from .panel_options import apply_panel_options  # lazy: Panel importiert den Koordinator-Stack

        stored = {k: v for k, v in values.items() if not hasattr(self._params, k)}
        for key, value in values.items():
            if key not in stored:
                self.update_param(key, value)
        self.async_update_listeners()
        if stored:
            return bool(apply_panel_options(self.hass, stored).get("reloaded"))
        self._create_background_task(self.async_request_refresh(), "e3dc_maestro_refresh")
        return False

    async def async_apply_audit(self, ref: str, expected: dict[str, Any]) -> bool:
        """Einen Befund übernehmen. ``expected`` sind die Werte, die im Dialog als heutige standen."""
        from .panel_options import option_errors

        new = self._audit_wanted(ref)
        if not new:
            raise AuditApplyError("nothing")
        old = {k: self._audit_current(k) for k in new}
        if set(expected) != set(new) or any(not same_setting(old[k], expected[k]) for k in new):
            raise AuditApplyError("changed")
        if option_errors(self.hass, new):
            raise AuditApplyError("invalid")
        old = {k: bool(v) if isinstance(new[k], bool) else v for k, v in old.items()}
        now = dt_util.now()
        record = {"id": f"{now.timestamp():.6f}", "ref": ref, "at": now.isoformat(), "old": old, "new": new}
        before = self.audit_applied
        # Erst merken, dann schreiben: Ein Neuladen darf den Weg zurück nicht verlieren.
        self.audit_applied = [record, *before][:_KEEP_APPLIED]
        await self._async_save_audit()
        try:
            return self._audit_write(new)
        except Exception:
            self.audit_applied = before
            await self._async_save_audit()
            raise

    async def async_undo_audit(self, record_id: str) -> bool:
        """Die Werte von vor der Übernahme zurückschreiben."""
        record = next((a for a in self.audit_applied if a.get("id") == record_id), None)
        if record is None:
            raise AuditApplyError("nothing")
        if any(not same_setting(self._audit_current(k), v) for k, v in record["new"].items()):
            raise AuditApplyError("changed")
        before = self.audit_applied
        self.audit_applied = [a for a in before if a is not record]
        await self._async_save_audit()
        try:
            return self._audit_write(record["old"])
        except Exception:
            self.audit_applied = before
            await self._async_save_audit()
            raise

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
            await self._async_save_audit()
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

        full_plant = self._audit_plant()
        plant = full_plant.get("entities") or {}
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
        prices = prices or self._audit_fixed_prices(records)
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
            facts=await self._async_audit_facts(now, full_plant),
        )

    def _audit_fixed_prices(self, records: list[Any]) -> dict[datetime, float] | None:
        """Stundenpreise aus Festpreis und Modul 3, damit günstige Zeiten in der Rechnung zählen."""
        opts = self.entry.options
        profile = parse_modul3_profile(opts)
        if not profile.enabled or opts.get(CONF_TARIFF_MODE) == TARIFF_MODE_DYNAMIC or not records:
            return None
        spec = build_current_spec(
            dict(opts), base_fee=0.0, markup_fallback=0.0, use_actual=False, vat_percent=0.0
        )
        hours = [r.timestamp for r in records]
        prices = hourly_prices(spec, hours, {}, profile, self._tariff_replay_tz())[0]
        # Ohne Unterschied, etwa bei leeren Modul-3-Preisen, sähe jede Netzladung wie ein Verlust aus.
        return dict(zip(hours, prices, strict=True)) if max(prices) - min(prices) > 0.001 else None

    async def _async_audit_facts(self, now: datetime, plant: dict[str, Any]) -> dict[str, Any]:
        """Was außer Einstellungen und Stundenwerten noch bekannt ist. Lücken bleiben Lücken."""
        opts = self.entry.options
        links: dict[str, bool] = {}
        curves: dict[str, bool] = {}
        for key, value in opts.items():
            if not (_LINK_KEY.search(key) and isinstance(value, str) and value):
                continue
            state = self._audit_state(value)
            links[key] = state is not None
            if key in FORECAST_KEYS and state is not None:
                curves[key] = any(isinstance(v, (list, dict)) and len(v) >= 8 for v in state.attributes.values())

        since = snow_since(dict(opts))
        soh = getattr(self, "soh_forecast", None)
        auto = getattr(self, "_auto_result", None)
        sizing = getattr(getattr(self, "sizing_analysis", None), "recommended_economic", None)
        controls = {
            key: state.state == "on"
            for key, entity_id in ((plant.get("controls") or {}).get("general") or {}).items()
            if (state := self._audit_state(entity_id)) is not None
        }
        temps = [
            value
            for pack in plant.get("packs") or []
            for key in ("tempMax", "tempMin")
            if (value := self._audit_device_value((pack.get("entities") or {}).get(key), {"°C": 1.0})) is not None
        ]
        samples = list(getattr(self, "_pv_bias_samples", []))
        soc = await self._async_audit_soc(now)
        return {
            "links": links,
            "curves": curves,
            "samples": samples,
            "accuracy": pv_accuracy(samples, dt_util.as_utc(now)) if samples else None,
            "snow_days": (now - since).total_seconds() / 86400 if since else None,
            "tariff": getattr(self, "tariff_replay_result", None),
            "auto": {"savings": auto.estimated_savings_eur} if auto is not None and not auto.fallback else None,
            "soh": [
                {
                    "soh": m.soh_pct,
                    "rate": None if m.insufficient_history else m.rate_pct_per_year,
                    "eta": m.eta_80_iso,
                }
                for m in (soh.modules if soh else [])
            ],
            "sizing": None
            if sizing is None
            else {
                "battery": sizing.battery_kwh, "pv": sizing.pv_kwp, "cost": sizing.investment_eur,
                "saving": sizing.savings_eur_per_year, "years": sizing.payback_years,
            },
            "controls": controls,
            "temps": temps,
            "manual": {
                "force": bool(getattr(self, "force_discharge", False)),
                "lock": bool(getattr(self, "discharge_lock", False)),
                "paused": getattr(self, "regelung_pause_until", None) is not None,
            },
            "sent": self._audit_sent(plant.get("entities") or {}),
            "soc": soc,
            "storm": await self._async_audit_storm(now, soc),
            "phase_changes": await self._async_audit_phases(now),
        }

    def _audit_sent(self, entities: dict[str, str]) -> dict[str, Any]:
        """Zuletzt gesendete Ladegrenze neben dem, was der E3DC gerade meldet."""
        limits_on = self._audit_state(entities.get("limitsOn"))
        device = None
        if limits_on is not None and limits_on.state == "on":
            device = self._audit_device_value(entities.get("limitCharge"), {"W": 1.0, "kW": 1000.0})
        return {
            "failures": int(getattr(self, "_consecutive_rscp_failures", 0)),
            "wanted_w": getattr(self, "_last_sent_charge_limit", None),
            "device_w": device,
        }

    def _audit_own_entity(self, key: str) -> str | None:
        return er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_{key}")

    async def _async_audit_soc(self, now: datetime) -> dict[datetime, float]:
        """Akkustand je Stunde aus der Langzeitstatistik."""
        entity_id = self._audit_own_entity("current_soc")
        stats = await self._async_audit_stats([entity_id], now - timedelta(days=YEAR_DAYS), now, "mean")
        return stats.get(entity_id or "", {})

    async def _async_audit_history(self, entity_id: str | None, start: datetime) -> list[Any]:
        """Zustandswechsel, soweit der Recorder sie noch aufhebt."""
        if not entity_id:
            return []
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.history import state_changes_during_period

        found = await get_instance(self.hass).async_add_executor_job(
            partial(state_changes_during_period, self.hass, start, entity_id=entity_id, no_attributes=True)
        )
        return list((found or {}).get(entity_id) or [])

    async def _async_audit_phases(self, now: datetime) -> dict[str, float] | None:
        rows = await self._async_audit_history(self._audit_own_entity("phase"), now - timedelta(days=7))
        states = [r for r in rows if r.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)]
        if len(states) < 2:
            return None
        count = sum(a.state != b.state for a, b in zip(states, states[1:], strict=False))
        return {"count": count, "days": (now - states[0].last_changed).total_seconds() / 86400}

    async def _async_audit_storm(self, now: datetime, soc: dict[datetime, float]) -> dict[str, Any] | None:
        """Warnungen ab der eingestellten Stufe und der Ladestand, als die letzte begann."""
        rows = await self._async_audit_history(
            self.entry.options.get(CONF_STORM_WARNING_SENSOR), now - timedelta(days=_RECENT_DAYS)
        )
        level = float(self._active_params.storm_min_level)
        count, before, last, first = 0, False, None, None
        for row in rows:
            try:
                active = float(row.state) >= level
            except (TypeError, ValueError):
                continue
            first = first or row.last_changed
            if active and not before:
                count, last = count + 1, row.last_changed
            before = active
        if first is None:
            return None
        hour = dt_util.as_utc(last).replace(minute=0, second=0, microsecond=0) if last else None
        days = (now - first).total_seconds() / 86400
        return {"count": count, "days": min(days, float(_RECENT_DAYS)), "soc": soc.get(hour) if hour else None}

    def _audit_plant(self) -> dict[str, Any]:
        from .panel import _rscp_plant  # lazy: panel importiert den Koordinator-Stack

        try:
            return dict(_rscp_plant(self.hass, er.async_get(self.hass)))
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
            "result": audit_view(self.audit_result, lang, self._audit_current, self.audit_applied)
            if self.audit_result
            else None,
        }
