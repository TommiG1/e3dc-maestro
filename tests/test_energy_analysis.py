"""KI-Bericht: Fakten, Prüfung der Antwort und Ablauf mit Zustimmung."""
from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro import coordinator_monthly_report as cmr
from custom_components.e3dc_maestro import energy_analysis as ea
from custom_components.e3dc_maestro import monthly_report as mr

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 1, 6, 30, tzinfo=BERLIN)
MONTH = "2026-11"

CONTEXT = {
    "capacity_kwh": 10.0,
    "reserve": 50.0,
    "wape_raw": 60.0,
    "wape_corrected": 40.0,
    "correction_on": False,
    "tariff_diff": 120.0,
    "soh": 90.0,
    "soh_loss": 2.5,
    "expansion": {"battery": 5.0, "pv": 0.0, "cost": 4000.0, "saving": 200.0, "years": 20.0},
}


def _hours(value: float) -> dict[datetime, float]:
    start, end = mr.month_bounds(MONTH, BERLIN)
    return {start + timedelta(hours=i): value for i in range(int((end - start).total_seconds() // 3600))}


def _report(context: dict | None = None, soc: float = 85.0) -> dict:
    """Haus mit 500 W Dauerlast aus dem Netz, zweimal lädt das Auto nachts."""
    series = {
        "import": _hours(0.5), "discharge": _hours(0.0), "self_use": _hours(0.0),
        "export": _hours(0.0), "charge": _hours(0.0), "pv": _hours(0.0),
        "grid_to_battery": _hours(0.0), "wallbox": _hours(0.0),
        "cost": _hours(0.15), "revenue": _hours(0.0),
    }
    for hour in series["import"]:
        local = hour.astimezone(BERLIN)
        if local.day in (3, 17) and local.hour in (1, 2):
            series["import"][hour] += 10.0
            series["wallbox"][hour] = 10.0
            series["cost"][hour] += 3.0
    report = mr.build_report(MONTH, series, BERLIN, NOW)
    report["analysis"] = ea.build_analysis(
        report, series, _hours(soc), BERLIN, CONTEXT if context is None else context
    )
    return report


def _answer(analysis: dict, lang: str = "de", **override: str) -> dict[str, str]:
    texts = dict.fromkeys(ea.build_structure(analysis, lang), "Ein Satz ohne Wert.")
    return {**texts, "headline": "Deine Dauerlast kostet {{base_load_cost}}.", **override}


def test_facts_are_computed_from_the_flows():
    facts = _report()["analysis"]["facts"]
    assert facts["base_load"] == pytest.approx(500.0)
    assert facts["base_load_cost"] == pytest.approx(0.5 * 24 * 30 * 0.3)
    assert facts["hundred_watts_saving"] == pytest.approx(21.6)
    assert facts["car_kwh"] == pytest.approx(40.0)
    assert facts["car_cost"] == pytest.approx(12.0)
    assert facts["car_days"] == 2
    assert facts["cost_other_days"] == pytest.approx(3.6)
    assert facts["reserve_hours"] == pytest.approx(10.0)
    assert "soc_high_days" not in facts
    assert _report(soc=95.0)["analysis"]["facts"]["soc_high_days"] == 30


def test_topics_are_ranked_and_bad_deals_are_skips():
    analysis = _report()["analysis"]
    assert analysis["topics"] == ["base_load", "battery_idle", "forecast_correction", "car"]
    assert analysis["skips"] == ["tariff_worse", "expansion_slow"]
    better = {**CONTEXT, "tariff_diff": -360.0, "correction_on": True}
    analysis = _report(better, soc=40.0)["analysis"]
    assert analysis["topics"] == ["tariff_better", "base_load", "car"]
    assert analysis["facts"]["tariff_diff"] == 360.0
    assert "forecast_error" not in analysis["facts"]


def test_old_months_work_without_todays_state():
    analysis = _report({"capacity_kwh": 10.0})["analysis"]
    assert analysis["skips"] == []
    assert "reserve" not in analysis["facts"]


def test_night_load_needs_a_week():
    assert ea.night_load_w({"import": _hours(1.0)}, BERLIN) is None
    short = dict(list(_hours(0.2).items())[:100])
    series = {"import": short, "self_use": short, "discharge": short}
    assert ea.night_load_w(series, BERLIN) is None


def test_tariff_difference_needs_a_year_and_a_comparison():
    result = {"status": "ok", "days_covered": 360, "tariffs": [
        {"key": "current", "cost_real_flows_eur": 1000.0}, {"key": "a", "cost_real_flows_eur": 1171.0},
    ]}
    assert ea.tariff_difference(result) == pytest.approx(171.0)
    assert ea.tariff_difference({**result, "days_covered": 90}) is None
    assert ea.tariff_difference({**result, "tariffs": result["tariffs"][:1]}) is None
    assert ea.tariff_difference(None) is None


@pytest.mark.parametrize("lang", ["de", "en"])
def test_prompt_names_every_used_fact_and_nothing_else(lang: str):
    report = _report()
    prompt = ea.build_prompt(report, lang)
    used = set(ea._used_facts(report["analysis"]))
    assert used == set(ea._PLACEHOLDER.findall(prompt))
    assert "sensor." not in prompt
    for table in (ea.TOPICS, ea.SKIPS):
        for keys, de, en in table.values():
            assert set(keys) <= set(ea.FACTS) and de and en
    assert set(ea._WORDS["de"]) == set(ea._WORDS["en"])


def test_clean_answer_fills_values():
    report = _report()
    texts, errors = ea.clean_answer(
        _answer(report["analysis"], intro="Das kostet bis zu {{base_load_cost}}; das Auto kostet {{car_cost}}."),
        report["analysis"], "de",
    )
    assert errors == []
    report["ai"] = {"lang": "de", "created": "x", "texts": texts}
    view = ea.render(report)
    assert view["headline"] == "Deine Dauerlast kostet bis zu 108 €."
    assert view["intro"] == "Das kostet bis zu 108 €. Das Auto kostet bis zu 12 €."
    assert [s["id"] for s in view["sections"]] == report["analysis"]["topics"]
    assert len(view["steps"]) == 3


def test_limit_at_sentence_start_is_capitalised():
    assert ea.fill("{{car_cost}} fürs Auto.", {"car_cost": 12.0}, "de") == "Bis zu 12 € fürs Auto."
    assert ea.fill("{{car_cost}} for the car.", {"car_cost": 12.0}, "en") == "Up to €12 for the car."


def test_german_dative_after_prepositions():
    facts = {"expansion_years": 18.0, "soh_loss": 1.8}
    assert ea.fill("Erst nach {{expansion_years}}.", facts, "de") == "Erst nach 18 Jahren."
    assert ea.fill("Ein Verlust von {{soh_loss}}.", facts, "de") == "Ein Verlust von 1,8 Prozentpunkten."
    assert ea.fill("Es dauert {{expansion_years}}.", facts, "de") == "Es dauert 18 Jahre."


@pytest.mark.parametrize("bad", [
    "Du sparst 500 Euro.", "Das sind {{invented}}.", "Das sind {{soh.",
    "Das sind {{car_kwh}} kWh.", "", None, 5, "x" * 2000,
])
def test_clean_answer_rejects_bad_text(bad):
    analysis = _report()["analysis"]
    _, errors = ea.clean_answer(_answer(analysis, intro=bad), analysis, "de")
    assert len(errors) == 1 and errors[0].startswith("intro")
    assert ea.clean_answer("kaputt", analysis, "de")[1]


# ---------------------------------------------------------------- Ablauf


class _Coord(cmr.CoordinatorMonthlyReportMixin):
    def __init__(self, answers: list, *, enabled: bool = True, service: bool = True) -> None:
        self.hass = MagicMock()
        self.hass.services.has_service = lambda *_a: service
        self.call = self.hass.services.async_call = AsyncMock(
            side_effect=[a if isinstance(a, Exception) else {"data": a} for a in answers]
        )
        self.hass.states.async_all = lambda _d: []
        self.entry = SimpleNamespace(entry_id="e1", options={"ai_report_enabled": enabled})
        self._init_monthly_report(self.hass, "e1")
        self._monthly_loaded = True
        self.monthly_reports[MONTH] = _report()


@pytest.fixture(autouse=True)
def _patched(monkeypatch):
    monkeypatch.setattr(cmr, "Store", lambda *_a, **_k: SimpleNamespace(async_save=AsyncMock()))
    monkeypatch.setattr(cmr, "dt_util", SimpleNamespace(now=lambda: NOW))


GOOD = _answer(_report()["analysis"])
BAD = {**GOOD, "headline": "Du sparst 999 Euro."}
BETTER = {**GOOD, "headline": "Nachts laufen {{base_load}} durch."}


@pytest.mark.asyncio
@pytest.mark.parametrize(("kwargs", "code"), [
    ({"enabled": False}, "ai_disabled"), ({"service": False}, "ai_unavailable"),
])
async def test_nothing_is_sent_without_consent_or_service(kwargs, code):
    coord = _Coord([GOOD, GOOD], **kwargs)
    with pytest.raises(cmr.AiReportError) as err:
        await coord.async_ai_report_run(MONTH, "de")
    assert err.value.code == code
    assert coord.call.await_count == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(("answers", "calls", "headline"), [
    ([GOOD, BETTER], 2, "Nachts laufen 500 Watt durch."),
    ([GOOD, BAD], 2, "Deine Dauerlast kostet bis zu 108 €."),
    ([GOOD, RuntimeError("weg")], 2, "Deine Dauerlast kostet bis zu 108 €."),
    ([BAD, BAD, BETTER], 3, "Nachts laufen 500 Watt durch."),
])
async def test_only_checked_text_is_stored(answers, calls, headline):
    coord = _Coord(answers)
    coord.entry.options["ai_report_entity"] = "ai_task.test"
    await coord.async_ai_report_run(MONTH, "de")
    assert coord.call.await_count == calls
    assert coord.call.await_args_list[0].args[2]["entity_id"] == "ai_task.test"
    assert coord.monthly_report_payload("de")["reports"][MONTH]["ai"]["headline"] == headline
    assert coord._monthly_store.async_save.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("answers", "code"), [
    ([BAD, BAD, BAD], "ai_invalid"), ([RuntimeError("kein Modell")], "ai_failed"),
    ([BAD, RuntimeError("weg")], "ai_failed"),
])
async def test_failure_keeps_the_number_report(answers, code):
    coord = _Coord(answers)
    with pytest.raises(cmr.AiReportError) as err:
        await coord.async_ai_report_run(MONTH, "de")
    assert err.value.code == code
    view = coord.monthly_report_payload("de")["reports"][MONTH]
    assert view["ai"] is None and view["text"]["headline"]
    assert "entity_id" not in coord.call.await_args_list[0].args[2]


@pytest.mark.asyncio
async def test_auto_run_survives_a_failing_ai():
    coord = _Coord([RuntimeError("weg")])
    coord.hass.config.language = "de"
    coord.async_monthly_report_run = AsyncMock(return_value=coord.monthly_reports[MONTH])
    await coord._async_auto_monthly_report(NOW)
    assert coord.call.await_count == 1
    assert coord._monthly_retry_at is None and not coord._monthly_auto_pending
