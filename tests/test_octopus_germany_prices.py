"""Octopus Germany: Preise aus ``price_combinations`` und ``timeslots``."""
from __future__ import annotations

import asyncio
import datetime as dt
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro.control_engine import MaestroParams
from custom_components.e3dc_maestro.coordinator_price_plan import CoordinatorPricePlanMixin
from custom_components.e3dc_maestro.coordinator_tariff_replay import build_current_spec
from custom_components.e3dc_maestro.octopus_germany_prices import (
    includes_grid_fee,
    octopus_germany_curve,
    timeslot_curve,
)
from custom_components.e3dc_maestro.price_curve import price_at, read_price_horizon
from custom_components.e3dc_maestro.price_plan_runner import compute_price_plan

TZ = ZoneInfo("Europe/Berlin")
NOW = dt.datetime(2026, 12, 29, 22, 10, tzinfo=TZ)
SENSOR = "sensor.octopus_a_123_electricity_price_with_variable_grid_fee"

# Octopus Go (günstig 00:00–05:00) mit Modul 3 (NT 00:30–07:00, HT 17:15–21:00)
GO = [
    (0.2282, 0.2282, [("00:00", "00:30")]),
    (0.1416, 0.2282, [("00:30", "05:00")]),
    (0.2414, 0.3280, [("05:00", "07:00")]),
    (0.3280, 0.3280, [("07:00", "17:15"), ("21:00", "24:00")]),
    (0.3772, 0.3280, [("17:15", "21:00")]),
]


def _at(day: dt.date, clock: str) -> dt.datetime:
    hour, minute = map(int, clock.split(":"))
    if hour == 24:
        day, hour = day + dt.timedelta(days=1), 0
    return dt.datetime.combine(day, dt.time(hour, minute), tzinfo=TZ)


def _attrs(day: dt.date = NOW.date(), rows=GO) -> dict:
    return {
        "combined_price_eur_per_kwh": 0.328,
        "price_combinations": [
            {
                "combined_price_gross_eur_per_kwh": price,
                "tariff_price_gross_eur_per_kwh": tariff,
                "intervals": [
                    {"start": _at(day, a).isoformat(), "end": _at(day, b).isoformat()}
                    for a, b in windows
                ],
            }
            for price, tariff, windows in rows
        ],
    }


def _dynamic_rows() -> list:
    return [
        (0.20 + h * 0.01, 0.20 + h * 0.01, [(f"{h:02d}:00", f"{h + 1:02d}:00")])
        for h in range(24)
    ]


class _Fake(CoordinatorPricePlanMixin):
    def __init__(self, attrs, state="0.328", **options):
        self._params = MaestroParams()
        self.entry = SimpleNamespace(options={"price_sensor": SENSOR, **options})
        entity = SimpleNamespace(state=state, attributes=attrs)
        self.hass = SimpleNamespace(states=SimpleNamespace(get=lambda _eid: entity))


def _horizon(fake: _Fake, now: dt.datetime = NOW):
    return asyncio.run(fake._async_price_horizon(now))


def test_go_covers_48_hours():
    fake = _Fake(_attrs())
    horizon = _horizon(fake)
    assert horizon.total_hours == pytest.approx(48.0)
    runs = _price_runs(horizon)[1:7]
    assert [price for _, price in runs] == [0.2282, 0.1416, 0.2414, 0.3280, 0.3772, 0.3280]
    assert [hours for hours, _ in runs] == pytest.approx([0.5, 4.5, 2.0, 10.25, 3.75, 3.0])
    assert fake._price_provider_until is None


def test_plan_reads_consumption_and_pv_over_the_whole_block():
    """07:00–17:15 ist ein Preis, aber nicht zehn Stunden Mittagssonne."""
    # Echte Meldung eines Nutzers mit Octopus Go und Modul 3, 29.12.2026
    rows = [
        (0.255374, 0.255374, [("00:00", "00:30")]),
        (0.186116, 0.255374, [("00:30", "05:00")]),
        (0.286076, 0.355334, [("05:00", "07:00")]),
        (0.355334, 0.355334, [("07:00", "17:15"), ("21:00", "24:00")]),
        (0.395794, 0.355334, [("17:15", "21:00")]),
    ]
    # Profile je UTC-Stunde in W: 6 kWh PV, 17,0 kWh Verbrauch am Tag
    pv = [0.0] * 8 + [400.0, 900.0, 1350.0, 1350.0, 1100.0, 700.0, 200.0] + [0.0] * 9
    load = [400.0] * 5 + [900.0, 1200.0, 1000.0] + [600.0] * 7 + [900.0, 1300.0, 1400.0]
    load += [1200.0, 900.0, 700.0, 500.0, 400.0, 400.0]
    snapshot = compute_price_plan(
        horizon=_horizon(_Fake(_attrs(rows=rows))),
        now=NOW,
        soc_pct=0.0,
        capacity_kwh=13.1,
        floor_pct=0.0,
        ceiling_pct=100.0,
        max_charge_kw=4.5,
        max_discharge_kw=9.0,
        efficiency=0.9,
        min_spread=0.03,
        safety_factor=1.15,
        wear_eur_per_kwh=0.0,
        feed_in_price=0.08,
        cons_profile_w=load,
        house_power_w=500.0,
        pv_today_w=pv,
        pv_tomorrow_w=pv,
        pv_hist_w=pv,
    )
    day = [row for row in snapshot.rows if row["start"].startswith("2026-12-30")]
    assert sum(row["pv_kwh"] for row in day) == pytest.approx(sum(pv) / 1000, abs=0.05)
    assert sum(row["consumption_kwh"] for row in day) == pytest.approx(sum(load) / 1000, abs=0.05)
    charging = [row for row in day if row["grid_charge_kwh"] > 0]
    assert charging and all(row["price"] == 0.1861 for row in charging)


def test_go_before_noon_is_not_forecast():
    """Feste Zeiten: morgen steht schon vor der Börsenauktion fest."""
    fake = _Fake(_attrs())
    horizon = _horizon(fake, NOW.replace(hour=9))
    assert horizon.total_hours == pytest.approx(48.0)
    assert fake._price_provider_until is None


def test_yesterdays_attributes_still_cover_today():
    """Kurz nach Mitternacht steht im Sensor noch der alte Tag."""
    curve = octopus_germany_curve(_attrs(dt.date(2026, 12, 28)), TZ)
    assert price_at({"prices": curve.slots}, NOW.replace(hour=3)) == 0.1416


@pytest.mark.parametrize("modul3", [False, True])
def test_grid_fee_is_not_added_twice(modul3):
    options = {
        "modul3_enabled": modul3,
        "modul3_add_to_curve": True,
        "modul3_zones": {
            "nt": {"price_ct_kwh": 5.76, "windows": [{"start_h": 0.5, "end_h": 7.0}]},
            "st": {"price_ct_kwh": 14.41, "windows": []},
            "ht": {"price_ct_kwh": 19.34, "windows": [{"start_h": 17.25, "end_h": 21.0}]},
        },
    }
    assert _horizon(_Fake(_attrs(), **options)).prices[0] == 0.3280
    dynamic = _horizon(_Fake(_attrs(rows=_dynamic_rows()), **options))
    assert dynamic.prices == pytest.approx([0.42, 0.43])


def test_dynamic_tariff_is_not_repeated():
    curve = octopus_germany_curve(_attrs(rows=_dynamic_rows()), TZ)
    assert not curve.repeats_daily
    horizon = _horizon(_Fake(_attrs(rows=_dynamic_rows())))
    assert horizon.known_until == dt.datetime(2026, 12, 30, tzinfo=TZ)


def test_missing_tariff_price_is_not_repeated():
    attrs = _attrs()
    del attrs["price_combinations"][0]["tariff_price_gross_eur_per_kwh"]
    assert not octopus_germany_curve(attrs, TZ).repeats_daily


@pytest.mark.parametrize("day", [dt.date(2026, 3, 28), dt.date(2026, 10, 24)])
def test_clock_times_survive_dst_change(day):
    curve = octopus_germany_curve(_attrs(day), TZ)
    slots = {"prices": curve.slots}
    after = day + dt.timedelta(days=1)
    assert price_at(slots, _at(after, "00:45")) == 0.1416
    assert price_at(slots, _at(after, "06:45")) == 0.2414
    assert price_at(slots, _at(after, "17:20")) == 0.3772
    horizon = read_price_horizon(slots, _at(day, "22:00").astimezone(dt.timezone.utc))
    assert horizon.total_hours == pytest.approx(48.0)


def test_current_price_from_state_or_curve():
    assert _Fake(_attrs())._current_price_from_sensor(SENSOR, NOW) == 0.328
    without_number = _Fake(_attrs(), state="unbekannt")
    assert without_number._current_price_from_sensor(SENSOR, NOW.replace(hour=18)) == 0.3772


@pytest.mark.parametrize(
    "attrs",
    [
        {},
        {"price_combinations": None},
        {"price_combinations": []},
        {"price_combinations": ["x", {"combined_price_gross_eur_per_kwh": 0.3}]},
        {
            "price_combinations": [
                {
                    "combined_price_gross_eur_per_kwh": 0.3,
                    "intervals": ["x", {"start": "kaputt", "end": None}],
                }
            ]
        },
    ],
)
def test_unusable_data_gives_no_curve(attrs):
    assert octopus_germany_curve(attrs, TZ) is None
    assert _horizon(_Fake(attrs)) is None


def test_other_sensors_are_not_affected():
    assert not includes_grid_fee({"prices": [{"start": NOW, "price": 0.3}]})


def test_tariff_replay_uses_recorded_price_as_is():
    options = {"tariff_mode": "dynamic", "modul3_enabled": True}

    def spec(**kwargs):
        return build_current_spec(
            options, base_fee=0.0, markup_fallback=0.0, vat_percent=19.0, **kwargs
        )

    assert not spec(use_actual=True, actual_includes_grid_fee=True).modul3
    assert spec(use_actual=True).modul3
    # Ohne Verlauf rechnet der Vergleich mit Börsenpreisen, dann gehört Modul 3 dazu.
    assert spec(use_actual=False, actual_includes_grid_fee=True).modul3


def _slot(name: str, cents, *windows) -> dict:
    return {
        "name": name,
        "rate": cents,
        "activation_rules": [{"from_time": a, "to_time": b} for a, b in windows],
    }


def _heat(**extra) -> dict:
    """Attribute von ``…_electricity_price`` bei Octopus Heat (Preise in Cent)."""
    return {
        "type": "TimeOfUse",
        "timeslots": [
            _slot("LOW", "20.51", ("02:00:00", "06:00:00"), ("12:00:00", "16:00:00")),
            _slot("HIGH", "34.02", ("18:00:00", "21:00:00")),
            _slot(
                "STANDARD",
                "28.13",
                ("06:00:00", "12:00:00"),
                ("16:00:00", "18:00:00"),
                ("21:00:00", "02:00:00"),
            ),
        ],
        "rates": [],
        "unit_rate_forecast": [],
        **extra,
    }


def _price_runs(horizon) -> list[tuple[float, float]]:
    runs: list[tuple[float, float]] = []
    for hours, price in zip(horizon.slot_hours, horizon.prices):
        if runs and runs[-1][1] == price:
            runs[-1] = (runs[-1][0] + hours, price)
        else:
            runs.append((hours, price))
    return runs


def test_heat_timeslots_cover_48_hours():
    fake = _Fake(_heat(), state="0.2813")
    horizon = _horizon(fake, NOW.replace(minute=0))
    assert horizon.total_hours == pytest.approx(48.0)
    runs = _price_runs(horizon)
    assert [price for _, price in runs[:6]] == [0.2813, 0.2051, 0.2813, 0.2051, 0.2813, 0.3402]
    assert [hours for hours, _ in runs[:6]] == pytest.approx([4.0, 4.0, 6.0, 4.0, 2.0, 3.0])
    assert fake._price_provider_until is None


def test_window_until_midnight():
    """Go: Ende 00:00:00 heißt Tagesende."""
    attrs = {
        "timeslots": [
            _slot("GO", 15.0, ("00:00:00", "05:00:00")),
            _slot("STANDARD", 30.0, ("05:00:00", "00:00:00")),
        ]
    }
    slots = {"prices": timeslot_curve(attrs, NOW).slots}
    assert price_at(slots, NOW.replace(hour=23, minute=59)) == 0.30
    assert price_at(slots, _at(dt.date(2026, 12, 30), "00:00")) == 0.15


@pytest.mark.parametrize("day", [dt.date(2026, 3, 28), dt.date(2026, 10, 24)])
def test_timeslots_survive_dst_change(day):
    now = _at(day, "22:00")
    slots = {"prices": timeslot_curve(_heat(), now).slots}
    after = day + dt.timedelta(days=1)
    assert price_at(slots, _at(after, "05:45")) == 0.2051
    assert price_at(slots, _at(after, "06:00")) == 0.2813
    horizon = read_price_horizon(slots, now.astimezone(dt.timezone.utc))
    assert horizon.total_hours == pytest.approx(48.0)


def test_timeslots_get_modul3_layer_at_its_own_times():
    """Ohne Netzentgelt im Sensor gilt der Schalter „Modul 3 nutzen“ weiter."""
    options = {
        "modul3_enabled": True,
        "modul3_add_to_curve": True,
        "modul3_zones": {
            "nt": {"price_ct_kwh": 1.0, "windows": [{"start_h": 0.0, "end_h": 3.0}]},
            "st": {"price_ct_kwh": 5.0, "windows": []},
        },
    }
    runs = _price_runs(_horizon(_Fake(_heat(), **options), NOW.replace(hour=1, minute=0)))
    assert [price for _, price in runs[:3]] == pytest.approx([0.2913, 0.2151, 0.2551])
    assert [hours for hours, _ in runs[:3]] == pytest.approx([1.0, 1.0, 3.0])


def test_dynamic_rates_win_over_timeslots():
    rates = [
        {
            "start": _at(NOW.date(), "22:00").isoformat(),
            "end": _at(NOW.date(), "23:00").isoformat(),
            "value_inc_vat": 0.11,
        }
    ]
    assert timeslot_curve(_heat(rates=rates), NOW) is None
    assert _horizon(_Fake(_heat(rates=rates))).prices == [0.11]


@pytest.mark.parametrize(
    "timeslots",
    [
        None,
        [],
        ["x", {"rate": "20"}],
        [_slot("A", "28.0", ("00:00:00", "00:00:00"))],
        [_slot("A", "0", ("00:00:00", "05:00:00")), _slot("B", "30", ("05:00:00", "00:00:00"))],
        [_slot("A", "20", ("kaputt", None)), _slot("B", "30", ("05:00:00", "00:00:00"))],
        [_slot(str(h), 20 + h, (f"{h:02d}:00:00", f"{(h + 1) % 24:02d}:00:00")) for h in range(24)],
    ],
)
def test_unusable_timeslots_give_no_curve(timeslots):
    assert timeslot_curve({"timeslots": timeslots}, NOW) is None
    assert _horizon(_Fake({"timeslots": timeslots})) is None
