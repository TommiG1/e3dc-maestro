"""PV forecast bias correction – pure logic and coordinator hooks."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from custom_components.e3dc_maestro.const import (
    CONF_PV_BIAS_CORRECTION_ENABLED,
    CONF_PV_SNOW_SINCE,
)
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator
from custom_components.e3dc_maestro.coordinator_forecast import CoordinatorForecastMixin
from custom_components.e3dc_maestro.coordinator_pv_bias import CoordinatorPvBiasMixin
from custom_components.e3dc_maestro.pv_bias import (
    HourAccumulator,
    accuracy,
    add_sample,
    hour_sample_from_accumulator,
    hourly_factors,
    prune,
    scale_profile,
    weighted_factor,
)

UTC = timezone.utc
H0 = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)


def test_accumulator_rollover_and_rules():
    acc = None
    finished, acc = add_sample(
        acc, now_utc=H0, dt_s=30, pv_w=1000, forecast_w=800, excluded=False
    )
    assert finished is None
    assert acc.covered_s == 30

    next_hour = H0 + timedelta(hours=1)
    finished, acc = add_sample(
        acc, now_utc=next_hour, dt_s=30, pv_w=500, forecast_w=400, excluded=False
    )
    assert finished is not None
    assert finished.hour_start == H0

    finished.covered_s = 3600
    finished.forecast_wh = 250
    assert hour_sample_from_accumulator(finished) is not None

    finished.forecast_wh = 100
    assert hour_sample_from_accumulator(finished) is None

    finished.forecast_wh = 250
    finished.excluded = True
    assert hour_sample_from_accumulator(finished) is None

    finished.excluded = False
    finished.covered_s = 3000
    assert hour_sample_from_accumulator(finished) is None

    assert add_sample(acc, now_utc=H0, dt_s=0, pv_w=1, forecast_w=1, excluded=False)[0] is None
    assert add_sample(acc, now_utc=H0, dt_s=900, pv_w=1, forecast_w=1, excluded=False)[0] is None


def test_prune_and_hourly_factors():
    now = datetime(2026, 6, 22, 12, 0, tzinfo=UTC)
    samples = []
    for d in range(25):
        start = now - timedelta(days=d, hours=5)
        samples.append(
            {
                "start": start.isoformat(),
                "hour": 10,
                "actual_wh": 400.0,
                "forecast_wh": 500.0,
            }
        )
    pruned = prune(samples, now, keep_days=30)
    assert len(pruned) == 25
    pruned2 = prune(samples, now, keep_days=20)
    assert len(pruned2) < len(pruned)

    factors = hourly_factors(pruned, now, min_samples=3)
    assert factors[10] == pytest.approx(0.8)
    assert all(0.6 <= f <= 1.4 for f in factors)

    # Pooled fallback when per-hour samples are sparse but total >= 20
    sparse = [
        {
            "start": (now - timedelta(days=i)).isoformat(),
            "hour": i % 24,
            "actual_wh": 800.0,
            "forecast_wh": 1000.0,
        }
        for i in range(22)
    ]
    pooled = hourly_factors(sparse, now, min_samples=7)
    assert pooled[0] == pytest.approx(0.8)
    assert len(set(pooled)) == 1

    assert hourly_factors([], now) == [1.0] * 24

    clamped = hourly_factors(
        [
            {
                "start": (now - timedelta(days=1, hours=h)).isoformat(),
                "hour": 12,
                "actual_wh": 2000.0,
                "forecast_wh": 1000.0,
            }
            for h in range(8)
        ],
        now,
        min_samples=3,
        lo=0.6,
        hi=1.4,
    )
    assert clamped[12] == 1.4


def test_scale_profile_and_weighted_factor():
    prof24 = [100.0] * 24
    prof24[10] = 200.0
    factors = [1.0] * 24
    factors[10] = 0.5
    scaled = scale_profile(prof24, factors)
    assert scaled[10] == 100.0
    assert scaled[0] == 100.0

    prof48 = [80.0] * 48
    factors2 = [1.0] * 24
    factors2[5] = 2.0
    scaled48 = scale_profile(prof48, factors2)
    assert scaled48[10] == 160.0  # slot 10 -> hour 5

    assert scale_profile(None, factors) is None

    from_utc = datetime(2026, 6, 1, 11, 0, tzinfo=UTC)
    wf = weighted_factor(prof24, factors, from_utc=from_utc)
    assert 0.5 < wf <= 1.0
    assert weighted_factor([], factors) == 1.0
    assert weighted_factor([0.0] * 24, factors) == 1.0


def test_accuracy_without_leakage():
    base = datetime(2026, 6, 10, 0, 0, tzinfo=UTC)
    samples = []
    for day in range(10):
        for hour in (10, 11):
            start = base + timedelta(days=day, hours=hour)
            samples.append(
                {
                    "start": start.isoformat(),
                    "hour": hour,
                    "actual_wh": 1000.0,
                    "forecast_wh": 2000.0,
                }
            )
    # If we allowed same-day training, hour 10 would look perfect with factor 0.5
    acc = accuracy(samples, base + timedelta(days=9, hours=23), eval_days=14)
    assert acc["samples"] == 20
    assert acc["wape_raw"] == pytest.approx(100.0, abs=0.2)
    assert acc["wape_corrected"] is not None
    assert acc["wape_corrected"] < acc["wape_raw"]


def _forecast_fake(options: dict, factors: list[float] | None = None) -> SimpleNamespace:
    fake = SimpleNamespace(
        entry=SimpleNamespace(options=options),
        hass=SimpleNamespace(states=SimpleNamespace(get=lambda _id: None)),
        _pv_profile_sensor_ids={},
        _pv_bias_factors=factors or [1.0] * 24,
    )
    fake.pv_bias_correction_enabled = lambda: CoordinatorPvBiasMixin.pv_bias_correction_enabled(
        fake
    )
    fake.pv_bias_correction_applied = lambda: CoordinatorPvBiasMixin.pv_bias_correction_applied(
        fake
    )
    fake._pv_bias_maybe_scale = lambda profile, *, raw: CoordinatorPvBiasMixin._pv_bias_maybe_scale(
        fake, profile, raw=raw
    )
    return fake


def test_raw_stays_uncorrected_when_switch_on():
    prof = [1000.0] * 24
    fake = _forecast_fake({CONF_PV_BIAS_CORRECTION_ENABLED: True}, factors=[0.7] * 24)
    assert CoordinatorPvBiasMixin._pv_bias_maybe_scale(fake, prof, raw=True) == prof
    assert CoordinatorPvBiasMixin._pv_bias_maybe_scale(fake, prof, raw=False)[0] == 700.0


def test_snow_beats_correction():
    since = datetime(2026, 12, 4, 8, 0, tzinfo=timezone(timedelta(hours=1)))
    fake = _forecast_fake(
        {CONF_PV_BIAS_CORRECTION_ENABLED: True, CONF_PV_SNOW_SINCE: since.isoformat()},
        factors=[0.8] * 24,
    )
    assert fake.pv_bias_correction_applied() is False
    assert CoordinatorForecastMixin._read_pv_forecast_profile(
        fake, since, 0, ignore_enabled=True
    ) == [0.0] * 24


def test_recording_skips_feed_in_at_limit():
    coordinator = E3DCMaestroCoordinator.__new__(E3DCMaestroCoordinator)
    coordinator.entry = SimpleNamespace(options={})
    coordinator._params = SimpleNamespace(
        feed_in_limit_percent=70.0, installed_kwp=10.0
    )
    coordinator.update_interval = timedelta(seconds=60)
    coordinator._pv_bias_acc = None
    coordinator._pv_bias_samples = []
    coordinator._create_background_task = lambda *_a, **_kw: None
    coordinator._schedule_pv_bias_save = lambda: None
    coordinator._read_pv_forecast_profile = lambda *_a, **_kw: [2000.0] * 24

    state = SimpleNamespace(pv_power_instant=1500.0, pv_power=1500.0, grid_power=6500.0)
    now = datetime(2026, 6, 1, 10, 45, tzinfo=UTC)
    acc = HourAccumulator(hour_start=datetime(2026, 6, 1, 10, 0, tzinfo=UTC))
    acc.covered_s = 3300
    acc.forecast_wh = 2000
    acc.actual_wh = 1500
    acc.excluded = True
    coordinator._pv_bias_acc = acc
    next_hour = datetime(2026, 6, 1, 11, 0, tzinfo=UTC)
    coordinator._tick_pv_bias(state, next_hour)
    assert coordinator._pv_bias_samples == []