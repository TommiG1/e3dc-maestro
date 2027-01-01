"""Servicefall-Mappe: Werte sammeln, Dokument bereithalten, Text auf Wunsch von der KI (coordinator mixin)."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import uuid4

from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .battery_sizing import SizingDataLoader
from .const import CONF_GRID_POWER_INVERT, E3DC_RSCP_DOMAIN
from .coordinator_audit import _POWER_SENSORS
from .coordinator_monthly_report import AiReportError
from .decision_log import before_day, first_entry, limits_on_day, on_day
from .service_case import (
    CASES,
    MAX_LETTER,
    MAX_NOTE,
    CaseInput,
    ai_prompt,
    ai_text,
    build_case,
    recent_settings,
    render_page,
)
from .service_case_probe import (
    GROUPS,
    OVERVIEW_DAYS,
    SIMILAR_DAYS,
    ProbeInput,
    ProbeRun,
    evidence,
)

_LOGGER = logging.getLogger(__name__)
_YIELD_DAYS = 800
_ENERGY_DAYS = 30
_KEEP_DOCS = 5
_PACK_UNITS = {"soh": "%", "cycles": None, "voltage": "V", "tempMax": "°C", "tempMin": "°C"}


class CoordinatorServiceCaseMixin:
    def _init_service_case(self) -> None:
        # Nur im Speicher: Die Mappe wird gedruckt, nicht aufgehoben.
        self._service_cases: dict[str, dict[str, Any]] = {}

    async def async_service_case(self, case: str, day: str, note: str, lang: str) -> dict[str, Any]:
        """Mappe bauen und unter einer Kennung für die Druckseite merken."""
        when = date.fromisoformat(day)
        if case not in CASES or when > dt_util.now().date():
            raise ValueError("invalid case or day")
        doc = build_case(await self._async_case_input(case, when), case, note, lang)
        doc_id = uuid4().hex
        self._service_cases[doc_id] = {"doc": doc, "letter": doc["letter"], "hide": [], "add": [], "note": note.strip()[:MAX_NOTE]}
        while len(self._service_cases) > _KEEP_DOCS:
            self._service_cases.pop(next(iter(self._service_cases)))
        return {**doc, "id": doc_id, "ai": self._ai_ready(), "prompt": ai_prompt(doc, note)}

    def service_case_select(self, doc_id: str, letter: str, hide: list[str], add: list[str] | None = None) -> bool:
        """Bearbeitetes Anschreiben, abgewählte Abschnitte und gewählte Belege für die Druckseite übernehmen."""
        item = self._service_cases.get(doc_id)
        if item is None:
            return False
        item["letter"], item["hide"], item["add"] = letter[:MAX_LETTER], list(hide), list(add or [])
        return True

    def service_case_page(self, doc_id: str) -> str | None:
        item = self._service_cases.get(doc_id)
        if item is None:
            return None
        run = item.get("probe")
        extra = [e for e in run.evidence if e["id"] in item["add"]] if run else []
        doc = {**item["doc"], "sections": [*item["doc"]["sections"], *extra]}
        return render_page(doc, item["letter"], set(item["hide"]))

    def _ai_ready(self) -> bool:
        return bool(self.hass.services.has_service("ai_task", "generate_data"))

    async def async_service_case_ai(self, doc_id: str, prompt: str) -> str:
        """Beschreibung formulieren lassen. ``prompt`` muss dem Text entsprechen, den der Nutzer gesehen hat."""
        item = self._service_cases.get(doc_id)
        if item is None:
            raise AiReportError("expired")
        if not self._ai_ready():
            raise AiReportError("ai_unavailable")
        if self._ai_lock.locked():
            raise AiReportError("ai_busy")
        async with self._ai_lock:
            answer = await self._async_ask_ai(
                prompt,
                {"description": {
                    "description": "Beschreibung" if item["doc"]["lang"] == "de" else "Description",
                    "required": True,
                    "selector": {"text": {"multiline": True}},
                }},
                task_name="E3DC Maestro Servicefall",
            )
        text = ai_text(answer, prompt)
        if text is None:
            raise AiReportError("ai_invalid")
        return text

    # ----------------------------------------------------------- Untersuchung

    async def async_service_case_probe(self, doc_id: str, groups: list[str]) -> dict[str, Any]:
        """Grundbelege rechnen. An die KI geht hier noch nichts."""
        item = self._service_cases.get(doc_id)
        if item is None:
            raise AiReportError("expired")
        doc, now = item["doc"], dt_util.now()
        day, today = date.fromisoformat(doc["day"]), now.astimezone(self._tariff_replay_tz()).date()
        shape = "%d.%m.%Y" if doc["lang"] == "de" else "%Y-%m-%d"
        run = ProbeRun(
            case=doc["case"], title=doc["title"], day=day, today=today, day_text=day.strftime(shape),
            today_text=today.strftime(shape), note=item["note"], lang=doc["lang"],
            groups=tuple(g for g in GROUPS if g in groups),
        )
        for probe, when in run.base():
            run.add(probe, when, await self._async_probe_section(probe, when, run.lang))
        item["probe"], item["add"] = run, []
        return run.view()

    async def async_service_case_probe_step(self, doc_id: str, answers: list[str]) -> dict[str, Any]:
        """Eine Runde mit der KI und danach die Prüfungen, die sie gewählt hat."""
        item = self._service_cases.get(doc_id)
        run: ProbeRun | None = item.get("probe") if item else None
        if run is None:
            raise AiReportError("expired")
        if run.status == "done":
            return run.view()
        if not self._ai_ready():
            raise AiReportError("ai_unavailable")
        if self._ai_lock.locked():
            raise AiReportError("ai_busy")
        async with self._ai_lock:
            run.reply(answers)
            prompt, structure = run.prompt(), run.structure()
            answer = await self._async_ask_probe(run, prompt, structure)
            claims, errors = run.read(answer)
            if errors:
                # Eine Korrektur. Was danach noch falsch ist, entfällt.
                try:
                    second = await self._async_ask_probe(run, run.fix_prompt(prompt, errors), structure)
                except AiReportError:
                    if not claims:
                        raise
                else:
                    fixed, _rest = run.read(second)
                    if fixed:
                        answer, claims = second, fixed
            if not claims:
                raise AiReportError("ai_invalid", "; ".join(errors))
            for probe, when in run.take(answer, claims):
                run.add(probe, when, await self._async_probe_section(probe, when, run.lang))
        return run.view()

    async def _async_ask_probe(self, run: ProbeRun, prompt: str, structure: dict[str, Any]) -> Any:
        run.sent.append(prompt)
        return await self._async_ask_ai(prompt, structure, task_name="E3DC Maestro Untersuchung")

    async def _async_probe_section(self, probe: str, day: date, lang: str) -> dict[str, Any]:
        """Werte für eine Prüfung laden und auswerten. Ein Fehler gilt als fehlender Wert."""
        inp = self._case_base(day)
        data = ProbeInput(case=inp, log_start=first_entry(self._decision_log))
        try:
            await self._async_probe_load(probe, data)
        except Exception as err:  # noqa: BLE001 — die übrigen Prüfungen sollen weiterlaufen
            _LOGGER.warning("Servicefall: Prüfung %s ohne Werte: %s", probe, err)
        return evidence(data, probe, lang)

    async def _async_probe_load(self, probe: str, data: ProbeInput) -> None:
        inp = data.case
        day, tz = inp.day, inp.tz
        if probe in ("hours", "days", "similar_days"):
            back = {"hours": 0, "days": OVERVIEW_DAYS - 1, "similar_days": SIMILAR_DAYS}[probe]
            inp.hours = await self._async_case_hours(day, tz, back)
        elif probe in ("packs", "modules"):
            self._case_battery(inp)
        elif probe == "energy":
            await self._async_case_energy(inp)
        elif probe == "pv_yield":
            await self._async_case_yield(inp)
        elif probe == "temperature":
            data.temps = await self._async_probe_temps(day, tz)
        elif probe in ("decisions", "commands"):
            # Was zu Tagesbeginn galt, steht im letzten Eintrag davor.
            inp.decisions = [*before_day(self._decision_log, day, tz), *inp.decisions]
            if probe == "commands":
                await self._async_probe_reported(data)

    async def _async_probe_temps(self, day: date, tz: Any) -> dict[tuple[str, str], dict[datetime, float]]:
        ids: dict[tuple[str, str], str] = {}
        for n, pack in enumerate(self._audit_plant().get("packs") or [], 1):
            for key, kind in (("tempMax", "hot"), ("tempMin", "cold")):
                entity_id = (pack.get("entities") or {}).get(key)
                state = self._audit_state(entity_id)
                if state is not None and state.attributes.get("unit_of_measurement") == "°C":
                    ids[str(pack.get("name") or n), kind] = entity_id
        start = datetime.combine(day - timedelta(days=OVERVIEW_DAYS - 1), time(), tz)
        end = datetime.combine(day + timedelta(days=1), time(), tz)
        stats = await self._async_audit_stats(list(ids.values()), start, end, "mean")
        return {key: stats.get(entity_id, {}) for key, entity_id in ids.items()}

    async def _async_probe_reported(self, data: ProbeInput) -> None:
        """Ladegrenze und ihr Schalter, wie die Anlage sie an dem Tag gemeldet hat."""
        entities = self._audit_plant().get("entities") or {}
        day, tz = data.case.day, data.case.tz
        start = datetime.combine(day, time(), tz)
        end = datetime.combine(day + timedelta(days=1), time(), tz)
        state = self._audit_state(entities.get("limitCharge"))
        factor = {"W": 1.0, "kW": 1000.0}.get(str(state.attributes.get("unit_of_measurement"))) if state else None
        if factor:
            for row in await self._async_audit_history(entities["limitCharge"], start):
                try:
                    watts = float(row.state) * factor
                except (TypeError, ValueError):
                    continue
                if row.last_changed < end:
                    data.reported.append((row.last_changed, watts))
        for row in await self._async_audit_history(entities.get("limitsOn"), start):
            if row.state in ("on", "off") and row.last_changed < end:
                data.active.append((row.last_changed, row.state == "on"))

    # ---------------------------------------------------------------- Sammeln

    async def _async_case_input(self, case: str, day: date) -> CaseInput:
        inp = self._case_base(day)
        inp.hours = await self._async_case_hours(day, inp.tz)
        if case == "battery":
            self._case_battery(inp)
            await self._async_case_energy(inp)
        elif case == "pv":
            await self._async_case_yield(inp)
        return inp

    def _case_base(self, day: date) -> CaseInput:
        now = dt_util.now()
        tz = self._tariff_replay_tz()
        params = self._params
        plant = self._audit_plant()
        entities = plant.get("entities") or {}
        log_state = self.hass.states.get(entities["errors"]) if entities.get("errors") else None
        log = log_state.attributes.get("items") if log_state else None
        model, firmware = self._case_device()
        inp = CaseInput(
            day=day, now=now, tz=tz, model=model, firmware=firmware,
            capacity_kwh=params.battery_capacity_kwh, installed_kwp=params.installed_kwp,
            inverter_w=params.inverter_power,
            measured_kwh=self._capacity.measured_kwh(),
            derated=self._case_flag(entities.get("pvDerated")),
            emergency=self._case_flag(entities.get("emergencyPower")),
            device_log=[i for i in log if isinstance(i, dict)] if isinstance(log, list) else None,
            sent=self._audit_sent(entities),
            decisions=on_day(self._decision_log, day, tz),
            settings=recent_settings(self._setting_log, day, tz),
        )
        inp.limits, inp.log_covers, active = limits_on_day(self._decision_log, day, tz, now)
        inp.external = active or bool(self.regelung_aktiv)
        return inp

    def _case_battery(self, inp: CaseInput) -> None:
        inp.packs = [self._case_pack(p) for p in self._audit_plant().get("packs") or []]
        soh = getattr(self, "soh_forecast", None)
        inp.modules = [
            {
                "name": m.name, "pack": m.pack, "soh": m.soh_pct,
                "rate": None if m.insufficient_history else m.rate_pct_per_year,
            }
            for m in (soh.modules if soh else [])
        ]

    async def _async_case_energy(self, inp: CaseInput) -> None:
        records = await SizingDataLoader(self.hass, self.entry.options).load_hourly_records(_ENERGY_DAYS)
        if records:
            inp.charged_kwh = sum(r.batt_charge_kwh for r in records)
            inp.discharged_kwh = sum(r.batt_discharge_kwh for r in records)
            inp.soc_span = await self._async_case_soc_span(inp.now)

    async def _async_case_yield(self, inp: CaseInput) -> None:
        records = await SizingDataLoader(self.hass, self.entry.options).load_hourly_records(_YIELD_DAYS)
        inp.pv_hours = [(r.timestamp, r.pv_kwh) for r in records]

    async def _async_case_hours(self, day: date, tz: Any, back: int = 0) -> dict[str, dict[datetime, float]]:
        """Stundenmittel des Tages und der ``back`` Tage davor in W, Ladestand in %."""
        opts = self.entry.options
        start = datetime.combine(day - timedelta(days=back), time(), tz)
        end = datetime.combine(day + timedelta(days=1), time(), tz)
        ids = {k: opts.get(conf) for k, conf in _POWER_SENSORS.items() if k != "wallbox"}
        ids["soc"] = self._audit_own_entity("current_soc")
        stats = await self._async_audit_stats(list(ids.values()), start, end, "mean")
        hours = {k: stats.get(eid, {}) for k, eid in ids.items()}
        if opts.get(CONF_GRID_POWER_INVERT, False):
            hours["grid"] = {h: -v for h, v in hours["grid"].items()}
        return hours

    async def _async_case_soc_span(self, now: datetime) -> tuple[float, float] | None:
        entity_id = self._audit_own_entity("current_soc")
        stats = await self._async_audit_stats([entity_id], now - timedelta(days=_ENERGY_DAYS), now, "mean")
        found = sorted(stats.get(entity_id or "", {}).items())
        return (found[0][1], found[-1][1]) if len(found) > 1 else None

    def _case_flag(self, entity_id: Any) -> bool | None:
        state = self._audit_state(entity_id)
        return None if state is None or state.state not in ("on", "off") else state.state == "on"

    def _case_pack(self, pack: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {"name": pack.get("name")}
        entities = pack.get("entities") or {}
        for key in (*_PACK_UNITS, "usableCapacity"):
            state = self._audit_state(entities.get(key))
            if state is None:
                continue
            try:
                value = float(state.state)
            except (TypeError, ValueError):
                continue
            unit = str(state.attributes.get("unit_of_measurement") or "")
            if key == "usableCapacity":
                out[key] = (value, unit)
            elif _PACK_UNITS[key] in (None, unit):
                out[key] = value
        return out

    def _case_device(self) -> tuple[str, str]:
        """Modell und Firmware des E3DC. Die Seriennummer trägt der Nutzer selbst ein."""
        try:
            registry = dr.async_get(self.hass)
            for entry in self.hass.config_entries.async_entries(E3DC_RSCP_DOMAIN):
                for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
                    if not device.via_device_id and device.model:
                        return str(device.model), str(device.sw_version or "")
        except Exception as err:  # noqa: BLE001 — ohne Gerätedaten entfallen nur zwei Zeilen
            _LOGGER.debug("Servicefall: Gerät nicht lesbar: %s", err)
        return "", ""
