"""Tarif-Zeitmaschine: Preisaufbau, Abrechnung, Akku-Simulation, Vergleich."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro import tariff_replay as tr
from custom_components.e3dc_maestro.modul3 import (
    ZONE_HT,
    ZONE_NT,
    ZONE_ST,
    Modul3Profile,
    Modul3Window,
    Modul3Zone,
)
from custom_components.e3dc_maestro.tariff_replay import (
    BatterySpec,
    TariffSpec,
    bill,
    bill_parts,
    calibration_pct,
    hourly_prices,
    run_comparison,
    simulate_maestro,
    simulate_self_consumption,
)

UTC = dt.timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")


@dataclass
class Rec:
    timestamp: dt.datetime
    pv_kwh: float = 0.0
    house_kwh: float = 0.0
    grid_in_kwh: float = 0.0
    grid_out_kwh: float = 0.0
    batt_charge_kwh: float = 0.0
    batt_discharge_kwh: float = 0.0


def _hours(start: dt.datetime, n: int) -> list[dt.datetime]:
    return [start + dt.timedelta(hours=i) for i in range(n)]


def _local(h: dt.datetime) -> dt.datetime:
    return h.astimezone(BERLIN)


def _profile(add_to_curve: bool = True, quarters=frozenset({1, 2, 3, 4})) -> Modul3Profile:
    zones = {
        ZONE_NT: Modul3Zone(4.0, (Modul3Window(0.0, 5.0),)),
        ZONE_ST: Modul3Zone(10.0, ()),
        ZONE_HT: Modul3Zone(12.0, (Modul3Window(17.0, 21.0),)),
    }
    return Modul3Profile(
        enabled=True, add_to_curve=add_to_curve, vat="off", zones=zones, quarters=quarters
    )


def _battery(**kw) -> BatterySpec:
    base = dict(capacity_kwh=10.0, floor_pct=10.0, ceiling_pct=100.0, max_charge_kw=5.0,
                max_discharge_kw=5.0, efficiency=0.9)
    base.update(kw)
    return BatterySpec(**base)


FIXED = TariffSpec(key="fix", name="Fest", kind="fixed", energy_price_eur_kwh=0.30,
                   base_fee_eur_month=10.0, feed_in_price_eur_kwh=0.08)
DYN = TariffSpec(key="dyn", name="Dyn", kind="dynamic", markup_eur_kwh=0.05, vat_percent=19.0,
                 base_fee_eur_month=5.0, feed_in_price_eur_kwh=0.08)


# ------------------------------------------------------------------ Preise


def test_fixed_price_flat():
    hours = _hours(dt.datetime(2026, 1, 10, tzinfo=UTC), 48)
    prices, missing = hourly_prices(FIXED, hours, {}, None, BERLIN)
    assert prices == [0.30] * 48 and missing == 0


def test_dynamic_vat_and_markup():
    hours = _hours(dt.datetime(2026, 1, 10, tzinfo=UTC), 3)
    spot = {h: 0.10 for h in hours}
    prices, missing = hourly_prices(DYN, hours, spot, None, BERLIN)
    assert missing == 0
    assert prices == [pytest.approx(0.10 * 1.19 + 0.05)] * 3


def test_dynamic_use_actual_prices_skips_vat_and_markup():
    spec = TariffSpec(key="a", name="A", kind="dynamic", markup_eur_kwh=0.5, use_actual_prices=True)
    hours = _hours(dt.datetime(2026, 1, 10, tzinfo=UTC), 2)
    prices, _ = hourly_prices(spec, hours, {hours[0]: 0.31, hours[1]: 0.12}, None, BERLIN)
    assert prices == [0.31, 0.12]


def test_spot_lookup_independent_of_key_tz():
    hours = _hours(dt.datetime(2026, 1, 10, tzinfo=UTC), 1)
    spot = {hours[0].astimezone(BERLIN): 0.20}
    prices, missing = hourly_prices(DYN, hours, spot, None, BERLIN)
    assert missing == 0 and prices[0] == pytest.approx(0.20 * 1.19 + 0.05)


def test_modul3_fixed_uses_st_as_fixed_price():
    spec = TariffSpec(key="f", name="F", kind="fixed", energy_price_eur_kwh=0.30, modul3=True)
    hours = _hours(dt.datetime(2026, 1, 10, 0, tzinfo=UTC), 24)  # 01:00..00:00 lokal
    prices, _ = hourly_prices(spec, hours, {}, _profile(), BERLIN)
    by_local = {_local(h).hour: p for h, p in zip(hours, prices)}
    assert by_local[12] == pytest.approx(0.30)                # ST
    assert by_local[2] == pytest.approx(0.30 - 0.10 + 0.04)   # NT
    assert by_local[18] == pytest.approx(0.30 - 0.10 + 0.12)  # HT


def test_modul3_flag_off_or_profile_none_gives_plain_price():
    hours = _hours(dt.datetime(2026, 1, 10, tzinfo=UTC), 24)
    spec_off = TariffSpec(key="f", name="F", kind="fixed", energy_price_eur_kwh=0.30, modul3=False)
    assert set(hourly_prices(spec_off, hours, {}, _profile(), BERLIN)[0]) == {0.30}
    spec_on = TariffSpec(key="f", name="F", kind="fixed", energy_price_eur_kwh=0.30, modul3=True)
    assert set(hourly_prices(spec_on, hours, {}, None, BERLIN)[0]) == {0.30}


def test_modul3_fixed_ignores_add_to_curve():
    spec = TariffSpec(key="f", name="F", kind="fixed", energy_price_eur_kwh=0.30, modul3=True)
    hours = _hours(dt.datetime(2026, 1, 10, 0, tzinfo=UTC), 24)
    a, _ = hourly_prices(spec, hours, {}, _profile(add_to_curve=True), BERLIN)
    b, _ = hourly_prices(spec, hours, {}, _profile(add_to_curve=False), BERLIN)
    assert a == b


def test_modul3_fixed_quarter_without_modul3_is_flat():
    spec = TariffSpec(key="f", name="F", kind="fixed", energy_price_eur_kwh=0.30, modul3=True)
    hours = _hours(dt.datetime(2026, 5, 10, tzinfo=UTC), 24)  # Q2
    prices, _ = hourly_prices(spec, hours, {}, _profile(quarters=frozenset({1, 3})), BERLIN)
    assert set(prices) == {0.30}
    prices_q1, _ = hourly_prices(
        spec, _hours(dt.datetime(2026, 2, 10, tzinfo=UTC), 24), {}, _profile(quarters=frozenset({1, 3})), BERLIN
    )
    assert len(set(prices_q1)) == 3


def test_modul3_dynamic_adds_zone_fee_to_curve():
    hours = _hours(dt.datetime(2026, 1, 10, 0, tzinfo=UTC), 24)
    spot = {h: 0.10 for h in hours}
    prices, _ = hourly_prices(
        TariffSpec(key="d", name="D", kind="dynamic", vat_percent=0.0, modul3=True),
        hours, spot, _profile(), BERLIN,
    )
    by_local = {_local(h).hour: p for h, p in zip(hours, prices)}
    assert by_local[2] == pytest.approx(0.10 + 0.04)
    assert by_local[12] == pytest.approx(0.10 + 0.10)
    assert by_local[19] == pytest.approx(0.10 + 0.12)


def test_modul3_dynamic_respects_add_to_curve_false():
    hours = _hours(dt.datetime(2026, 1, 10, 0, tzinfo=UTC), 24)
    spot = {h: 0.10 for h in hours}
    spec = TariffSpec(key="d", name="D", kind="dynamic", vat_percent=0.0, modul3=True)
    prices, _ = hourly_prices(spec, hours, spot, _profile(add_to_curve=False), BERLIN)
    assert prices == [pytest.approx(0.10)] * 24


def test_modul3_quarter_hour_window_averaged_within_hour():
    # NT 22:15-06:00 → Stunde 22:00 besteht zu 3/4 aus NT, 1/4 aus ST.
    profile = Modul3Profile(
        enabled=True, vat="off",
        zones={
            ZONE_NT: Modul3Zone(0.0, (Modul3Window(22.25, 6.0),)),
            ZONE_ST: Modul3Zone(10.0, ()),
            ZONE_HT: Modul3Zone(0.0, ()),
        },
    )
    spec = TariffSpec(key="d", name="D", kind="dynamic", vat_percent=0.0, modul3=True)
    h = dt.datetime(2026, 1, 10, 21, tzinfo=UTC)  # 22:00 lokal
    prices, _ = hourly_prices(spec, [h], {h: 0.0}, profile, BERLIN)
    assert prices[0] == pytest.approx(0.10 * 0.25)


def test_missing_spot_filled_with_same_local_day_mean_then_overall():
    hours = _hours(dt.datetime(2026, 1, 10, 0, tzinfo=UTC), 48)  # lokal 01:00 10.1. .. 00:00 12.1.
    spec = TariffSpec(key="d", name="D", kind="dynamic", vat_percent=0.0)
    spot = {h: (0.10 if _local(h).date().day == 10 else 0.30) for h in hours}
    gap_day10 = hours[5]
    gap_day11 = hours[30]
    del spot[gap_day10], spot[gap_day11]
    prices, missing = hourly_prices(spec, hours, spot, None, BERLIN)
    assert missing == 2
    assert prices[5] == pytest.approx(0.10)
    assert prices[30] == pytest.approx(0.30)


def test_missing_spot_without_same_day_uses_overall_mean():
    hours = _hours(dt.datetime(2026, 1, 9, 23, tzinfo=UTC), 48)  # lokal 10.1. und 11.1.
    spec = TariffSpec(key="d", name="D", kind="dynamic", vat_percent=0.0)
    day_hours = [h for h in hours if _local(h).day == 10]
    other = [h for h in hours if _local(h).day == 11]
    spot = {h: 0.20 for h in other[:-1]}
    # lokaler 11.1. hat 1 Lücke (letzte Stunde), der 10.1. gar keine Daten
    prices, missing = hourly_prices(spec, hours, spot, None, BERLIN)
    assert missing == len(day_hours) + 1
    assert all(p == pytest.approx(0.20) for p in prices)


def test_all_spot_missing_fills_zero():
    hours = _hours(dt.datetime(2026, 1, 10, tzinfo=UTC), 3)
    prices, missing = hourly_prices(DYN, hours, {}, None, BERLIN)
    assert missing == 3 and prices == [0.05] * 3


# ------------------------------------------------------------------ Abrechnung


def test_bill_includes_base_fee_and_feed_in():
    cost = bill([2.0, 1.0], [1.0, 0.0], [0.30, 0.40], FIXED, months_covered=2.0)
    assert cost == pytest.approx(2 * 0.30 + 1 * 0.40 - 1.0 * 0.08 + 20.0)
    imported, credited, base = bill_parts([2.0, 1.0], [1.0, 0.0], [0.30, 0.40], FIXED, 2.0)
    assert imported == pytest.approx(1.0)
    assert credited == pytest.approx(0.08)
    assert base == pytest.approx(20.0)
    assert imported - credited + base == pytest.approx(cost)


def test_bill_empty_only_base_fee():
    assert bill([], [], [], FIXED, 1.5) == pytest.approx(15.0)


# ------------------------------------------------------------------ Selbstverbrauch


def _day_profile_records(days: int, start=dt.datetime(2026, 1, 10, tzinfo=UTC)) -> list[Rec]:
    recs = []
    for h in _hours(start, days * 24):
        lh = _local(h).hour
        pv = 3.0 if 9 <= lh <= 15 else 0.0
        house = 1.5 if 17 <= lh <= 21 else 0.4
        recs.append(Rec(h, pv_kwh=pv, house_kwh=house))
    return recs


def test_self_consumption_bounds_and_energy_balance():
    recs = _day_profile_records(5)
    bat = _battery()
    sim = simulate_self_consumption(recs, bat)
    # Nachrechnen mit eigenem Akku: Grenzen und Energieerhaltung.
    batt = tr._Battery(bat)
    for r in recs:
        tr._step(batt, r.pv_kwh - r.house_kwh, 0.0, True)
        assert batt.floor - 1e-9 <= batt.stored <= batt.ceil + 1e-9
    pv = sum(r.pv_kwh for r in recs)
    house = sum(r.house_kwh for r in recs)
    stored_gain = batt.stored - batt.floor
    losses = pv + sum(sim.grid_in) - house - sum(sim.grid_out) - stored_gain
    assert losses >= -1e-9          # keine Energie erzeugt
    assert losses > 0               # Wirkungsgrad < 1
    assert all(i >= 0 and o >= 0 for i, o in zip(sim.grid_in, sim.grid_out))
    assert sim.cycles > 0 and sim.grid_charge_kwh == 0.0


def test_self_consumption_starts_at_floor_and_respects_rate():
    # Erste Stunde: Defizit, Akku auf Boden → alles aus dem Netz
    recs = [Rec(dt.datetime(2026, 1, 10, tzinfo=UTC), house_kwh=1.0)]
    assert simulate_self_consumption(recs, _battery()).grid_in == [1.0]
    # 20 kWh Überschuss bei 5 kW: höchstens 5 kWh AC geladen
    recs = [Rec(dt.datetime(2026, 1, 10, tzinfo=UTC), pv_kwh=20.0)]
    sim = simulate_self_consumption(recs, _battery(capacity_kwh=100.0))
    assert sim.grid_out == [pytest.approx(15.0)]


def test_self_consumption_full_battery_exports_rest():
    recs = [Rec(dt.datetime(2026, 1, 10, tzinfo=UTC) + dt.timedelta(hours=i), pv_kwh=5.0)
            for i in range(6)]
    sim = simulate_self_consumption(recs, _battery())
    room_ac = (10.0 - 1.0) / (0.9 ** 0.5)
    assert sum(sim.grid_out) == pytest.approx(30.0 - room_ac)


# ------------------------------------------------------------------ Maestro


def _night_cheap_prices(hours):
    return [0.10 if _local(h).hour < 5 else 0.40 for h in hours]


def _evening_records(days: int) -> list[Rec]:
    recs = []
    for h in _hours(dt.datetime(2026, 1, 9, 23, tzinfo=UTC), days * 24):  # lokal 00:00
        lh = _local(h).hour
        recs.append(Rec(h, house_kwh=1.5 if 17 <= lh <= 21 else 0.2))
    return recs


def test_maestro_charges_cheap_night_for_expensive_evening():
    recs = _evening_records(3)
    prices = _night_cheap_prices([r.timestamp for r in recs])
    bat = _battery(min_spread=0.05)
    sim = simulate_maestro(recs, prices, bat, 0.08, BERLIN)
    base = simulate_self_consumption(recs, bat)
    assert sim.grid_charge_kwh > 10.0
    night_in = sum(i for r, i in zip(recs, sim.grid_in) if _local(r.timestamp).hour < 5)
    eve_in = sum(i for r, i in zip(recs, sim.grid_in) if 17 <= _local(r.timestamp).hour <= 21)
    base_eve = sum(i for r, i in zip(recs, base.grid_in) if 17 <= _local(r.timestamp).hour <= 21)
    assert night_in > 15.0
    assert eve_in < base_eve * 0.5
    cost_maestro = sum(i * p for i, p in zip(sim.grid_in, prices))
    cost_base = sum(i * p for i, p in zip(base.grid_in, prices))
    assert cost_maestro < cost_base
    assert sim.cycles > base.cycles


def test_maestro_respects_bounds_and_rate():
    recs = _evening_records(3)
    prices = _night_cheap_prices([r.timestamp for r in recs])
    sim = simulate_maestro(recs, prices, _battery(min_spread=0.05), 0.08, BERLIN)
    for r, i in zip(recs, sim.grid_in):
        assert i <= r.house_kwh + 5.0 + 1e-9  # Bedarf + max. 5 kWh Netzladung


def test_maestro_does_nothing_on_flat_tariff():
    recs = _day_profile_records(4)
    bat = _battery()
    sim = simulate_maestro(recs, [0.30] * len(recs), bat, 0.08, BERLIN, day_ahead_known=True)
    base = simulate_self_consumption(recs, bat)
    assert sim.grid_charge_kwh == 0.0
    assert sim.grid_in == pytest.approx(base.grid_in)
    assert sim.grid_out == pytest.approx(base.grid_out)


def test_maestro_small_spread_below_min_spread_no_grid_charge():
    recs = _evening_records(3)
    prices = [0.30 if _local(r.timestamp).hour < 5 else 0.34 for r in recs]
    sim = simulate_maestro(recs, prices, _battery(min_spread=0.08), 0.08, BERLIN)
    assert sim.grid_charge_kwh == 0.0


def test_maestro_hourly_replan_also_charges():
    recs = _evening_records(2)
    prices = _night_cheap_prices([r.timestamp for r in recs])
    sim = simulate_maestro(recs, prices, _battery(min_spread=0.05), 0.08, BERLIN,
                           replan_local_hours=None)
    assert sim.grid_charge_kwh > 10.0


def test_day_ahead_visibility(monkeypatch):
    recs = _evening_records(3)
    hours = [r.timestamp for r in recs]
    prices = _night_cheap_prices(hours)
    calls: list[tuple[int, list[float]]] = []
    real = tr.plan_price_charging

    def spy(**kw):
        calls.append((len(kw["slot_hours"]), kw["prices"]))
        return real(**kw)

    monkeypatch.setattr(tr, "plan_price_charging", spy)
    simulate_maestro(recs, prices, _battery(), 0.08, BERLIN)
    # Zuordnung Plan → Startzeit über die Reihenfolge: 00:00 und 13:00 je Tag.
    # Der letzte 13:00-Horizont (nur flacher Rest) braucht keinen Plan.
    starts = [i for i, r in enumerate(recs) if _local(r.timestamp).hour in (0, 13)][:-1]
    assert len(calls) == len(starts)
    for (n, _), i in zip(calls, starts):
        lh = _local(recs[i].timestamp)
        end_today = 24 - lh.hour
        if lh.hour < 13:
            assert n == end_today                      # nur heute bekannt
        else:
            assert n == min(end_today + 24, len(recs) - i)  # + morgen


def test_fixed_tariff_horizon_covers_tomorrow_before_13(monkeypatch):
    recs = _evening_records(3)
    prices = [0.30 + 0.05 * (_local(r.timestamp).hour == 18) for r in recs]
    lens: list[int] = []
    real = tr.plan_price_charging
    monkeypatch.setattr(tr, "plan_price_charging",
                        lambda **kw: (lens.append(len(kw["slot_hours"])), real(**kw))[1])
    simulate_maestro(recs, prices, _battery(), 0.08, BERLIN, day_ahead_known=True)
    assert lens[0] == 48


def test_maestro_does_not_exploit_tomorrow_before_13():
    # Heute teuer-normal, morgen früh extrem billig: vor 13:00 des Vortags
    # darf nicht auf morgen früh gewartet werden. Der 00:00-Plan kennt nur heute.
    recs = _evening_records(2)
    hours = [r.timestamp for r in recs]
    prices = [0.40] * len(recs)
    for i, h in enumerate(hours):
        if i >= 24 and _local(h).hour < 5:
            prices[i] = 0.01
    sim_a = simulate_maestro(recs, prices, _battery(), 0.08, BERLIN, replan_local_hours=(0,))
    # Änderung der Preise von morgen darf Verhalten von heute (vor 13:00 Folgetag-Wissen) nicht ändern
    prices_b = list(prices)
    for i in range(24, len(prices_b)):
        prices_b[i] = 5.0
    sim_b = simulate_maestro(recs, prices_b, _battery(), 0.08, BERLIN, replan_local_hours=(0,))
    assert sim_a.grid_in[:24] == pytest.approx(sim_b.grid_in[:24])


# ------------------------------------------------------------------ Kalibrierung


def test_calibration_zero_when_real_equals_sim():
    recs = _day_profile_records(3)
    sim = simulate_self_consumption(recs, _battery())
    for r, i, o in zip(recs, sim.grid_in, sim.grid_out):
        r.grid_in_kwh, r.grid_out_kwh = i, o
    assert calibration_pct(recs, sim) == pytest.approx(0.0)


def test_calibration_signed_deviation():
    recs = [Rec(dt.datetime(2026, 1, 10, tzinfo=UTC), grid_in_kwh=100.0)]
    assert calibration_pct(recs, tr.SimResult([110.0], [0.0])) == pytest.approx(10.0)
    assert calibration_pct(recs, tr.SimResult([80.0], [0.0])) == pytest.approx(-20.0)


def test_calibration_zero_real_import():
    recs = [Rec(dt.datetime(2026, 1, 10, tzinfo=UTC))]
    assert calibration_pct(recs, tr.SimResult([0.0], [0.0])) == 0.0
    assert calibration_pct(recs, tr.SimResult([1.0], [0.0])) == 100.0


# ------------------------------------------------------------------ Vergleich


def _year_like(days: int) -> list[Rec]:
    recs = _day_profile_records(days)
    sim = simulate_self_consumption(recs, _battery())
    for r, i, o in zip(recs, sim.grid_in, sim.grid_out):
        r.grid_in_kwh, r.grid_out_kwh = i, o
    return recs


def test_too_little_data_status():
    res = run_comparison(_year_like(30), [FIXED], _battery(), {}, None, BERLIN)
    assert res.status == "too_little_data"
    assert res.tariffs == []
    d = res.to_dict()
    assert d["status"] == "too_little_data" and d["tariffs"] == []
    json.dumps(d)


def test_comparison_scales_to_year_and_savings_vs_current():
    recs = _year_like(73)  # 1/5 Jahr
    cheap = TariffSpec(key="c", name="C", kind="fixed", energy_price_eur_kwh=0.20,
                       feed_in_price_eur_kwh=0.08)
    res = run_comparison(recs, [FIXED, cheap], _battery(), {}, None, BERLIN)
    assert res.status == "ok" and res.scaled_to_year
    assert res.calibration_pct == pytest.approx(0.0)
    cur, other = res.tariffs
    in_, out_ = sum(r.grid_in_kwh for r in recs), sum(r.grid_out_kwh for r in recs)
    months = 73 * 24 * 12.0 / (365.25 * 24.0)
    raw = in_ * 0.30 - out_ * 0.08 + 10.0 * months
    assert cur.cost_real_flows_eur == pytest.approx(raw * 365 / 73)
    assert cur.import_real_eur - cur.feed_in_real_eur + cur.base_fee_eur == pytest.approx(
        cur.cost_real_flows_eur
    )
    assert cur.feed_in_real_eur == pytest.approx(out_ * 0.08 * 365 / 73)
    assert sum(cur.monthly_import_real_eur) - sum(cur.monthly_feed_in_real_eur) + 10.0 * months == pytest.approx(raw)
    # Flache Festpreise: Maestro ändert nichts
    assert cur.cost_maestro_eur == pytest.approx(cur.cost_real_flows_eur)
    assert cur.grid_charge_kwh == 0.0 and cur.extra_cycles == pytest.approx(0.0)
    assert cur.savings_real_flows_vs_current_eur == 0.0
    assert other.savings_real_flows_vs_current_eur == pytest.approx(
        cur.cost_real_flows_eur - other.cost_real_flows_eur)
    assert other.savings_maestro_vs_current_eur > 0
    # Monatswerte unskaliert, 12 Buckets, Jan = 0
    assert len(cur.monthly_real_flows_eur) == 12
    assert sum(cur.monthly_real_flows_eur) == pytest.approx(raw)
    assert cur.monthly_real_flows_eur[0] > 0 and cur.monthly_real_flows_eur[5] == 0.0


def test_comparison_full_year_not_scaled():
    res = run_comparison(_year_like(365), [FIXED], _battery(), {}, None, BERLIN)
    assert not res.scaled_to_year and res.status == "ok"


def test_comparison_dynamic_maestro_cheaper_and_json():
    # Nur 60 Tage: ein dynamischer Tarif mit Nachtspread → Maestro schlägt Echtflüsse
    recs = _evening_records(60)
    hours = [r.timestamp for r in recs]
    bat = _battery(min_spread=0.05)
    sim = simulate_self_consumption(recs, bat)
    for r, i, o in zip(recs, sim.grid_in, sim.grid_out):
        r.grid_in_kwh, r.grid_out_kwh = i, o
    spot = {h: (0.02 if _local(h).hour < 5 else 0.25) for h in hours}
    spot.pop(hours[100])
    res = run_comparison(recs, [FIXED, DYN], bat, spot, None, BERLIN)
    dyn = res.tariffs[1]
    assert dyn.missing_price_hours == 1
    assert dyn.cost_maestro_eur < dyn.cost_real_flows_eur
    assert dyn.grid_charge_kwh > 0 and dyn.extra_cycles > 0
    d = res.to_dict()
    assert json.loads(json.dumps(d)) == d
    assert d["resolution"] == "hourly"
    assert set(d) == {"status", "days_covered", "scaled_to_year", "calibration_pct",
                      "resolution", "tariffs"}
    assert len(d["tariffs"][1]["monthly_maestro_eur"]) == 12


def test_comparison_actual_prices_used_for_actual_tariff():
    recs = _year_like(60)
    hours = [r.timestamp for r in recs]
    spec = TariffSpec(key="a", name="A", kind="dynamic", use_actual_prices=True)
    res = run_comparison(recs, [spec], _battery(), {h: 9.0 for h in hours}, None, BERLIN,
                         actual_prices={h: 0.25 for h in hours})
    in_ = sum(r.grid_in_kwh for r in recs)
    assert res.tariffs[0].cost_real_flows_eur == pytest.approx(in_ * 0.25 * 365 / 60)
    assert res.tariffs[0].missing_price_hours == 0


def test_comparison_actual_prices_missing_counts_hours():
    recs = _year_like(60)
    spec = TariffSpec(key="a", name="A", kind="dynamic", use_actual_prices=True)
    res = run_comparison(recs, [spec], _battery(), {}, None, BERLIN)
    assert res.tariffs[0].missing_price_hours == len(recs)


# ------------------------------------------------------------------ Sommerzeit


def test_dst_spring_forward_day_prices_and_simulation():
    # 29.3.2026: lokal nur 23 Stunden; NT 0-5 → lokal 00,01,03,04 = 4 NT-Stunden
    start = dt.datetime(2026, 3, 28, 23, tzinfo=UTC)  # 00:00 CET
    hours = _hours(start, 23)
    assert [_local(h).hour for h in hours][:4] == [0, 1, 3, 4]
    spec = TariffSpec(key="f", name="F", kind="fixed", energy_price_eur_kwh=0.30, modul3=True)
    prices, _ = hourly_prices(spec, hours, {}, _profile(), BERLIN)
    assert sum(1 for p in prices if p == pytest.approx(0.30 - 0.10 + 0.04)) == 4

    recs = []
    for h in _hours(dt.datetime(2026, 3, 27, 23, tzinfo=UTC), 72):
        lh = _local(h).hour
        recs.append(Rec(h, house_kwh=1.5 if 17 <= lh <= 21 else 0.2))
    p = _night_cheap_prices([r.timestamp for r in recs])
    sim = simulate_maestro(recs, p, _battery(min_spread=0.05), 0.08, BERLIN)
    assert len(sim.grid_in) == 72 and sim.grid_charge_kwh > 0


def test_dst_fall_back_day_replans_once_per_local_hour(monkeypatch):
    # 25.10.2026: lokal 25 Stunden, 02:00 kommt doppelt.
    start = dt.datetime(2026, 10, 24, 22, tzinfo=UTC)  # 00:00 CEST
    recs = [Rec(h, house_kwh=0.5) for h in _hours(start, 25 + 24)]
    prices = [0.30 + 0.01 * (i % 7) for i in range(len(recs))]
    n_calls = []
    real = tr.plan_price_charging
    monkeypatch.setattr(tr, "plan_price_charging",
                        lambda **kw: (n_calls.append(len(kw["slot_hours"])), real(**kw))[1])
    simulate_maestro(recs, prices, _battery(), 0.08, BERLIN, replan_local_hours=None)
    # 25 Stunden am Wechseltag; jede Stunde ein Plan oder Plan folgen: nie mehr Pläne als Stunden
    assert 0 < len(n_calls) <= len(recs)
    assert n_calls[0] == 25  # Ortstag 25.10. hat 25 Stunden
