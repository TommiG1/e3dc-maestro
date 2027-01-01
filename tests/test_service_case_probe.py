"""Untersuchung im Servicefall: Prüfungen, Belegpflicht und Runden mit der KI."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.e3dc_maestro import service_case as sc
from custom_components.e3dc_maestro import service_case_probe as sp
from custom_components.e3dc_maestro.coordinator_monthly_report import AiReportError
from tests.test_service_case import BERLIN, DAY, NOW, UTC, _input, _section, _state, coord  # noqa: F401


def _run(**kw) -> sp.ProbeRun:
    base = {
        "case": "battery", "title": "Akku", "day": DAY, "today": date(2026, 12, 15), "day_text": "14.12.2026",
        "today_text": "15.12.2026", "note": "Lädt nur bis 80 %", "lang": "de", "groups": tuple(sp.GROUPS),
    }
    run = sp.ProbeRun(**{**base, **kw})
    section = {"title": "Stunden", "head": [], "rows": [["09:00", "1.500 W", "88,0 %"]], "text": [], "missing": False, "source": ""}
    run.add("hours", DAY, {**section, "probe": "hours"})
    run.add("packs", DAY, {**section, "rows": [], "missing": True, "probe": "packs"})
    return run


def _hours(values: dict[int, float], day: date = DAY) -> dict[datetime, float]:
    return {datetime(day.year, day.month, day.day, h, tzinfo=BERLIN).astimezone(UTC): v for h, v in values.items()}


def test_languages_cover_every_check():
    assert set(sp._T["de"]) == set(sp._T["en"]) and set(sp._ASK["de"]) == set(sp._ASK["en"])
    assert all(f"c_{p}" in sp._ASK["de"] for p in sp._PROBES)


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("probe", ["plant", *sp._PROBES])
def test_every_check_survives_without_values(probe, lang):
    found = sp.evidence(sp.ProbeInput(case=_input()), probe, lang)
    assert found["missing"] and found["text"] and "{" not in str(found["text"]) + found["title"]


def test_similar_days_compare_the_same_hours():
    pv, soc = _hours({9: 1000.0, 10: 1000.0}), _hours({9: 40.0, 10: 50.0})
    for back, watts in ((1, 1100.0), (2, 3000.0), (3, 900.0)):
        day = DAY - timedelta(days=back)
        pv |= _hours({9: watts, 10: watts, 11: 9000.0}, day)
        soc |= _hours({9: 80.0, 10: 90.0, 11: 100.0}, day)
    found = sp.evidence(sp.ProbeInput(case=_input(hours={"pv": pv, "soc": soc})), "similar_days", "de")
    assert [r[0] for r in found["rows"]] == ["14.12.2026", "13.12.2026", "11.12.2026"]
    assert found["rows"][1][1] == "2,2 kWh" and found["rows"][1][4] == "90 %"


def test_limits_tell_none_from_unknown():
    quiet = sp.evidence(sp.ProbeInput(case=_input(log_covers=True)), "limits", "de")
    assert not quiet["missing"] and "weder das Laden" in quiet["text"][0]
    assert sp.evidence(sp.ProbeInput(case=_input()), "limits", "de")["missing"]


def test_device_log_does_not_call_an_uncovered_day_quiet():
    def found(at: datetime) -> dict:
        log = [{"msg": "alt", "time": at.timestamp() * 1000}]
        return sp.evidence(sp.ProbeInput(case=_input(device_log=log)), "device_log", "de")

    late = found(NOW + timedelta(days=3))
    assert late["missing"] and "beginnt erst" in late["text"][0]
    early = found(NOW - timedelta(days=30))
    assert not early["missing"] and "Keine Meldungen" in early["text"][0]


def test_commands_merge_sent_and_reported_values_without_product_name():
    at = datetime(2026, 12, 14, 8, tzinfo=UTC)
    case = _input(decisions=[{"at": at.isoformat(), "reason": "E3DC Maestro: Korridor", "sent_charge_w": 1500}])
    data = sp.ProbeInput(case=case, reported=[(at + timedelta(minutes=1), 3000.0)], active=[(at, True)])
    assert [r[2] for r in sp.evidence(data, "commands", "de")["rows"]] == ["1.500 W", "ja", "3.000 W"]
    assert sp.evidence(data, "decisions", "de")["rows"][0][1] == "externe Steuerung: Korridor"


def test_temperature_shows_the_day_and_the_range_before():
    hot = _hours({9: 12.0}) | _hours({9: 4.0}, DAY - timedelta(days=3))
    found = sp.evidence(sp.ProbeInput(case=_input(), temps={("Pack 1", "hot"): hot}), "temperature", "de")
    assert found["rows"] == [["09:00", "12,0 °C"]] and "4,0 °C bis 12,0 °C" in found["text"][0]


def test_claims_need_evidence_with_values():
    run = _run()
    claims, errors = run.read({
        "cause_1": "Um 9 Uhr waren es 1500 W und 88 % – am 14.12. (E1).", "rating_1": "supported", "evidence_1": "",
        "cause_2": "Die Packs sind auffällig.", "rating_2": "refuted", "evidence_2": "E2, E9",
        "cause_3": "Nichts belegt.", "rating_3": "supported", "evidence_3": "",
        "cause_4": "-", "rating_4": "quatsch",
    })
    assert not errors
    assert [(c["state"], c["evidence"]) for c in claims] == [("supported", ["E1"]), ("open", ["E2"]), ("open", [])]


def test_numbers_must_come_from_the_named_evidence():
    claims, errors = _run().read({"cause_1": "Es waren 1500 W.", "rating_1": "supported", "evidence_1": "E2"})
    assert not claims and "1500" in errors[0]
    assert _run().read({"cause_1": "Nur bis 80 %.", "evidence_1": "E1"})[1] == []
    assert _run().read({"cause_1": "Nur bis 880 %.", "evidence_1": "E1"})[1]
    assert _run().read("kaputt") == ([], ["Es fehlen Ursachen."])


def test_checks_are_limited_to_the_list_the_release_and_sensible_days():
    run = _run(groups=("readings",))
    raw = "hours 2026-12-14\nhours 2026-12-10, days\nhours 2027-05-01\nhours 2026-99-01\ndevice_log\nrm -rf\ndays\nenergy 2026-12-01"
    assert run.take({"checks": raw}, []) == [("hours", date(2026, 12, 10)), ("days", DAY), ("energy", DAY)]
    assert run.status == "ready"
    prompt = run.prompt()
    assert "similar_days:" in prompt and "device_log:" not in prompt and "settings:" not in prompt


def test_rounds_end_and_questions_come_once():
    run = _run()
    assert run.take({"checks": "days", "question_1": "War der Akku voll?", "question_2": ""}, []) == [("days", DAY)]
    assert run.status == "asking" and run.view()["questions"] == ["War der Akku voll?"]
    run.reply(["ja"])
    assert run.status == "ready" and "War der Akku voll?\nja" in run.prompt() and "question_1" not in run.structure()
    run.take({"checks": "hours 2026-12-01", "question_1": "Noch etwas?"}, [])
    assert run.status == "ready" and run.last and "checks" not in run.structure() and "letzte Runde" in run.prompt()
    assert run.take({"checks": "settings"}, []) == [] and run.status == "done"
    assert _run().take({"checks": "", "question_1": "-"}, []) == []


# --------------------------------------------------------------- Koordinator


async def _prepared(coord, groups=tuple(sp.GROUPS)):  # noqa: F811
    doc = await coord.async_service_case("battery", "2026-12-14", "Notiz", "de")
    return doc, await coord.async_service_case_probe(doc["id"], list(groups))


@pytest.mark.asyncio
async def test_prepare_sends_nothing_and_respects_the_release(coord):  # noqa: F811
    doc, view = await _prepared(coord, ("messages", "unbekannt"))
    coord._async_ask_ai.assert_not_awaited()
    assert [e["probe"] for e in view["evidence"]] == ["plant", "device_log"]
    assert "Hinweis" in view["prompt"] and "maestro" not in view["prompt"].lower()
    with pytest.raises(AiReportError):
        await coord.async_service_case_probe("weg", [])
    with pytest.raises(AiReportError):
        await coord.async_service_case_probe_step("weg", [])


@pytest.mark.asyncio
async def test_step_runs_the_checks_and_evidence_reaches_the_page(coord):  # noqa: F811
    doc, view = await _prepared(coord)
    coord._async_ask_ai.return_value = {"cause_1": "Wenig Sonne.", "rating_1": "open", "evidence_1": "", "checks": "days"}
    after = await coord.async_service_case_probe_step(doc["id"], [])
    assert coord._async_ask_ai.await_args.args[0] == view["prompt"] == after["sent"][0]
    assert after["evidence"][-1]["probe"] == "days" and after["status"] == "ready"
    last = after["evidence"][-1]["id"]
    assert "Tageswerte bis" not in coord.service_case_page(doc["id"])
    coord.service_case_select(doc["id"], "Text", [], [last])
    assert "Tageswerte bis" in coord.service_case_page(doc["id"])


@pytest.mark.asyncio
async def test_bad_answer_gets_one_correction(coord):  # noqa: F811
    doc, _ = await _prepared(coord)
    bad = {"cause_1": "Es sind 4711 Fehler."}
    coord._async_ask_ai = AsyncMock(side_effect=[bad, {"cause_1": "Unklar."}])
    view = await coord.async_service_case_probe_step(doc["id"], [])
    assert view["status"] == "done" and view["claims"][0]["text"] == "Unklar." and "4711" in view["sent"][1]
    doc, _ = await _prepared(coord)
    coord._async_ask_ai = AsyncMock(return_value=bad)
    with pytest.raises(AiReportError) as err:
        await coord.async_service_case_probe_step(doc["id"], [])
    assert err.value.code == "ai_invalid" and coord._async_ask_ai.await_count == 2


@pytest.mark.asyncio
async def test_device_history_is_cut_to_the_day(coord):  # noqa: F811
    at = datetime(2026, 12, 14, 8, tzinfo=UTC)
    plant = {"entities": {"limitCharge": "sensor.limit", "limitsOn": "switch.limits"}, "packs": []}
    coord._audit_plant = lambda: plant
    states = {"sensor.limit": _state("3", "kW")}
    coord.hass.states.get = states.get
    rows = {
        "sensor.limit": [SimpleNamespace(state="1.5", last_changed=at), SimpleNamespace(state="unknown", last_changed=at),
                         SimpleNamespace(state="2", last_changed=at + timedelta(days=1))],
        "switch.limits": [SimpleNamespace(state="on", last_changed=at)],
    }

    async def history(entity_id, _start):
        return rows.get(entity_id, [])

    coord._async_audit_history = history
    found = await coord._async_probe_section("commands", DAY, "de")
    assert [r[2] for r in found["rows"]] == ["1.500 W", "ja"]


@pytest.mark.asyncio
async def test_failing_check_counts_as_missing(coord):  # noqa: F811
    coord._async_audit_stats = AsyncMock(side_effect=RuntimeError("weg"))
    assert (await coord._async_probe_section("days", DAY, "de"))["missing"]


def test_case_still_builds_with_anchor():
    doc = sc.build_case(_input(), "battery", "", "de")
    assert doc["anchor"] in doc["letter"] and _section(doc, "plant")
