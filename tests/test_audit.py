"""Audit: Jahressimulation, Prüfungen, Texte und Hintergrundlauf (erfundene Anlage)."""
from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro import audit, audit_text
from custom_components.e3dc_maestro import coordinator_audit as ca
from custom_components.e3dc_maestro.battery_sizing import HourlyRecord
from custom_components.e3dc_maestro.const import PHASE_FEED_IN_LIMIT
from custom_components.e3dc_maestro.control_engine import MaestroParams
from custom_components.e3dc_maestro.forecast import simulate_next_24h
from custom_components.e3dc_maestro.year_replay import ReplayCancelled, build_days, run_year

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 7, 1, 12, tzinfo=UTC)
CAPACITY = 10.0

PARAMS = MaestroParams(
    battery_capacity_kwh=CAPACITY, installed_kwp=10.0, inverter_power=10000, max_charge_power=5000,
    charge_target=100, charge_threshold=0, charge_ramp_disabled=True, spreading_enabled=False,
    lower_corridor_pause_enabled=False, curtailment_guard_enabled=False, feed_in_limit_percent=100,
    seasonal_reserve_enabled=True, adaptive_reserve_enabled=True, adaptive_reserve_max_soc=80,
    fixed_buy_price=0.30, feed_in_price=0.08, astro_latitude=48.0, astro_longitude=11.0,
)


def _records(days: int, *, end: datetime = NOW, peak: float = 4.0) -> list[HourlyRecord]:
    """Haus mit 0,8 kW Dauerlast und Sonnenbogen, Akku pendelt zwischen leer und voll."""
    out = []
    soc = 5.0
    start = end.replace(hour=0) - timedelta(days=days)
    for i in range(days * 24):
        ts = start + timedelta(hours=i)
        pv = max(0.0, math.sin((ts.hour - 5) / 14 * math.pi)) * peak if 5 <= ts.hour <= 19 else 0.0
        net = pv - 0.8
        charge = min(max(net, 0.0), 10.0 - soc)
        discharge = min(max(-net, 0.0), soc)
        soc += charge - discharge
        out.append(
            HourlyRecord(ts, pv, 0.8, max(0.0, -net - discharge), max(0.0, net - charge),
                         charge, discharge, 0.0, 0.0)
        )
    return out


def _input(records: list[HourlyRecord], **kw) -> audit.AuditInput:
    base = {
        "params": PARAMS, "options": {k: "sensor.x" for k in audit._SIZING_KEYS}, "records": records,
        "tz": BERLIN, "now": NOW, "max_discharge_w": 5000.0, "home": (48.0, 11.0),
    }
    return audit.AuditInput(**{**base, **kw})


def _one(result: dict, check: str) -> dict:
    return next(c for c in result["checks"] if c["id"] == check)


# ------------------------------------------------------------------ Simulation


def _sim(params: MaestroParams, pv: list[float], house: list[float], **kw):
    return simulate_next_24h(
        soc=kw.pop("soc", 50.0), consumption_h=house, pv_h=pv, params=params,
        now=datetime(2026, 5, 31, 23, 45, tzinfo=UTC), battery_capacity_kwh=CAPACITY,
        max_discharge_power=5000, **kw,
    )


def test_efficiency_costs_energy_in_both_directions():
    plain = replace(PARAMS, seasonal_reserve_enabled=False)
    pv = [3000.0 if 8 <= h <= 11 else 0.0 for h in range(24)]
    house = [500.0] * 24
    for eff in (1.0, 0.81):
        r = _sim(plain, pv, house, round_trip_efficiency=eff)
        charged = sum(w for w in r.trajectory_battery_w if w > 0) / 4000
        used = -sum(w for w in r.trajectory_battery_w if w < 0) / 4000
        stored = (r.trajectory_soc[-1] - 50.0) / 100 * CAPACITY
        assert stored == pytest.approx(charged * eff**0.5 - used / eff**0.5, abs=0.05)
        assert sum(pv) / 1000 - 12 == pytest.approx(
            r.grid_feed_in_kwh - r.grid_draw_kwh + charged - used, abs=0.05
        )


def test_reserve_holds_exactly_with_losses():
    r = _sim(replace(PARAMS, adaptive_reserve_enabled=False, reserve_winter_percent=40,
                     reserve_equinox_percent=40), [0.0] * 24, [2000.0] * 24, round_trip_efficiency=0.85)
    assert min(r.trajectory_soc) == pytest.approx(40.0, abs=0.1)


def test_feed_in_limit_charges_the_excess_only_with_live_guards():
    params = replace(PARAMS, seasonal_reserve_enabled=False, feed_in_limit_percent=30, morning_cap_enabled=True,
                     morning_cap_soc=10, morning_cap_until_h=23)
    pv = [6000.0 if 9 <= h <= 13 else 0.0 for h in range(24)]
    without = _sim(params, pv, [500.0] * 24)
    guarded = _sim(params, pv, [500.0] * 24, live_guards=True)
    assert PHASE_FEED_IN_LIMIT in guarded.trajectory_phases
    assert PHASE_FEED_IN_LIMIT not in without.trajectory_phases
    assert guarded.pv_curtailed_kwh < without.pv_curtailed_kwh


def test_days_with_gaps_are_left_out_and_net_flow_is_kept():
    records = _records(3)
    records[30].pv_kwh += 1.0  # schiefer PV-Zähler ändert den Saldo nicht
    del records[50:53]
    days = build_days(records, lookback_days=14, tz=BERLIN)
    assert len(days) == 2
    for day, chunk in zip(days, (records[:24], records[24:48]), strict=True):
        net = sum(r.grid_out_kwh + r.batt_charge_kwh - r.grid_in_kwh - r.batt_discharge_kwh for r in chunk)
        assert (sum(day.pv_w) - sum(day.house_w)) / 1000 == pytest.approx(net)


def test_hourly_prices_reach_the_cost():
    records = _records(2)
    start = records[0].timestamp
    prices = {start + timedelta(hours=i): 0.50 for i in range(-3, 60)}
    kw = {"tz": BERLIN, "capacity_kwh": CAPACITY, "max_discharge_w": 5000, "efficiency": 1.0}
    dear = run_year(build_days(records, lookback_days=14, tz=BERLIN, prices=prices), PARAMS, **kw)
    cheap = run_year(build_days(records, lookback_days=14, tz=BERLIN), PARAMS, **kw)
    assert dear.import_kwh == pytest.approx(cheap.import_kwh)
    assert dear.net_eur - cheap.net_eur == pytest.approx(0.20 * cheap.import_kwh, rel=0.01)


def test_run_stops_when_the_integration_unloads():
    with pytest.raises(ReplayCancelled):
        run_year(build_days(_records(2), lookback_days=14, tz=BERLIN), PARAMS, tz=BERLIN,
                 capacity_kwh=CAPACITY, max_discharge_w=5000, efficiency=1.0, stop=lambda: True)


# -------------------------------------------------------------------- Ablauf


@pytest.fixture(scope="module", autouse=True)
def few_days():
    """Ein Lauf rechnet jede Variante durch. Drei Wochen reichen für die Tests."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(audit, "MIN_DAYS", 20)
        yield


@pytest.fixture(scope="module")
def result(few_days) -> dict:
    return audit.run_audit(_input(_records(25), has_emergency_power=True))


def test_stuck_reserve_is_found_priced_and_cross_checked(result):
    assert result["trusted"] and result["euro"] and not result["full_year"]
    assert _one(result, "3.2")["code"] == "adaptive_stuck"
    step = result["steps"][0]
    assert (step["id"], step["wish"], step["counter"]) == ("reserve_default", True, "efficiency")
    assert "seasonal_reserve_enabled" not in step["changes"]
    assert step["changes"]["adaptive_reserve_enabled"] is False
    gain = result["now"]["net"] - result["combined"]["net"]
    assert gain == pytest.approx(sum(s["gain"] for s in result["steps"]), abs=0.2)
    assert step["counter_gain"] > 0


def test_reserve_price_rises_with_the_level(result):
    total = [w + s for w, s in zip(result["reserve"]["winter"], result["reserve"]["summer"], strict=True)]
    assert total[0] == 0 and total[-1] > total[3] > 0
    assert result["reserve"]["now"] == [80, 80]


def test_good_settings_get_no_invented_advice():
    params = replace(PARAMS, seasonal_reserve_enabled=False)
    result = audit.run_audit(_input(_records(22), params=params))
    assert result["steps"] == [] and result["combined"] is None
    view = audit_text.audit_view(result, "de")
    assert view["headline"] == "Deine Einstellungen passen"


def test_short_history_gives_no_amounts():
    result = audit.run_audit(_input(_records(10)))
    assert result["steps"] == [] and _one(result, "1.7")["code"] == "history_short"
    assert _one(result, "4.3")["status"] == audit.SKIPPED
    assert audit_text.audit_view(result, "de")["reserve"] is None


def test_impossible_meter_values_block_every_saving():
    records = _records(22)
    for rec in records:
        # Zähler laufen gegeneinander: Bezug und Einspeisung zugleich viel zu hoch.
        rec.grid_in_kwh += 2.0
        rec.grid_out_kwh += 2.0
    result = audit.run_audit(_input(records))
    assert not result["trusted"] and result["steps"] == []
    view = audit_text.audit_view(result, "de")
    assert "keine Ersparnis" in view["lead"] and view["reserve"] is None


def test_changed_settings_do_not_discredit_the_simulation():
    """Heute gedrosselt, im Messjahr noch nicht: Die Simulation bleibt glaubwürdig."""
    params = replace(PARAMS, charge_target=40, seasonal_reserve_enabled=False, charge_threshold=20)
    result = audit.run_audit(_input(_records(22), params=params))
    assert result["trusted"]
    assert _one(result, "1.7")["code"] == "settings_moved"


def test_double_pv_needs_a_real_house_meter():
    records = _records(75)
    for rec in records:
        rec.pv_kwh *= 1.4
    assert audit.check_additional(_input(records))["status"] == audit.SKIPPED
    options = {"sizing_house_energy_sensor": "sensor.house"}
    assert audit.check_additional(_input(records, options=options))["code"] == "pv_double"


def test_dynamic_tariff_without_prices_counts_energy_only():
    params = replace(PARAMS, tariff_mode="dynamic")
    result = audit.run_audit(_input(_records(22), params=params))
    assert result["euro"] is False
    view = audit_text.audit_view(result, "de")
    assert view["steps"] and "Netzstrom" in view["steps"][0]["gain"]
    assert "€" not in view["headline"] + view["steps"][0]["text"]


# ------------------------------------------------------------ einzelne Prüfungen


def _power(flip: float = 1.0) -> dict:
    hours = [NOW - timedelta(hours=i) for i in range(100)]
    pv = {h: 3000.0 if i % 2 else 0.0 for i, h in enumerate(hours)}
    house = dict.fromkeys(hours, 1000.0)
    return {"pv": pv, "house": house, "battery": dict.fromkeys(hours, 0.0),
            "grid": {h: (pv[h] - 1000.0) * flip for h in hours}}


def test_wrong_grid_sign_is_named():
    assert audit.check_balance(_input([], power=_power()))["status"] == audit.OK
    found = audit.check_balance(_input([], power=_power(-1.0)))
    assert (found["code"], found["values"]["key"]) == ("balance_fix", "grid_power_invert")
    assert audit.check_balance(_input([]))["status"] == audit.SKIPPED


def test_counters_are_compared_with_power():
    power = _power()
    counters = {"house": dict.fromkeys(power["house"], 1.0), "pv": dict.fromkeys(power["pv"], 3.0)}
    found = audit.check_counters(_input([], power=power, counters=counters))
    assert [row[0] for row in found["values"]["off"]] == ["pv"]


def test_mixed_battery_hours_are_not_a_meter_fault():
    hours = [NOW - timedelta(hours=i) for i in range(100)]
    # Jede zweite Stunde lädt und entlädt der Akku, im Mittel bleibt fast nichts übrig.
    battery = {h: 100.0 if i % 2 else -1000.0 for i, h in enumerate(hours)}
    charge = {h: 0.6 if i % 2 else 0.0 for i, h in enumerate(hours)}
    discharge = {h: 0.5 if i % 2 else 1.0 for i, h in enumerate(hours)}
    inp = _input([], power={"battery": battery}, counters={"charge": charge, "discharge": discharge})
    assert audit.check_counters(inp)["status"] == audit.OK
    inp.counters["discharge"] = {h: v * 2 for h, v in discharge.items()}
    assert audit.check_counters(inp)["code"] == "counters_off"


def test_sensors_report_missing_unit_and_age():
    ok = {"key": "soc_sensor", "state": 50.0, "unit": "%", "age_min": 1.0}
    assert audit.check_sensors(_input([], sensors=[ok]))["status"] == audit.OK
    bad = [{**ok, "state": None}, {**ok, "key": "pv_power_sensor"},
           {"key": "grid_power_sensor", "state": 1.0, "unit": "W", "age_min": 90.0}]
    found = audit.check_sensors(_input([], sensors=bad))
    assert [p[1] for p in found["values"]["problems"]] == ["missing", "unit", "stale"]


@pytest.mark.parametrize(("measured", "status"), [(None, audit.SKIPPED), (9.8, audit.OK),
                                                  (9.0, audit.TIDY), (7.0, audit.CHANGE)])
def test_capacity_grades(measured, status):
    assert audit.check_capacity(_input([], measured_capacity_kwh=measured))["status"] == status


def test_grid_event_needs_all_three_phases():
    at = NOW.timestamp() * 1000
    log = [{"msg": f"0x1: Netz L{p}Min", "time": at} for p in (1, 2, 3)]
    log += [{"msg": "0x1: Netz L1Min", "time": at - 864e5 * 3}, {"msg": None, "time": None}]
    assert audit.grid_events(log, BERLIN) == ["2026-07-01"]


def test_reserve_conflicts():
    check = audit.check_reserve_conflicts
    assert check(_input([], params=replace(PARAMS, fixed_reserve_enabled=True)), 20)["code"] == "reserve_fixed_wins"
    assert check(_input([], params=replace(PARAMS, seasonal_reserve_enabled=False)), 0)["code"] == "adaptive_idle"
    assert check(_input([], params=replace(PARAMS, charge_target=70)), 80)["code"] == "reserve_above_target"


def test_device_values_are_compared():
    device = {"chargeMax": 9000.0, "deratePercent": 60.0, "installedPeak": 12.0}
    inp = _input([], device=device)
    assert audit.check_power_limits(inp)["status"] == audit.CHANGE
    assert audit.check_feed_in(inp)["code"] == "limit_device"
    assert audit.check_kwp(inp)["code"] == "kwp_device"
    assert audit.check_location(_input([], home=(52.5, 13.4)))["status"] == audit.CHANGE


# --------------------------------------------------------------------- Texte


def test_both_languages_cover_the_same_texts():
    for table in (audit_text._T, audit_text._STEPS, audit_text._NAMES, audit_text.TITLES, audit_text._PROBLEMS):
        assert table["de"].keys() == table["en"].keys()


def test_every_lever_has_a_text():
    variants = [
        MaestroParams(), PARAMS,
        MaestroParams(two_tier_enabled=True, astro_enabled=True, morning_cap_enabled=True, charge_threshold=10,
                      morning_discharge_mode="passive", seasonal_grid_charge_enabled=True),
    ]
    for params in variants:
        for binding in (True, False):
            for lever in audit._levers(params, 30.0, binding):
                assert lever.id in audit_text._STEPS["de"]
                assert set(lever.changes) <= audit_text._NAMES["de"].keys()


@pytest.fixture(scope="module")
def busy_result(few_days) -> dict:
    """Möglichst viele Funktionen und Befunde auf einmal."""
    p = replace(PARAMS, storm_reserve_enabled=True, outage_loads_enabled=True, charge_target=70,
                seasonal_grid_charge_enabled=True, charge_threshold=10, morning_cap_enabled=True,
                charge_ramp_disabled=False)
    return audit.run_audit(_input(
        _records(22), params=p, has_emergency_power=True, storm_sensor_ok=True, control_active=False,
        measured_capacity_kwh=8.5, power=_power(-1.0), device={"chargeMax": 9000.0},
        counters={"pv": dict.fromkeys(_power()["pv"], 3.0)}, consumer_count=1,
        consumers=[dict.fromkeys(_power()["house"], 200.0)], journal={"d": {"grid_kwh": {"emergency": 3.0}}},
        device_log=[{"msg": f"Netz L{i}Min", "time": NOW.timestamp() * 1000} for i in (1, 2, 3)],
        options={"outage_notify_targets": ["x"]},
    ))


@pytest.mark.parametrize("lang", ["de", "en"])
def test_view_has_no_open_placeholders(result, busy_result, lang):
    for res in (result, busy_result):
        view = audit_text.audit_view(res, lang)
        texts = [view["headline"], view["lead"], view["method"], *view["notes"]]
        texts += [c["text"] for a in view["areas"] for c in a["checks"]] + [s["text"] for s in view["steps"]]
        assert all(texts) and not any("{" in t or "–" in t or "None" in t for t in texts)
        assert [a["id"] for a in view["areas"]] == [str(n) for n in range(1, 12)]
        assert sum(len(a["checks"]) for a in view["areas"]) == 65


# --------------------------------------------------------------- Koordinator


class _Coord(ca.CoordinatorAuditMixin):
    def __init__(self, monkeypatch, store) -> None:
        monkeypatch.setattr(ca, "Store", lambda *_a, **_k: store)
        self.hass = MagicMock()
        self.hass.async_add_executor_job = AsyncMock(side_effect=lambda f, *a: f(*a))
        self.hass.states.get = lambda _e: None
        self.hass.config = SimpleNamespace(latitude=48.0, longitude=11.0, time_zone="Europe/Berlin")
        self.entry = SimpleNamespace(options={}, entry_id="e1")
        self._active_params = PARAMS
        self._capacity = SimpleNamespace(measured_kwh=lambda: None)
        self._report_journal: dict = {}
        self._shutting_down = False
        self.regelung_aktiv = True
        self.tasks: list = []
        self._init_audit(self.hass, "e1")

    def _create_background_task(self, coro, _name) -> None:
        self.tasks.append(coro)

    def _tariff_replay_tz(self):
        return BERLIN

    def _refresh_max_discharge_power(self):
        return None

    def _additional_power_entity_ids(self, _opts):
        return []

    def _additional_total_entity_ids(self, _opts):
        return []


@pytest.mark.asyncio
async def test_background_run_stores_the_result_once(monkeypatch):
    store = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    coord = _Coord(monkeypatch, store)
    monkeypatch.setattr(ca, "dt_util", SimpleNamespace(now=lambda: NOW, as_utc=lambda d: d.astimezone(UTC)))
    monkeypatch.setattr(coord, "_audit_own_entity", lambda _key: None)
    monkeypatch.setattr(
        ca, "SizingDataLoader",
        lambda *_a: SimpleNamespace(load_hourly_records=AsyncMock(return_value=_records(10))),
    )
    assert coord.start_audit() and not coord.start_audit()
    assert coord.audit_payload("de")["running"]
    await coord.tasks[0]
    payload = coord.audit_payload("en")
    assert not payload["running"] and payload["error"] is None
    assert payload["result"]["days"] == 10
    store.async_save.assert_awaited_once()

    store.async_load = AsyncMock(return_value=store.async_save.await_args.args[0])
    again = _Coord(monkeypatch, store)
    await again._async_load_audit()
    assert again.audit_result == coord.audit_result


@pytest.mark.asyncio
async def test_failed_run_keeps_the_old_result(monkeypatch):
    coord = _Coord(monkeypatch, SimpleNamespace(async_save=AsyncMock()))
    coord.audit_result = {"checks": []}
    monkeypatch.setattr(coord, "_async_audit_input", AsyncMock(side_effect=OSError("db")))
    coord.start_audit()
    await coord.tasks[0]
    assert (coord.audit_error, coord.audit_running, coord.audit_result) == ("failed", False, {"checks": []})
