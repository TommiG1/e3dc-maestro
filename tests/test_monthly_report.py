"""Monatsbericht: Kennzahlen, Befunde, Text und Monatslauf."""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro import coordinator_monthly_report as cmr
from custom_components.e3dc_maestro import monthly_report as mr

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 1, 6, 30, tzinfo=BERLIN)


def _hours(month: str, value: float) -> dict[datetime, float]:
    start, end = mr.month_bounds(month, BERLIN)
    n = int((end - start).total_seconds() // 3600)
    return {start + timedelta(hours=i): value for i in range(n)}


def _series(month: str, **per_hour: float) -> dict[str, dict[datetime, float]]:
    base = {"pv": 1.0, "import": 0.5, "export": 0.4, "charge": 0.3, "discharge": 0.2,
            "self_use": 0.3, "cost": 0.15, "revenue": 0.03, "grid_to_battery": 0.0}
    return {k: _hours(month, v) for k, v in {**base, **per_hour}.items()}


def _ids(report: dict) -> list[str]:
    return [f["id"] for f in report["findings"]]


def test_month_helpers_cover_year_change_and_dst():
    assert mr.shift_month("2026-01", -1) == "2025-12"
    assert mr.shift_month("2026-12", 1) == "2027-01"
    assert mr.days_in_month("2028-02") == 29
    assert not mr.is_month("2026-13") and not mr.is_month(None)
    start, end = mr.month_bounds("2026-10", BERLIN)
    assert (end - start) == timedelta(days=31, hours=1)


def test_values_and_autarky_from_energy_balance():
    report = mr.build_report("2026-11", _series("2026-11"), BERLIN, NOW)
    v = report["values"]
    assert v["consumption"] == pytest.approx(720.0)
    assert v["autarky"] == pytest.approx(50.0)
    assert v["net"] == pytest.approx(86.4)
    assert v["avg_price"] == pytest.approx(0.3)
    assert v["wallbox"] is None
    assert (report["days_covered"], report["days_total"], report["partial"]) == (30, 30, False)


def test_no_data_gives_no_report():
    assert mr.build_report("2026-11", {}, BERLIN, NOW) is None


def test_missing_series_leaves_dependent_values_empty():
    series = _series("2026-11")
    del series["discharge"], series["cost"]
    report = mr.build_report("2026-11", series, BERLIN, NOW)
    assert report["values"]["consumption"] is None
    assert report["values"]["autarky"] is None
    text = mr.report_text(report, "de")
    assert text["headline"] == "Dein Bericht für November 2026."


def test_double_counted_pv_is_replaced_by_the_energy_flows():
    report = mr.build_report("2026-11", _series("2026-11", pv=1.45), BERLIN, NOW)
    assert report["values"]["pv"] == pytest.approx(720.0)
    assert report["values"]["autarky"] == pytest.approx(50.0)
    assert any("PV-Zähler" in line for line in mr.report_text(report, "de")["summary"])
    healthy = mr.build_report("2026-11", _series("2026-11", pv=1.05), BERLIN, NOW)
    assert healthy["values"]["pv"] == pytest.approx(756.0)
    assert not any("PV-Zähler" in line for line in mr.report_text(healthy, "de")["summary"])


def test_comparison_needs_a_nearly_full_month():
    prev = _series("2026-10", **{"import": 0.2})
    report = mr.build_report("2026-11", _series("2026-11"), BERLIN, NOW, previous=prev)
    assert report["previous"]["month"] == "2026-10"
    assert "autarky_down" in _ids(report)
    short = {k: dict(list(v.items())[:200]) for k, v in prev.items()}
    report = mr.build_report("2026-11", _series("2026-11"), BERLIN, NOW, previous=short)
    assert report["previous"] is None


def test_running_month_is_partial_and_not_compared():
    now = datetime(2026, 11, 11, 12, tzinfo=BERLIN)
    series = {k: {h: x for h, x in v.items() if h < now} for k, v in _series("2026-11").items()}
    report = mr.build_report("2026-11", series, BERLIN, now, previous=_series("2026-10"))
    assert report["partial"] and report["previous"] is None
    assert (report["days_covered"], report["days_total"]) == (10, 10)


@pytest.mark.parametrize(("night", "expected"), [(0.4, "grid_charge_expensive"), (0.1, "grid_charge_cheap")])
def test_grid_charge_price_against_month_mean(night: float, expected: str):
    series = _series("2026-11")
    prices = {}
    for hour in series["import"]:
        at_two = hour.astimezone(BERLIN).hour == 2
        prices[hour] = night if at_two else 0.25
        series["grid_to_battery"][hour] = 1.0 if at_two else 0.0
    report = mr.build_report("2026-11", series, BERLIN, NOW, prices=prices)
    finding = next(f for f in report["findings"] if f["id"] == expected)
    assert finding["values"]["price"] == pytest.approx(night)
    assert "ct/kWh" in mr.finding_text(finding, "de")
    assert not _ids(mr.build_report("2026-11", series, BERLIN, NOW))


def test_peak_day_uses_local_day():
    series = _series("2026-11")
    for hour in series["cost"]:
        if hour.astimezone(BERLIN).date() == date(2026, 11, 14):
            series["cost"][hour] = 0.5
    report = mr.build_report("2026-11", series, BERLIN, NOW)
    text = mr.report_text(report, "de")["findings"][0]
    assert text.startswith("Der teuerste Tag war der 14. November mit 12,00 €.")
    assert "November 14 at €12.00" in mr.report_text(report, "en")["findings"][0]


def test_forecast_deviation_needs_ten_days():
    start, _ = mr.month_bounds("2026-11", BERLIN)
    samples = [
        {"start": (start + timedelta(days=i, hours=12)).isoformat(), "actual_wh": 700, "forecast_wh": 1000}
        for i in range(12)
    ]
    report = mr.build_report("2026-11", _series("2026-11"), BERLIN, NOW, forecast_samples=samples)
    assert "forecast_low_yield" in _ids(report)
    assert mr.forecast_deviation_pct(samples[:9], *mr.month_bounds("2026-11", BERLIN)) is None


def test_journal_books_phase_and_grid_energy():
    journal: dict = {}
    mr.journal_tick(journal, "2026-11-02", "reserve_protection", 0.5, 2.0)
    mr.journal_tick(journal, "2026-11-02", "reserve_protection", 0.5, 1.0)
    mr.journal_tick(journal, "2026-11-03", "feed_in_limit", 2.0, 0.0)
    mr.journal_tick(journal, "2026-10-03", "emergency", 1.0, 9.0)
    report = mr.build_report("2026-11", _series("2026-11"), BERLIN, NOW, journal=journal)
    assert _ids(report) == ["reserve_charge", "feed_in_limited"]
    assert report["findings"][0]["values"]["kwh"] == 3.0
    kept = mr.prune_journal({**journal, "2026-01-01": {}, "2026-11-30": "x"}, date(2026, 12, 1))
    assert set(kept) == set(journal)


def test_all_texts_exist_in_both_languages():
    assert mr._TEXT["de"].keys() == mr._TEXT["en"].keys()
    values = {"kwh": 5.0, "price": 0.3, "mean": 0.25, "pct": 25.0, "points": 12.0,
              "hours": 3.0, "day": "2026-11-14", "cost": 5.0}
    for lang in ("de", "en"):
        for fid in ("grid_charge_expensive", "grid_charge_cheap", "peak_day", "forecast_low_yield",
                    "forecast_high_yield", "autarky_up", "autarky_down", "emergency_charge",
                    "reserve_charge", "feed_in_limited"):
            assert "{" not in mr.finding_text({"id": fid, "values": values}, lang)


def test_credit_and_gap_text():
    series = _series("2026-11", revenue=0.5)
    series = {k: dict(list(v.items())[48:]) for k, v in series.items()}
    text = mr.report_text(mr.build_report("2026-11", series, BERLIN, NOW), "de")
    assert "eingenommen" in text["headline"] and "-" not in text["headline"]
    assert any("28 von 30 Tagen" in line for line in text["summary"])


# ---------------------------------------------------------------- Koordinator


class _Coord(cmr.CoordinatorMonthlyReportMixin):
    def __init__(self) -> None:
        self.hass = MagicMock()
        self.entry = SimpleNamespace(entry_id="e1", options={})
        self._pv_bias_samples = []
        self._params = SimpleNamespace(battery_capacity_kwh=10.0)
        self.data = None
        self.soh_forecast = self.sizing_analysis = self.tariff_replay_result = None
        self.tasks: list = []

    def _tariff_replay_tz(self) -> ZoneInfo:
        return BERLIN

    def pv_bias_correction_enabled(self) -> bool:
        return False

    def _create_background_task(self, coro, name) -> None:
        self.tasks.append(coro)


class _Store:
    def __init__(self, data=None, fail=False) -> None:
        self.data, self.fail = data, fail

    async def async_load(self):
        if self.fail:
            raise OSError("disk")
        return self.data

    async def async_save(self, data) -> None:
        self.data = data


def _coord(monkeypatch, store: _Store) -> _Coord:
    monkeypatch.setattr(cmr, "Store", lambda *_a, **_k: store)
    monkeypatch.setattr(cmr, "dt_util", SimpleNamespace(now=lambda: NOW))
    coord = _Coord()
    coord._init_monthly_report(coord.hass, "e1")
    return coord


def test_due_only_after_six_on_the_first(monkeypatch):
    coord = _coord(monkeypatch, _Store())
    assert not coord._monthly_report_due(NOW.replace(hour=5))
    assert coord._monthly_report_due(NOW)
    assert coord._monthly_report_due(NOW.replace(day=9, hour=0))
    coord.monthly_reports["2026-11"] = {"partial": True}
    assert coord._monthly_report_due(NOW)
    coord.monthly_reports["2026-11"] = {"partial": False}
    assert not coord._monthly_report_due(NOW)


@pytest.mark.asyncio
async def test_failed_load_never_overwrites_the_store(monkeypatch):
    store = _Store({"reports": {"2026-10": {}}}, fail=True)
    coord = _coord(monkeypatch, store)
    await coord._async_load_monthly_report()
    await coord._async_tick_monthly_report(NOW, "idle", 0.1, 0.0)
    await coord._async_save_monthly_report()
    assert store.data == {"reports": {"2026-10": {}}}
    assert coord.tasks == []


@pytest.mark.asyncio
async def test_auto_run_reads_unix_rows_and_stores_the_report(monkeypatch):
    store = _Store()
    coord = _coord(monkeypatch, store)
    await coord._async_load_monthly_report()
    registry = SimpleNamespace(
        async_get_entity_id=lambda _p, _d, uid: f"sensor.{uid.removeprefix('e1_')}"
    )
    monkeypatch.setattr(cmr.er, "async_get", lambda _h: registry, raising=False)

    def during_period(_h, start, end, ids, period, units, types):
        if types == {"mean"}:
            assert ids == {"sensor.current_soc"}
            return {"sensor.current_soc": [{"start": start.timestamp(), "mean": 80.0}]}
        assert (period, units, types) == ("hour", {"energy": "kWh"}, {"change"})
        if start != mr.month_bounds("2026-11", BERLIN)[0]:
            return {}
        n = int((end - start).total_seconds() // 3600)
        return {
            i: [{"start": (start + timedelta(hours=h)).timestamp(), "change": 0.5} for h in range(n)]
            for i in ids
        }

    recorder = sys.modules["homeassistant.components.recorder"]
    executor = SimpleNamespace(async_add_executor_job=AsyncMock(side_effect=lambda f, *a: f(*a)))
    monkeypatch.setattr(recorder, "get_instance", lambda _h: executor, raising=False)
    monkeypatch.setattr(
        sys.modules["homeassistant.components.recorder.statistics"],
        "statistics_during_period", during_period, raising=False,
    )
    await coord._async_tick_monthly_report(NOW, "idle", 0.1, 0.0)
    assert len(coord.tasks) == 1
    await coord._async_tick_monthly_report(NOW, "idle", 0.1, 0.0)
    assert len(coord.tasks) == 1
    await coord.tasks[0]
    assert store.data["reports"]["2026-11"]["values"]["import"] == 360.0
    assert not coord._monthly_report_due(NOW)
    payload = coord.monthly_report_payload("en")
    assert payload["months"][0] == "2026-12" and len(payload["months"]) == 13
    assert payload["reports"]["2026-11"]["text"]["title"] == "November 2026"
    assert payload["reports"]["2026-11"]["analysis"]["facts"]["soc_mean"] == 80.0
    assert payload["reports"]["2026-11"]["ai"] is None
    assert not coord.hass.services.async_call.called


@pytest.mark.asyncio
async def test_no_data_waits_a_day(monkeypatch):
    coord = _coord(monkeypatch, _Store())
    coord.async_monthly_report_run = AsyncMock(return_value=None)
    await coord._async_auto_monthly_report(NOW)
    assert not coord._monthly_report_due(NOW + timedelta(hours=23))
    assert coord._monthly_report_due(NOW + timedelta(hours=25))
