"""SoC dead-band near a reserve that is topped up from the grid (Issue #69)."""
import pytest

from custom_components.e3dc_maestro.control_engine import (
    dampened_soc,
    held_reserve_release_soc,
    reserve_band,
)


def _run(socs, *, reserve=30, hysteresis=2.0, charge_target=100.0, margin=3.0, stable=None):
    hold = None if reserve is None else reserve_band(reserve, hysteresis)[1]
    out = []
    for soc in socs:
        stable = dampened_soc(
            float(soc), stable, hysteresis, hold=hold, charge_target=charge_target, margin=margin
        )
        out.append(stable)
    return out


def test_upward_correction_after_top_up_keeps_discharge_locked():
    # blue-bean, 24.12.: 29 → charged to 32, E3DC then corrects to 33 and 34.
    assert _run([30, 29, 30, 31, 32, 33, 34, 33, 32]) == [30, 29, 30, 31, 32, 32, 32, 32, 32]


def test_real_charge_releases_discharge_and_runs_down_to_hold():
    assert _run([32, 33, 34, 35, 36, 34, 33, 32, 31]) == [32, 32, 32, 35, 35, 35, 33, 32, 31]


def test_downward_correction_is_seen_immediately():
    assert _run([32, 31, 30, 29]) == [32, 31, 30, 29]


@pytest.mark.parametrize(
    ("reserve", "hysteresis", "charge_target", "release"),
    [
        (30, 2.0, 100.0, 35.0),
        (30, 4.0, 100.0, 38.0),
        (97, 2.0, 100.0, 100.0),  # would otherwise need 102 %
        (76, 2.0, 80.0, 80.0),  # PV charging stops at the target
    ],
)
def test_release_level_stays_reachable(reserve, hysteresis, charge_target, release):
    hold = reserve_band(reserve, hysteresis)[1]
    assert held_reserve_release_soc(hold, hysteresis, charge_target) == release
    assert _run([hold, release], reserve=reserve, hysteresis=hysteresis,
                charge_target=charge_target)[-1] == release


def test_first_value_without_stored_soc_is_taken_as_is():
    assert _run([34]) == [34]


def test_without_held_reserve_only_the_dead_band_applies():
    assert _run([50, 51, 52, 51, 50], reserve=None) == [50, 50, 52, 52, 50]


def test_skipping_the_hold_level_ends_the_top_up():
    # 31 % → 33 %: the engine must see 32 % (charge done), not 31 % until the release level.
    assert _run([31, 33, 34, 35]) == [31, 32, 32, 35]


def test_custom_reserve_release_margin():
    # reserve=30, hysteresis=2 -> hold=32; margin=4 -> release at 36 %
    assert held_reserve_release_soc(32.0, 2.0, 100.0, margin=4.0) == 36.0
    assert _run([32, 34, 35, 36, 35], margin=4.0) == [32, 32, 32, 36, 36]
    # margin=0 falls back to hysteresis (hold + hysteresis = 34 %)
    assert held_reserve_release_soc(32.0, 2.0, 100.0, margin=0.0) == 34.0
    assert _run([32, 33, 34], margin=0.0) == [32, 32, 34]
    # Without any margin and dead-band the release still stays above the hold level.
    assert held_reserve_release_soc(31.0, 0.0, 100.0, margin=0.0) == 32.0
