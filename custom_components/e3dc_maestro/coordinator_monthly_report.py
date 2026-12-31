"""Monatsbericht: Tagesjournal, Speicher und Monatslauf (coordinator mixin)."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_PRICE_SENSOR, CONF_TARIFF_MODE, DOMAIN, TARIFF_MODE_DYNAMIC
from .consumption_stats import _row_to_utc
from .monthly_report import (
    SERIES_SENSORS,
    build_report,
    is_month,
    journal_tick,
    month_bounds,
    month_of,
    prune_journal,
    report_text,
    shift_month,
)
from .spot_history import async_price_sensor_history

_LOGGER = logging.getLogger(__name__)

KEEP_REPORTS = 24
SELECTABLE_MONTHS = 13
_RUN_HOUR = 6
_JOURNAL_SAVE_EVERY = timedelta(minutes=15)
_RETRY_ERROR = timedelta(hours=1)
_RETRY_NO_DATA = timedelta(days=1)


class CoordinatorMonthlyReportMixin:
    def _init_monthly_report(self, hass: Any, entry_id: str) -> None:
        self._monthly_store: Store = Store(
            hass, version=1, key=f"{DOMAIN}.monthly_report.{entry_id}"
        )
        self.monthly_reports: dict[str, dict[str, Any]] = {}
        self._report_journal: dict[str, dict[str, Any]] = {}
        self._monthly_loaded: bool = False
        self._monthly_lock = asyncio.Lock()
        self._monthly_auto_pending: bool = False
        self._monthly_retry_at: datetime | None = None
        self._journal_saved_at: datetime | None = None

    async def _async_load_monthly_report(self) -> None:
        if self._monthly_loaded:
            return
        try:
            data = await self._monthly_store.async_load()
        except Exception as err:  # noqa: BLE001
            # Nicht als geladen markieren: ein Speichern würde sonst alles überschreiben.
            _LOGGER.warning("Monatsbericht: Laden fehlgeschlagen: %s", err)
            return
        self._monthly_loaded = True
        if not isinstance(data, dict):
            return
        reports = data.get("reports")
        if isinstance(reports, dict):
            self.monthly_reports = {
                m: r for m, r in reports.items() if is_month(m) and isinstance(r, dict)
            }
        journal = data.get("journal")
        if isinstance(journal, dict):
            self._report_journal = prune_journal(journal, dt_util.now().date())

    async def _async_save_monthly_report(self) -> None:
        if not self._monthly_loaded:
            return
        try:
            await self._monthly_store.async_save(
                {"reports": self.monthly_reports, "journal": self._report_journal}
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Monatsbericht: Speichern fehlgeschlagen: %s", err)

    async def _async_tick_monthly_report(
        self, now: datetime, phase: str, interval_h: float | None, grid_to_battery_kwh: float
    ) -> None:
        """Takt ins Tagesjournal buchen und den Bericht des Vormonats anstoßen."""
        if not self._monthly_loaded:
            return
        day = now.date().isoformat()
        if day not in self._report_journal:
            self._report_journal = prune_journal(self._report_journal, now.date())
        journal_tick(self._report_journal, day, phase, interval_h or 0.0, grid_to_battery_kwh)
        if self._journal_saved_at is None or now - self._journal_saved_at >= _JOURNAL_SAVE_EVERY:
            self._journal_saved_at = now
            await self._async_save_monthly_report()
        if self._monthly_report_due(now):
            self._monthly_auto_pending = True
            self._create_background_task(
                self._async_auto_monthly_report(now), "e3dc_maestro_monthly_report"
            )

    def _monthly_report_due(self, now: datetime) -> bool:
        if self._monthly_auto_pending:
            return False
        if self._monthly_retry_at is not None and now < self._monthly_retry_at:
            return False
        if now.day == 1 and now.hour < _RUN_HOUR:
            return False
        report = self.monthly_reports.get(shift_month(month_of(now.date()), -1))
        return report is None or bool(report.get("partial"))

    async def _async_auto_monthly_report(self, now: datetime) -> None:
        try:
            report = await self.async_monthly_report_run(shift_month(month_of(now.date()), -1))
            self._monthly_retry_at = None if report else now + _RETRY_NO_DATA
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Monatsbericht fehlgeschlagen: %s", err)
            self._monthly_retry_at = now + _RETRY_ERROR
        finally:
            self._monthly_auto_pending = False

    def _report_sensor_ids(self) -> dict[str, str]:
        registry = er.async_get(self.hass)
        ids: dict[str, str] = {}
        for key, sensor in SERIES_SENSORS.items():
            entity_id = registry.async_get_entity_id(
                "sensor", DOMAIN, f"{self.entry.entry_id}_{sensor}"
            )
            if entity_id is not None:
                ids[key] = entity_id
        return ids

    async def _async_month_series(
        self, ids: dict[str, str], start: datetime, end: datetime
    ) -> dict[str, dict[datetime, float]]:
        """Stündliche Zuwächse der Tageszähler aus der Langzeitstatistik."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        raw = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            set(ids.values()),
            "hour",
            {"energy": "kWh"},
            {"change"},
        )
        series: dict[str, dict[datetime, float]] = {}
        for key, entity_id in ids.items():
            hours: dict[datetime, float] = {}
            for row in (raw or {}).get(entity_id) or []:
                hour = _row_to_utc(row.get("start"))
                change = row.get("change")
                if hour is not None and change is not None:
                    hours[hour] = max(0.0, float(change))
            series[key] = hours
        return series

    async def async_monthly_report_run(self, month: str) -> dict[str, Any] | None:
        """Bericht rechnen und speichern. ``None``, wenn Messwerte fehlen."""
        async with self._monthly_lock:
            now = dt_util.now()
            tz = self._tariff_replay_tz()
            ids = self._report_sensor_ids()
            if not ids:
                return None
            start, end = month_bounds(month, tz)
            series = await self._async_month_series(ids, start, end)
            previous = await self._async_month_series(
                ids, *month_bounds(shift_month(month, -1), tz)
            )
            year_ago = await self._async_month_series(
                ids, *month_bounds(shift_month(month, -12), tz)
            )
            opts = self.entry.options
            sensor_id = opts.get(CONF_PRICE_SENSOR)
            prices = None
            if opts.get(CONF_TARIFF_MODE) == TARIFF_MODE_DYNAMIC and isinstance(sensor_id, str) and sensor_id:
                prices = await async_price_sensor_history(self.hass, sensor_id, start, end)
            report = build_report(
                month,
                series,
                tz,
                now,
                previous=previous,
                year_ago=year_ago,
                prices=prices,
                forecast_samples=self._pv_bias_samples,
                journal=self._report_journal,
            )
            if report is None:
                return None
            self.monthly_reports[month] = report
            for old in sorted(self.monthly_reports)[:-KEEP_REPORTS]:
                del self.monthly_reports[old]
            await self._async_save_monthly_report()
            return report

    def selectable_report_months(self) -> list[str]:
        """Laufender Monat und die zwölf davor, neuester zuerst."""
        current = month_of(dt_util.now().date())
        return [shift_month(current, -i) for i in range(SELECTABLE_MONTHS)]

    def monthly_report_payload(self, lang: str) -> dict[str, Any]:
        return {
            "months": sorted(
                {*self.selectable_report_months(), *self.monthly_reports}, reverse=True
            ),
            "reports": {
                month: {**report, "text": report_text(report, lang)}
                for month, report in self.monthly_reports.items()
            },
        }
