"""Smoke-Test des Preisplan-Mixins (Schattenmodus) mit Fake-Coordinator."""
from __future__ import annotations

import asyncio
import datetime as dt
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.e3dc_maestro.const import (
    CONF_ENERGYFORECAST_MARKET_ZONE,
    CONF_ENERGYFORECAST_TOKEN,
)
from custom_components.e3dc_maestro.control_engine import MaestroParams, MaestroState
from custom_components.e3dc_maestro.coordinator_price_plan import (
    ENERGYFORECAST_RETRY_BASE_S,
    CoordinatorPricePlanMixin,
)

TZ = dt.timezone(dt.timedelta(hours=2))
NOW = dt.datetime(2026, 10, 9, 18, 5, tzinfo=TZ)


def _raw(day, prices):
    base = dt.datetime(2026, 10, day, tzinfo=TZ)
    return [
        {"start": (base + dt.timedelta(hours=i)).isoformat(),
         "end": (base + dt.timedelta(hours=i + 1)).isoformat(), "value": p}
        for i, p in enumerate(prices)
    ]


class _Fake(CoordinatorPricePlanMixin):
    def __init__(self, enabled=True, attrs=None):
        self._params = MaestroParams()
        self._params.price_plan_enabled = enabled
        self.entry = SimpleNamespace(options={"price_sensor": "sensor.preis"})
        state = None
        if attrs is not None:
            state = SimpleNamespace(state="0.3", attributes=attrs)
        self.hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _eid: state),
            async_add_executor_job=self._run,
        )
        self.stats = {}
        self._consumption_stats = SimpleNamespace(hourly_profile_w=[500.0] * 24)
        self._pv_stats = None

    async def _run(self, fn):
        return fn()

    def _read_pv_forecast_profile(self, now, days_ahead=0, ignore_enabled=False):
        return None


def _state():
    return MaestroState(
        soc=15.0, pv_power=0.0, grid_power=0.0, battery_power=0.0, house_power=500.0
    )


async def _update(c, now=NOW):
    await c._async_update_price_plan(_state(), now, await c._async_price_horizon(now))


def test_disabled_does_nothing():
    c = _Fake(enabled=False, attrs={})
    asyncio.run(_update(c))
    assert c.price_plan is None


def test_no_price_sensor_data_gives_status():
    c = _Fake(attrs={})
    asyncio.run(_update(c))
    assert c.price_plan is not None
    assert c.price_plan.status == "no_prices"
    assert c.price_plan.summary == "keine Preise"


def test_plan_computed_and_cached():
    prices_today = [0.30] * 24
    prices_tomorrow = [0.19] * 6 + [0.30] * 12 + [0.60] * 4 + [0.30] * 2
    attrs = {"raw_today": _raw(9, prices_today), "raw_tomorrow": _raw(10, prices_tomorrow)}
    c = _Fake(attrs=attrs)
    asyncio.run(_update(c))
    snap = c.price_plan
    assert snap.status == "ok"
    assert snap.plan.total_grid_charge_kwh > 0
    assert all(r["price"] <= 0.30 for r in snap.rows if r["grid_charge_kwh"] > 0)
    # Zweiter Aufruf im selben 5-Minuten-Fenster liefert dasselbe Objekt (Cache).
    asyncio.run(_update(c, NOW + dt.timedelta(minutes=1)))
    assert c.price_plan is snap


def test_tomorrow_before_auction_is_marked_forecast():
    """EPEX-Spot mit Quelle Energyforecast liefert morgen schon vormittags, ohne Kennzeichnung."""
    attrs = {"raw_today": _raw(9, [0.30] * 24), "raw_tomorrow": _raw(10, [0.25] * 24)}
    morning = dt.datetime(2026, 10, 9, 10, 0, tzinfo=TZ)
    c = _Fake(attrs=attrs)
    asyncio.run(_update(c, morning))
    snap = c.price_plan
    assert snap.provider_until == dt.datetime(2026, 10, 10, 0, 0, tzinfo=TZ)
    assert all(r["forecast"] == r["start"].startswith("2026-10-10") for r in snap.rows)

    c2 = _Fake(attrs=attrs)
    asyncio.run(_update(c2))
    assert c2.price_plan.provider_until is None
    assert not any(r["forecast"] for r in c2.price_plan.rows)


def test_disabling_clears_plan():
    c = _Fake(attrs={"raw_today": _raw(9, [0.3] * 24)})
    asyncio.run(_update(c))
    assert c.price_plan is not None
    c._params.price_plan_enabled = False
    asyncio.run(_update(c))
    assert c.price_plan is None


class TestPricePlanAction:
    """Der Koordinator reicht den Plan nur frisch und nur bei eingeschalteter Steuerung weiter."""

    def _fake_with_plan(self, active=True, age_s=60, status="ok"):
        from custom_components.e3dc_maestro.control_price_plan import PricePlan
        from custom_components.e3dc_maestro.price_plan_runner import PricePlanSnapshot

        f = _Fake()
        f._params.price_plan_active = active
        f.price_plan = PricePlanSnapshot(
            status=status, message="m", computed_at=NOW - dt.timedelta(seconds=age_s),
            plan=PricePlan(charge_now=True, hold_now=False, target_soc_pct=80.0, reason="r"),
        )
        return f

    def test_returns_action_when_active_and_fresh(self):
        a = self._fake_with_plan()._price_plan_action(NOW)
        assert a is not None and a.charge_now and a.target_soc == 80.0

    def test_none_when_switch_off(self):
        assert self._fake_with_plan(active=False)._price_plan_action(NOW) is None

    def test_none_when_stale(self):
        assert self._fake_with_plan(age_s=25 * 60)._price_plan_action(NOW) is None

    def test_none_when_status_not_ok(self):
        assert self._fake_with_plan(status="no_prices")._price_plan_action(NOW) is None

    def test_none_without_plan(self):
        f = _Fake()
        f._params.price_plan_active = True
        assert f._price_plan_action(NOW) is None


@pytest.mark.asyncio
async def test_energyforecast_failure_backoff_without_cache(monkeypatch):
    """Ohne Cache nur ein Netzversuch pro Backoff-Fenster."""
    calls = 0

    class _Resp:
        status = 500

        async def json(self, content_type=None):
            return {}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    def _get(*_a, **_k):
        nonlocal calls
        calls += 1
        return _Resp()

    session = MagicMock()
    session.get = MagicMock(side_effect=_get)
    aiohttp_stub = ModuleType("aiohttp")
    aiohttp_stub.ClientTimeout = MagicMock(return_value=object())
    monkeypatch.setitem(sys.modules, "aiohttp", aiohttp_stub)
    ha_aio = ModuleType("homeassistant.helpers.aiohttp_client")
    ha_aio.async_get_clientsession = lambda _h: session
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.aiohttp_client", ha_aio)

    fake = CoordinatorPricePlanMixin()
    fake.hass = MagicMock()
    fake.entry = SimpleNamespace(
        options={
            CONF_ENERGYFORECAST_TOKEN: "tok",
            CONF_ENERGYFORECAST_MARKET_ZONE: "DE",
        }
    )
    now = NOW
    assert await fake._async_energyforecast_slots(now) is None
    assert calls == 1
    assert await fake._async_energyforecast_slots(now + dt.timedelta(seconds=10)) is None
    assert calls == 1
    later = now + dt.timedelta(seconds=ENERGYFORECAST_RETRY_BASE_S + 5)
    assert await fake._async_energyforecast_slots(later) is None
    assert calls == 2


def test_sensor_price_ignores_dynamic_tariff_switch():
    fake = CoordinatorPricePlanMixin()
    st = SimpleNamespace(state="0.18", attributes={})
    fake.hass = SimpleNamespace(states=SimpleNamespace(get=lambda _eid: st))
    opts = {"price_sensor": "sensor.octopus_strompreis", "dynamic_tariff_enabled": False}
    assert fake._sensor_price(opts, NOW) == 0.18
    assert fake._sensor_price({}, NOW) is None


@pytest.mark.parametrize(
    ("state", "unit", "expected"),
    [
        ("25.82", "ct/kWh", 0.2582),
        ("25.82", "Cent/kWh", 0.2582),
        ("-1.5", "ct/kWh", -0.015),
        ("258.2", "EUR/MWh", 0.2582),
        ("0.2582", "€/kWh", 0.2582),
        ("0.2582", "EUR/kWh", 0.2582),
        ("0.2582", None, 0.2582),
        ("0.2582", "GBP/kWh", 0.2582),
    ],
)
def test_live_price_follows_sensor_unit(state, unit, expected):
    fake = CoordinatorPricePlanMixin()
    attrs = {} if unit is None else {"unit_of_measurement": unit}
    st = SimpleNamespace(state=state, attributes=attrs)
    fake.hass = SimpleNamespace(states=SimpleNamespace(get=lambda _eid: st))
    assert fake._sensor_price({"price_sensor": "sensor.preis"}, NOW) == pytest.approx(expected)


def test_slot_price_from_attributes_keeps_eur():
    """Ohne numerischen State kommt der Preis aus der Kurve, die schon €/kWh führt."""
    fake = CoordinatorPricePlanMixin()
    slot = {"start": NOW - dt.timedelta(minutes=5), "end": NOW + dt.timedelta(hours=1), "price": 0.21}
    st = SimpleNamespace(
        state="2026-12-24T00:00:00+00:00",
        attributes={"prices": [slot], "unit_of_measurement": "ct/kWh"},
    )
    fake.hass = SimpleNamespace(states=SimpleNamespace(get=lambda _eid: st))
    assert fake._sensor_price({"price_sensor": "sensor.preis"}, NOW) == 0.21
