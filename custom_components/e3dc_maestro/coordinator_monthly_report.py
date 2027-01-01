"""Monatsbericht: Tagesjournal, Speicher und Monatslauf (coordinator mixin)."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AI_REPORT_ENABLED,
    CONF_AI_REPORT_ENTITY,
    CONF_PRICE_SENSOR,
    CONF_TARIFF_MODE,
    DOMAIN,
    TARIFF_MODE_DYNAMIC,
)
from .consumption_stats import _row_to_utc
from .control_engine import effective_reserve
from .energy_analysis import (
    build_analysis,
    build_prompt,
    build_structure,
    clean_answer,
    edit_prompt,
    render,
    tariff_difference,
)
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
from .pv_bias import accuracy
from .spot_history import async_price_sensor_history

_LOGGER = logging.getLogger(__name__)

KEEP_REPORTS = 24
SELECTABLE_MONTHS = 13
_RUN_HOUR = 6
_JOURNAL_SAVE_EVERY = timedelta(minutes=15)
_RETRY_ERROR = timedelta(hours=1)
_RETRY_NO_DATA = timedelta(days=1)
_AI_DOMAIN = "ai_task"
_AI_SERVICE = "generate_data"
_AI_TIMEOUT_S = 180


class AiReportError(Exception):
    """KI-Bericht nicht erstellt. ``code`` geht ans Panel."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class CoordinatorMonthlyReportMixin:
    def _init_monthly_report(self, hass: Any, entry_id: str) -> None:
        self._monthly_store: Store = Store(
            hass, version=1, key=f"{DOMAIN}.monthly_report.{entry_id}"
        )
        self.monthly_reports: dict[str, dict[str, Any]] = {}
        self._report_journal: dict[str, dict[str, Any]] = {}
        self._monthly_loaded: bool = False
        self._monthly_lock = asyncio.Lock()
        self._ai_lock = asyncio.Lock()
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
        month = shift_month(month_of(now.date()), -1)
        report = None
        try:
            report = await self.async_monthly_report_run(month)
            self._monthly_retry_at = None if report else now + _RETRY_NO_DATA
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Monatsbericht fehlgeschlagen: %s", err)
            self._monthly_retry_at = now + _RETRY_ERROR
        finally:
            self._monthly_auto_pending = False
        if report and self.ai_report_enabled():
            # Der Zahlenbericht steht schon. Scheitert die KI, bleibt er unverändert.
            lang = "de" if str(self.hass.config.language or "de").startswith("de") else "en"
            try:
                await self.async_ai_report_run(month, lang)
            except AiReportError as err:
                _LOGGER.warning("KI-Bericht nicht erstellt: %s", err)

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
            soc = await self._async_month_soc(start, end)
            report["analysis"] = build_analysis(
                report, series, soc, tz, self._analysis_context(month, now)
            )
            # Unveränderte Fakten: der bezahlte KI-Text gilt weiter.
            old = self.monthly_reports.get(month) or {}
            if old.get("ai") and old.get("analysis") == report["analysis"]:
                report["ai"] = old["ai"]
            self.monthly_reports[month] = report
            for old in sorted(self.monthly_reports)[:-KEEP_REPORTS]:
                del self.monthly_reports[old]
            await self._async_save_monthly_report()
            return report

    async def _async_month_soc(self, start: datetime, end: datetime) -> dict[datetime, float]:
        """Stündlicher Akkustand (%) aus der Langzeitstatistik."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        entity_id = er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{self.entry.entry_id}_current_soc"
        )
        if entity_id is None:
            return {}
        raw = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, {entity_id}, "hour", None, {"mean"}
        )
        hours = {
            _row_to_utc(row.get("start")): row.get("mean")
            for row in (raw or {}).get(entity_id) or []
        }
        return {h: float(v) for h, v in hours.items() if h is not None and v is not None}

    def _analysis_context(self, month: str, now: datetime) -> dict[str, Any]:
        """Stand von heute. Für ältere Monate nur die Akkugröße."""
        context: dict[str, Any] = {"capacity_kwh": self._params.battery_capacity_kwh}
        if month < shift_month(month_of(now.date()), -1):
            return context
        if self.data and "state" in self.data:
            context["reserve"] = effective_reserve(self.data["state"], self._params, now)[0]
        forecast = accuracy(self._pv_bias_samples, now.astimezone(timezone.utc))
        context |= {
            "wape_raw": forecast["wape_raw"],
            "wape_corrected": forecast["wape_corrected"],
            "correction_on": self.pv_bias_correction_enabled(),
            "tariff_diff": tariff_difference(self.tariff_replay_result),
        }
        modules = self.soh_forecast.modules if self.soh_forecast else []
        if modules:
            worst = min(modules, key=lambda m: m.soh_pct)
            context["soh"] = worst.soh_pct
            if not worst.insufficient_history and worst.rate_pct_per_year < 0:
                context["soh_loss"] = -worst.rate_pct_per_year
        best = self.sizing_analysis.recommended_economic if self.sizing_analysis else None
        if best is not None and best.payback_years is not None:
            context["expansion"] = {
                "battery": best.battery_kwh,
                "pv": best.pv_kwp,
                "cost": best.investment_eur,
                "saving": best.savings_eur_per_year,
                "years": best.payback_years,
            }
        return context

    def ai_report_enabled(self) -> bool:
        return self.entry.options.get(CONF_AI_REPORT_ENABLED) is True

    async def _async_ask_ai(
        self, instructions: str, structure: dict[str, Any], task_name: str = "E3DC Maestro Monatsbericht"
    ) -> Any:
        data: dict[str, Any] = {
            "task_name": task_name,
            "instructions": instructions,
            "structure": structure,
        }
        entity_id = self.entry.options.get(CONF_AI_REPORT_ENTITY)
        if isinstance(entity_id, str) and entity_id.startswith(f"{_AI_DOMAIN}."):
            data["entity_id"] = entity_id
        try:
            async with asyncio.timeout(_AI_TIMEOUT_S):
                response = await self.hass.services.async_call(
                    _AI_DOMAIN, _AI_SERVICE, data, blocking=True, return_response=True
                )
        except TimeoutError as err:
            raise AiReportError("ai_failed", "timeout") from err
        except Exception as err:  # noqa: BLE001
            raise AiReportError("ai_failed", str(err)) from err
        return (response or {}).get("data")

    async def async_ai_report_run(self, month: str, lang: str) -> None:
        """KI-Text schreiben, prüfen und zum Bericht speichern.

        Entwurf, dann Überarbeitung. Fehler gehen einmal zurück an die KI. Gespeichert
        wird nur Text, der die Prüfung ohne Fehler besteht.
        """
        if not self.ai_report_enabled():
            raise AiReportError("ai_disabled")
        if not self.hass.services.has_service(_AI_DOMAIN, _AI_SERVICE):
            raise AiReportError("ai_unavailable")
        if self._ai_lock.locked():
            raise AiReportError("ai_busy")
        async with self._ai_lock:
            report = self.monthly_reports.get(month)
            if report is None or not report.get("analysis"):
                report = await self.async_monthly_report_run(month)
            if report is None:
                raise AiReportError("no_data")
            analysis = report["analysis"]
            prompt = build_prompt(report, lang)
            structure = build_structure(analysis, lang)
            texts, errors = clean_answer(await self._async_ask_ai(prompt, structure), analysis, lang)
            best = None if errors else texts
            for _attempt in range(2):
                try:
                    answer = await self._async_ask_ai(
                        edit_prompt(prompt, texts, errors, lang), structure
                    )
                except AiReportError:
                    if best is None:
                        raise
                    break
                texts, errors = clean_answer(answer, analysis, lang)
                if not errors:
                    best = texts
                if best is not None:
                    break
            if best is None:
                _LOGGER.debug("KI-Bericht verworfen: %s", errors)
                raise AiReportError("ai_invalid", "; ".join(errors))
            current = self.monthly_reports.get(month)
            if current is None or current.get("analysis") != analysis:
                raise AiReportError("ai_failed", "report changed")
            current["ai"] = {
                "lang": lang,
                "created": dt_util.now().isoformat(timespec="seconds"),
                "texts": best,
            }
            await self._async_save_monthly_report()

    def selectable_report_months(self) -> list[str]:
        """Laufender Monat und die zwölf davor, neuester zuerst."""
        current = month_of(dt_util.now().date())
        return [shift_month(current, -i) for i in range(SELECTABLE_MONTHS)]

    def _report_view(self, report: dict[str, Any], lang: str) -> dict[str, Any]:
        return {
            **report,
            "text": report_text(report, lang),
            "ai": render(report),
            "prompt": build_prompt(report, lang) if report.get("analysis") else None,
        }

    def monthly_report_payload(self, lang: str) -> dict[str, Any]:
        lang = lang if lang in ("de", "en") else "de"
        return {
            "ai": {
                "enabled": self.ai_report_enabled(),
                "available": self.hass.services.has_service(_AI_DOMAIN, _AI_SERVICE),
                "running": self._ai_lock.locked(),
                "entity": self.entry.options.get(CONF_AI_REPORT_ENTITY),
                "entities": [
                    {"id": state.entity_id, "name": state.name}
                    for state in self.hass.states.async_all(_AI_DOMAIN)
                ],
            },
            "months": sorted(
                {*self.selectable_report_months(), *self.monthly_reports}, reverse=True
            ),
            "reports": {
                month: self._report_view(report, lang)
                for month, report in self.monthly_reports.items()
            },
        }
