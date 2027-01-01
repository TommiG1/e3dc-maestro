"""Servicefall-Mappe: Belege, fehlende Werte, Druckseite, KI-Prüfung und Sammeln."""
from __future__ import annotations

import asyncio
from collections import deque
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro import coordinator_service_case as csc
from custom_components.e3dc_maestro import service_case as sc
from custom_components.e3dc_maestro.control_engine import MaestroParams
from custom_components.e3dc_maestro.coordinator_audit import CoordinatorAuditMixin
from custom_components.e3dc_maestro.coordinator_monthly_report import AiReportError

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
DAY = date(2026, 12, 14)


def _input(**kw) -> sc.CaseInput:
    return sc.CaseInput(**{"day": DAY, "now": NOW, "tz": BERLIN, **kw})


def _section(doc: dict, sid: str) -> dict:
    return next(s for s in doc["sections"] if s["id"] == sid)


@pytest.mark.parametrize("lang", ["de", "en", "fr"])
@pytest.mark.parametrize("case", sc.CASES)
def test_every_case_works_without_any_readings(case, lang):
    doc = sc.build_case(_input(), case, "", lang)
    assert doc["findings"] == []
    assert all(s["missing"] and s["text"] and not s["source"] for s in doc["sections"])
    assert "{" not in doc["letter"] + sc.render_page(doc, doc["letter"], set()).split("</style>")[1]


def test_languages_have_the_same_texts():
    assert set(sc._T["de"]) == set(sc._T["en"])


def test_battery_case_lists_packs_and_states_readings_only():
    doc = sc.build_case(
        _input(
            capacity_kwh=15.0, measured_kwh=12.34, charged_kwh=200.0, discharged_kwh=180.0, soc_span=(20.0, 50.0),
            packs=[
                {"name": "Akku 1", "soh": 91.0, "tempMax": 24.0, "usableCapacity": (62.5, "Ah")},
                {"name": "Akku 2", "soh": 84.5},
            ],
            modules=[{"pack": "Akku 1", "name": "DCB 1", "soh": 91.0, "rate": -2.04},
                     {"pack": "", "name": "DCB 2", "soh": 90.0, "rate": None}],
        ),
        "battery", "Er lädt nicht voll.", "de",
    )
    packs = _section(doc, "packs")
    assert packs["head"] == ["Pack", "Gesundheit", "Nutzbare Kapazität", "Wärmste Zelle"]
    assert packs["rows"] == [["Akku 1", "91,0 %", "62,5 Ah", "24,0 °C"], ["Akku 2", "84,5 %", "", ""]]
    assert _section(doc, "aging")["rows"][0] == ["Akku 1 DCB 1", "91,0 %", "-2,0 %"]
    assert ["Entladen im Verhältnis zu geladen", "90 %"] in _section(doc, "energy")["rows"]
    assert "zwischen 84,5 % und 91,0 %" in doc["letter"] and "Er lädt nicht voll." in doc["letter"]
    assert "Seriennummer: \n" in doc["letter"]


def test_healthy_packs_do_not_hide_aged_modules():
    modules = [{"pack": "Pack 1", "name": f"Pack 1 Module {n}", "soh": soh, "rate": None} for n, soh in ((1, 87.2), (2, 86.9))]
    doc = sc.build_case(_input(packs=[{"name": "Pack 1", "soh": 100.0}], modules=modules), "battery", "", "de")
    assert _section(doc, "aging")["rows"][0][0] == "Pack 1 Module 1"
    assert "Akkupacks liegt laut Gerät bei 100,0 %" in doc["letter"]
    assert "Akkumodule liegt laut Gerät zwischen 86,9 % und 87,2 %" in doc["letter"]


def test_yield_compares_only_complete_months():
    hours = []
    at = datetime(2025, 9, 15, tzinfo=UTC)
    while at < NOW:
        hours.append((at, 1.0 if at.year == 2025 else 0.8))
        at += timedelta(hours=1)
    doc = sc.build_case(_input(pv_hours=hours), "pv", "", "de")
    rows = _section(doc, "yield")["rows"]
    assert [r[0] for r in rows] == ["10/2026", "11/2026"]
    assert {r[3] for r in rows} == {"-20 %"}
    assert "verglichenen Monate: 2" in doc["findings"][0]


def test_events_newest_first_with_grid_undervoltage():
    at = NOW.timestamp() * 1000
    log = [{"msg": f"0x1: Netz L{p}Min", "time": at + p} for p in (1, 2, 3)]
    log += [{"msg": f"alt {n}", "time": at - 1e6 * n} for n in range(1, 40)] + [{"msg": None, "time": None}]
    doc = sc.build_case(_input(device_log=log), "grid", "", "de")
    events = _section(doc, "events")
    assert len(events["rows"]) == 30 and events["rows"][0][1] == "0x1: Netz L3Min"
    assert "15.12.2026" in events["text"][0] and "30 von 42" in events["text"][1]
    assert doc["findings"][0].endswith(": 1.")
    quiet = _section(sc.build_case(_input(device_log=[]), "grid", "", "de"), "events")
    assert quiet["text"] == ["Das Gerät hat keine Meldungen gespeichert."]


def test_commands_case_shows_limits_decisions_and_settings_of_the_day():
    at = datetime(2026, 12, 14, 8, tzinfo=UTC)
    doc = sc.build_case(
        _input(
            sent={"wanted_w": 1500, "device_w": 3000.0, "failures": 2},
            decisions=[{"at": at.isoformat(), "reason": "Korridor", "charge_w": 1500, "battery_w": 2900, "soc": 40}],
            settings=[{"at": at.isoformat(), "key": "charge_target", "old": 90, "new": 80.5},
                      {"at": at.isoformat(), "key": "astro_enabled", "old": None, "new": True}],
            hours={"pv": {at: 1234.0, at - timedelta(days=1): 5.0}, "soc": {at: 40.0}},
        ),
        "commands", "", "de",
    )
    assert _section(doc, "decisions")["rows"] == [["09:00", "Korridor", "1.500 W", "2.900 W", "40 %"]]
    assert [r[2:] for r in _section(doc, "settings")["rows"]] == [["90", "80,50"], ["leer", "an"]]
    day = _section(doc, "day")
    assert day["head"] == ["Zeit", "PV", "Ladestand"] and day["rows"] == [["09:00", "1.234", "40 %"]]
    assert len(doc["findings"]) == 2


def test_recent_settings_cover_the_week_before():
    items = [{"at": datetime(2026, 12, d, 12, tzinfo=UTC).isoformat()} for d in (1, 7, 14, 15)]
    assert sc.recent_settings(items, DAY, BERLIN) == items[1:3]


def test_page_escapes_everything_and_leaves_out_hidden_sections():
    doc = sc.build_case(_input(model="<b>S10</b>"), "battery", "", "de")
    page = sc.render_page(doc, "<script>alert(1)</script>", {"packs"})
    assert "<script>alert" not in page and "&lt;script&gt;" in page and "&lt;b&gt;S10" in page
    assert "Akkupacks heute" not in page and "Alterung der Akkumodule" in page


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("case", sc.CASES)
def test_recipient_sees_external_control_but_no_product_name(case, lang):
    at = NOW - timedelta(hours=20)
    doc = sc.build_case(_input(external=True, limits={"charge": [(at, at + timedelta(hours=1))]}), case, "", lang)
    page = sc.render_page(doc, doc["letter"], set())
    assert sc._T[lang]["external"] in page
    assert "maestro" not in (page + sc.ai_prompt(doc, "")).lower()
    assert all(s["source"] for s in doc["sections"] if not s["missing"])
    assert [s["id"] for s in doc["sections"] if s["optional"]] == (["decisions", "settings"] if case == "commands" else [])


def test_notice_names_own_limits_and_gaps_in_the_log():
    at = datetime(2026, 12, 14, 8, tzinfo=UTC)
    spans = [(at + timedelta(hours=n), at + timedelta(hours=n, minutes=30)) for n in range(6)]
    notice = sc.build_case(_input(limits={"charge": spans, "discharge": spans[:1]}, log_covers=True), "battery", "", "de")["notice"]
    assert "das Laden begrenzt (09:00 bis 09:30," in notice and "und weitere) und das Entladen begrenzt (09:00 bis 09:30)" in notice
    assert "nicht ausschließen" not in notice
    assert "nicht ausschließen" in sc.build_case(_input(), "pv", "", "de")["notice"]
    assert sc.build_case(_input(log_covers=True), "pv", "", "de")["notice"] == ""
    assert sc.build_case(_input(), "commands", "", "de")["notice"] == ""


def test_ai_text_rejects_new_numbers():
    prompt = sc.ai_prompt(sc.build_case(_input(), "pv", "", "de"), "Seit 3 Tagen 20 % weniger")
    assert sc.ai_text({"description": "Seit 3 Tagen – kommen 20 %\nweniger."}, prompt) == "Seit 3 Tagen, kommen 20 % weniger."
    assert sc.ai_text({"description": "Seit 4 Tagen."}, prompt) is None
    assert sc.ai_text({"description": " "}, prompt) is None
    assert sc.ai_text("x", prompt) is None


# --------------------------------------------------------------- Koordinator


class _Coord(csc.CoordinatorServiceCaseMixin, CoordinatorAuditMixin):
    def __init__(self, states: dict, plant: dict, ai: bool = True) -> None:
        self.hass = MagicMock()
        self.hass.states.get = states.get
        self.hass.services.has_service = lambda *_a: ai
        self.entry = SimpleNamespace(options={"grid_power_sensor": "sensor.grid", "grid_power_invert": True})
        self._params = MaestroParams(battery_capacity_kwh=15.0)
        self._capacity = SimpleNamespace(measured_kwh=lambda: 13.0)
        self._action_history: deque = deque()
        self._decision_log: list = []
        self._setting_log: list = []
        self._ai_lock = asyncio.Lock()
        self._async_ask_ai = AsyncMock(return_value={"description": "Der Akku lädt nicht."})
        self._async_audit_stats = AsyncMock(
            return_value={"sensor.grid": {datetime(2026, 12, 14, 8, tzinfo=UTC): 300.0}}
        )
        self._audit_plant = lambda: plant
        self._audit_own_entity = lambda _key: "sensor.soc"
        self.regelung_aktiv = True
        self._init_service_case()

    def _tariff_replay_tz(self):
        return BERLIN


def _state(value, unit=None, **attrs):
    return SimpleNamespace(state=value, attributes={"unit_of_measurement": unit, **attrs})


@pytest.fixture
def coord(monkeypatch):
    monkeypatch.setattr(csc, "dt_util", SimpleNamespace(now=lambda: NOW))
    monkeypatch.setattr(csc, "SizingDataLoader", lambda *_a: SimpleNamespace(load_hourly_records=AsyncMock(return_value=[])))
    monkeypatch.setattr(_Coord, "_case_device", lambda _self: ("S10 E", "2026_1"))
    states = {
        "sensor.soh": _state("88.5", "%"), "sensor.temp": _state("75", "°F"), "sensor.cap": _state("60", "Ah"),
        "sensor.errors": _state("1", items=[{"msg": "Hinweis", "time": NOW.timestamp() * 1000}]),
        "binary_sensor.derated": _state("off"),
    }
    plant = {
        "entities": {"errors": "sensor.errors", "pvDerated": "binary_sensor.derated"},
        "packs": [{"name": "Akku", "entities": {
            "soh": "sensor.soh", "tempMax": "sensor.temp", "usableCapacity": "sensor.cap", "cycles": "sensor.gone"}}],
    }
    return _Coord(states, plant)


@pytest.mark.asyncio
async def test_build_collects_readings_and_serves_the_page(coord):
    doc = await coord.async_service_case("battery", "2026-12-14", "Notiz", "de")
    assert _section(doc, "packs")["rows"] == [["Akku", "88,5 %", "60,0 Ah"]]
    assert ["Externe Vorgaben über RSCP", "ja"] in _section(doc, "plant")["rows"]
    assert "nicht ausschließen" in doc["notice"]
    assert ["PV-Abregelung gerade aktiv", "nein"] in _section(doc, "plant")["rows"]
    assert _section(doc, "day")["rows"] == [["09:00", "-300"]]
    assert doc["ai"] and "Notiz" in doc["prompt"]
    assert coord.service_case_select(doc["id"], "Mein Text", ["day"])
    page = coord.service_case_page(doc["id"])
    assert "Mein Text" in page and "Stundenmittel" not in page
    assert not coord.service_case_select("weg", "", []) and coord.service_case_page("weg") is None


@pytest.mark.asyncio
async def test_build_rejects_bad_days_and_keeps_few_documents(coord):
    for day in ("gestern", "2026-12-16"):
        with pytest.raises(ValueError):
            await coord.async_service_case("grid", day, "", "de")
    for _ in range(7):
        await coord.async_service_case("pv", "2026-12-14", "", "de")
    assert len(coord._service_cases) == 5


@pytest.mark.asyncio
async def test_ai_gets_exactly_the_shown_prompt(coord):
    doc = await coord.async_service_case("battery", "2026-12-14", "lädt nicht", "de")
    assert await coord.async_service_case_ai(doc["id"], doc["prompt"]) == "Der Akku lädt nicht."
    assert coord._async_ask_ai.await_args.args[0] == doc["prompt"]
    coord._async_ask_ai.return_value = {"description": "Es sind 99 Fehler."}
    with pytest.raises(AiReportError) as err:
        await coord.async_service_case_ai(doc["id"], doc["prompt"])
    assert err.value.code == "ai_invalid"
    coord.hass.services.has_service = lambda *_a: False
    with pytest.raises(AiReportError) as err:
        await coord.async_service_case_ai(doc["id"], doc["prompt"])
    assert err.value.code == "ai_unavailable"
