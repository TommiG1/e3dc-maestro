"""A slowly falling reserve must not free the discharge before the release level (Issue #76)."""
from __future__ import annotations

import asyncio
from datetime import datetime

from custom_components.e3dc_maestro.capacity_estimate import CapacityEstimator
from custom_components.e3dc_maestro.const import PHASE_RESERVE_PROTECTION
from custom_components.e3dc_maestro.control_engine import (
    MaestroDecision,
    MaestroParams,
    MaestroState,
    dampened_soc,
    decide,
    reserve_hold_soc,
)
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator

EVENING = datetime(2027, 1, 1, 23, 59)
MIDNIGHT = datetime(2027, 1, 2, 0, 0)


class _Store:
    data = None

    async def async_load(self):
        return self.data

    async def async_save(self, data):
        self.data = data


def _params() -> MaestroParams:
    """Settings from Issue #76."""
    return MaestroParams(
        seasonal_reserve_enabled=True,
        reserve_winter_percent=30.0,
        reserve_equinox_percent=15.0,
        seasonal_grid_charge_enabled=True,
        soc_hysteresis_percent=2.0,
        reserve_release_margin=4.0,
        fast_charge_floor_enabled=True,
        fast_charge_floor_soc=40.0,
    )


def _state(soc: float) -> MaestroState:
    return MaestroState(
        soc=soc, pv_power=0.0, house_power=900.0, grid_power=900.0, battery_power=0.0
    )


def _coord(store: _Store) -> E3DCMaestroCoordinator:
    c = object.__new__(E3DCMaestroCoordinator)
    c._stats_store = store
    c._params = _params()
    c._stable_soc = None
    c._stable_soc_hold = None
    c._last_stats_date = "2027-01-01"
    c.stats = {}
    c._additional_bases = {}
    c._capacity = CapacityEstimator()
    c._pv_main_last_kwh = None
    c._pv_main_end_kwh = None
    c._pv_hold_deadline = None
    c._bootstrap_justified_grid_charge = lambda _stats: None
    return c


def _step(c: E3DCMaestroCoordinator, raw: float, now: datetime) -> MaestroDecision:
    c._update_stable_soc(_state(raw), now)
    return decide(_state(c._stable_soc), c._params, now)


def _locked(decision: MaestroDecision) -> bool:
    return (
        decision.phase == PHASE_RESERVE_PROTECTION
        and decision.discharge_power_limit == 0.0
    )


def _topped_up(store: _Store) -> E3DCMaestroCoordinator:
    """Topped up to the hold level, then E3DC corrects the SoC to 34 %."""
    c = _coord(store)
    for raw in (31.0, 32.0, 33.0, 34.0):
        assert _locked(_step(c, raw, EVENING))
    return c


def test_seasonal_reserve_really_drops_at_midnight():
    before = reserve_hold_soc(_state(34.0), _params(), EVENING)
    after = reserve_hold_soc(_state(34.0), _params(), MIDNIGHT)
    assert after < before < 32.0


def test_lock_survives_midnight_and_ends_at_release_level():
    c = _topped_up(_Store())
    for raw in (34.0, 34.0, 35.0):
        assert _locked(_step(c, raw, MIDNIGHT))
    assert not _locked(_step(c, 36.0, MIDNIGHT))


def test_lock_survives_falling_reserve_for_weeks():
    c = _topped_up(_Store())
    for day in range(2, 20):
        assert _locked(_step(c, 34.0, datetime(2027, 1, day)))


def test_lock_survives_restart_across_midnight():
    store = _Store()
    asyncio.run(_topped_up(store)._async_save_stats())
    restarted = _coord(store)
    asyncio.run(restarted._async_load_stats())
    assert _locked(_step(restarted, 34.0, MIDNIGHT))


def test_free_discharge_is_not_locked_by_falling_reserve():
    c = _coord(_Store())
    assert not _locked(_step(c, 34.0, EVENING))
    assert not _locked(_step(c, 34.0, MIDNIGHT))


def test_clearly_lower_reserve_frees_the_discharge():
    # Storm reserve 80 % ends, 30 % stays: 82 % is far above the new release level.
    assert dampened_soc(
        82.0, 82.0, 2.0, hold=32.0, charge_target=100.0, previous_hold=82.0
    ) == 82.0


def test_invalid_stored_hold_is_ignored():
    store = _Store()
    store.data = {"date": "2027-01-01", "stable_soc": 32.0, "stable_soc_hold": 101.0}
    c = _coord(store)
    asyncio.run(c._async_load_stats())
    assert c._stable_soc == 32.0
    assert c._stable_soc_hold is None
