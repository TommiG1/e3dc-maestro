"""The reserve discharge lock must survive a restart or reload."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import pytest

from custom_components.e3dc_maestro.capacity_estimate import CapacityEstimator
from custom_components.e3dc_maestro.const import PHASE_RESERVE_PROTECTION
from custom_components.e3dc_maestro.control_engine import (
    MaestroParams,
    MaestroState,
    dampened_soc,
    decide,
    reserve_hold_soc,
)
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator


class _Store:
    def __init__(self, data=None):
        self.data = data

    async def async_load(self):
        return self.data

    async def async_save(self, data):
        self.data = data


def _coord(store: _Store, *, stable_soc=None, date=None) -> E3DCMaestroCoordinator:
    c = object.__new__(E3DCMaestroCoordinator)
    c._stats_store = store
    c._stable_soc = stable_soc
    c._stable_soc_hold = None
    c._last_stats_date = date
    c.stats = {}
    c._additional_bases = {}
    c._capacity = CapacityEstimator()
    c._pv_main_last_kwh = None
    c._pv_main_end_kwh = None
    c._pv_hold_deadline = None
    c._bootstrap_justified_grid_charge = lambda _stats: None
    return c


@pytest.mark.parametrize("days_ago", [0, 1])
def test_lock_above_reserve_survives_restart(days_ago):
    """Reserve 30 %, topped up to 32 %, E3DC corrects to 34 %: still locked after restart."""
    store = _Store()
    date = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    asyncio.run(_coord(store, stable_soc=32.0, date=date)._async_save_stats())

    restarted = _coord(store)
    asyncio.run(restarted._async_load_stats())

    params = MaestroParams(
        fixed_reserve_enabled=True,
        fixed_reserve_soc=30.0,
        soc_hysteresis_percent=2.0,
        fast_charge_floor_enabled=True,
        fast_charge_floor_soc=40.0,
    )
    now = datetime(2027, 1, 2, 0, 0)

    def state(soc: float) -> MaestroState:
        return MaestroState(
            soc=soc, pv_power=0.0, house_power=900.0, grid_power=900.0, battery_power=0.0
        )

    soc = dampened_soc(
        34.0,
        restarted._stable_soc,
        params.soc_hysteresis_percent,
        hold=reserve_hold_soc(state(34.0), params, now),
        charge_target=params.charge_target,
    )
    decision = decide(state(soc), params, now)
    assert decision.phase == PHASE_RESERVE_PROTECTION
    assert decision.discharge_power_limit == 0.0


@pytest.mark.parametrize("stored", [None, "x", True, -1.0, 101.0, float("nan")])
def test_missing_or_invalid_soc_is_ignored(stored):
    c = _coord(_Store({"date": "2027-01-01", "stable_soc": stored}))
    asyncio.run(c._async_load_stats())
    assert c._stable_soc is None


def test_store_of_older_version_loads():
    c = _coord(_Store({"date": "2027-01-01", "stats": {}}))
    asyncio.run(c._async_load_stats())
    assert c._stable_soc is None
