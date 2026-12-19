"""Coordinator mixin and websocket validation for the Tarif-Zeitmaschine."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from custom_components.e3dc_maestro.coordinator_tariff_replay import (
    STATUS_SPOT_NEEDED,
    CoordinatorTariffReplayMixin,
    TariffReplayValidationError,
    actual_prices_sufficient,
    candidate_to_spec,
    needs_spot_fetch,
    spot_cache_coverage_days,
    validate_tariff_replay_run,
)
from custom_components.e3dc_maestro.tariff_replay import KIND_DYNAMIC, KIND_FIXED, TariffSpec

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")


class _ReplayCoordinator(CoordinatorTariffReplayMixin):
  DUMMY = True


def _hour(d: date, h: int) -> datetime:
    from datetime import timedelta

    base = datetime(d.year, d.month, d.day, tzinfo=BERLIN)
    return (base + timedelta(hours=h)).astimezone(UTC)


def test_validate_candidates_max_three_and_ranges():
    validate_tariff_replay_run(
        {
            "candidates": [
                {
                    "key": "a",
                    "name": "Test",
                    "kind": "fixed",
                    "energy_price_eur_kwh": 0.3,
                    "base_fee_eur_month": 10,
                }
            ],
            "base_fee_current": 5,
        }
    )
    with pytest.raises(TariffReplayValidationError):
        validate_tariff_replay_run(
            {
                "candidates": [
                    {
                        "key": f"k{i}",
                        "name": "x",
                        "kind": "fixed",
                        "energy_price_eur_kwh": 0.1,
                    }
                    for i in range(4)
                ]
            }
        )
    filled = validate_tariff_replay_run(
        {
            "candidates": [
                {
                    "key": "c1",
                    "name": "  ",
                    "kind": "fixed",
                    "energy_price_eur_kwh": 0.3,
                }
            ]
        }
    )
    assert filled["candidates"][0]["name"] == "c1"


def test_spot_needed_helpers():
    d0 = date(2025, 1, 1)
    cached = {_hour(d0, h) for h in range(24)}
    cached = {h: 0.1 for h in cached}
    assert spot_cache_coverage_days(cached, BERLIN) == 1.0
    assert needs_spot_fetch(cached, d0, d0, BERLIN) is False
    sparse = {_hour(d0, 0): 0.1}
    assert needs_spot_fetch(sparse, d0, d0, BERLIN) is True


def test_actual_prices_sufficient_ratio():
    hours = [_hour(date(2025, 1, 1), h) for h in range(10)]
    actual = {hours[i]: 0.2 for i in range(6)}
    assert actual_prices_sufficient(actual, hours)
    assert not actual_prices_sufficient({hours[0]: 0.2}, hours)


def test_candidate_to_spec_defaults_feed_in():
    spec = candidate_to_spec(
        {"key": "x", "name": "Dyn", "kind": KIND_DYNAMIC, "markup_eur_kwh": 0.05},
        feed_in_default=0.09,
        vat_percent=19.0,
    )
    assert spec.feed_in_price_eur_kwh == 0.09
    assert spec.kind == KIND_DYNAMIC


@pytest.mark.asyncio
async def test_single_run_lock():
    coord = _ReplayCoordinator()
    coord.hass = MagicMock()
    coord.entry = SimpleNamespace(options={})
    coord._background_tasks = set()
    coord.tariff_replay_running = True
    coord.async_update_listeners = MagicMock()
    coord._async_save_tariff_replay_prefs = AsyncMock()
    coord.hass.async_create_task = MagicMock()

    await coord.async_tariff_replay_run(
        validate_tariff_replay_run({"candidates": [], "fetch_spot": False})
    )
    coord.hass.async_create_task.assert_not_called()


@pytest.mark.asyncio
async def test_spot_needed_without_fetch(monkeypatch):
    coord = _ReplayCoordinator()
    coord.hass = MagicMock()
    coord.hass.config = SimpleNamespace(country="DE", time_zone="Europe/Berlin")
    coord.entry = SimpleNamespace(
        options={
            "tariff_mode": "fixed",
            "fixed_buy_price": 0.3,
            "feed_in_price": 0.08,
        }
    )
    coord._background_tasks = set()
    coord.async_update_listeners = MagicMock()
    coord._async_save_tariff_replay_prefs = AsyncMock()

    d0 = date(2025, 6, 1)
    records = []
    for day in range(70):
        d = d0 + timedelta(days=day)
        for h in range(24):
            records.append(
                SimpleNamespace(
                    timestamp=_hour(d, h),
                    pv_kwh=1.0,
                    house_kwh=0.5,
                    grid_in_kwh=0.0,
                    grid_out_kwh=0.5,
                    batt_charge_kwh=0.0,
                    batt_discharge_kwh=0.0,
                )
            )

    async def fake_load(_days: int):
        return records

    monkeypatch.setattr(
        "custom_components.e3dc_maestro.coordinator_tariff_replay.SizingDataLoader",
        lambda _h, _o: SimpleNamespace(load_hourly_records=fake_load),
    )
    monkeypatch.setattr(
        "custom_components.e3dc_maestro.coordinator_tariff_replay.async_load_cached",
        AsyncMock(return_value={}),
    )
    coord._battery_spec_for_replay = MagicMock(
        return_value=SimpleNamespace(
            capacity_kwh=10,
            floor_pct=10,
            ceiling_pct=100,
            max_charge_kw=5,
            max_discharge_kw=5,
            efficiency=0.9,
            wear_eur_per_kwh=0.0,
            min_spread=0.03,
            consumption_safety_factor=1.0,
            pv_factor=0.8,
        )
    )

    async def run_worker(fetch_spot: bool) -> None:
        result = await coord._async_execute_tariff_replay(fetch_spot)
        if result:
            coord.tariff_replay_result = result

    coord._async_execute_tariff_replay = coord._async_execute_tariff_replay  # bind

    msg = validate_tariff_replay_run(
        {
            "candidates": [
                {
                    "key": "dyn",
                    "name": "Börse",
                    "kind": KIND_DYNAMIC,
                    "markup_eur_kwh": 0.1,
                }
            ],
            "fetch_spot": False,
        }
    )
    coord.tariff_replay_candidates = msg["candidates"]
    result = await coord._async_execute_tariff_replay(False)
    assert result is not None
    assert result["status"] == STATUS_SPOT_NEEDED


def test_ws_validation_rejects_long_name():
    with pytest.raises(TariffReplayValidationError):
        validate_tariff_replay_run(
            {
                "candidates": [{"key": "a", "name": "x" * 50, "kind": "fixed"}],
            }
        )