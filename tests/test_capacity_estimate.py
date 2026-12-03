"""Nutzbare Akkukapazität aus SoC-Hüben."""
from __future__ import annotations

import pytest

from custom_components.e3dc_maestro.capacity_estimate import (
    MAX_SAMPLES,
    CapacityEstimator,
    capacity_mismatch,
)

DT_H = 10 / 3600  # 10-s-Takt


def _run(est: CapacityEstimator, capacity_kwh: float, start: float, end: float, power_w: float):
    """Akku mit konstanter Leistung von ``start`` bis ``end`` % fahren, ganze Prozent melden."""
    soc = start
    samples = []
    step = power_w / 1000.0 * DT_H / capacity_kwh * 100.0
    while (soc < end) if power_w > 0 else (soc > end):
        sample = est.update(float(int(soc)), power_w, DT_H)
        if sample is not None:
            samples.append(sample)
        soc += step
    return samples


def test_charge_swing_measures_capacity():
    est = CapacityEstimator()
    samples = _run(est, 25.0, 20.4, 60.0, 5000.0)
    assert len(samples) == 1
    assert samples[0] == pytest.approx(25.0, rel=0.02)


def test_discharge_swing_measures_capacity():
    est = CapacityEstimator()
    samples = _run(est, 25.0, 90.6, 50.0, -3000.0)
    assert len(samples) == 1
    assert samples[0] == pytest.approx(25.0, rel=0.02)


def test_reversal_restarts_swing():
    est = CapacityEstimator()
    _run(est, 25.0, 20.4, 40.0, 5000.0)
    _run(est, 25.0, 40.0, 35.0, -2000.0)
    assert est.samples == []
    # Ab der Umkehr zählt ein neuer Hub; 35 → 60 % reicht noch nicht.
    assert _run(est, 25.0, 35.0, 60.0, 5000.0) == []


def test_missing_reading_restarts_swing():
    est = CapacityEstimator()
    _run(est, 25.0, 20.4, 40.0, 5000.0)
    est.update(None, 5000.0, DT_H)
    assert _run(est, 25.0, 40.0, 60.0, 5000.0) == []


def test_measured_needs_three_samples_and_uses_median():
    est = CapacityEstimator([24.0, 30.0])
    assert est.measured_kwh() is None
    est = CapacityEstimator([24.0, 30.0, 25.0])
    assert est.measured_kwh() == 25.0


def test_keeps_only_recent_samples():
    est = CapacityEstimator([20.0] * (MAX_SAMPLES + 5))
    assert len(est.samples) == MAX_SAMPLES


def test_mismatch_threshold():
    assert capacity_mismatch(25.0, 32.6) is True
    assert capacity_mismatch(25.0, 26.0) is False
    assert capacity_mismatch(None, 32.6) is False
    assert capacity_mismatch(25.0, 0.0) is False
