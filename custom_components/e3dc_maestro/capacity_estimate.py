"""Nutzbare Akkukapazität aus großen SoC-Hüben und gemessener Akkuenergie.

Ein Hub beginnt und endet an einem SoC-Wechsel. Weil der E3DC ganze Prozent
meldet, liegen beide Enden so an einer Stufenkante und der Rundungsfehler
bleibt klein. Ein Hub zählt erst ab ``MIN_SWING_PCT`` Punkten; kehrt der SoC
vorher um ``REVERSAL_PCT`` Punkte um oder fehlen Messwerte, beginnt er neu.

Pure Python (no Home Assistant imports) so it can be unit-tested.
"""
from __future__ import annotations

from statistics import median

MIN_SWING_PCT = 30.0
REVERSAL_PCT = 3.0
MAX_SAMPLES = 10
MIN_SAMPLES = 3
# Abweichung zwischen gemessener und eingestellter Kapazität, ab der Maestro warnt.
MISMATCH_RATIO = 0.15
_PLAUSIBLE_KWH = (1.0, 500.0)


class CapacityEstimator:
    """Sammelt Kapazitätsproben (kWh) aus SoC-Hüben."""

    def __init__(self, samples: list[float] | None = None) -> None:
        self.samples: list[float] = list(samples or [])[-MAX_SAMPLES:]
        self._edge_soc: float | None = None
        self._start_soc: float | None = None
        self._energy_kwh = 0.0
        self._hi = 0.0
        self._lo = 0.0

    def _restart(self, soc: float | None) -> None:
        self._edge_soc = soc
        self._start_soc = None

    def update(self, soc: float | None, battery_w: float | None, interval_h: float | None) -> float | None:
        """Einen Takt einrechnen. Gibt die neue Probe zurück, wenn ein Hub fertig ist."""
        if soc is None or battery_w is None or interval_h is None:
            self._restart(None)
            return None
        if self._start_soc is None:
            if self._edge_soc is not None and soc != self._edge_soc:
                self._start_soc = soc
                self._energy_kwh = 0.0
                self._hi = self._lo = soc
            else:
                self._edge_soc = soc
            return None

        self._energy_kwh += battery_w / 1000.0 * interval_h
        self._hi = max(self._hi, soc)
        self._lo = min(self._lo, soc)
        rising = self._hi - self._start_soc >= self._start_soc - self._lo
        if (rising and self._hi - soc >= REVERSAL_PCT) or (
            not rising and soc - self._lo >= REVERSAL_PCT
        ):
            self._restart(soc)
            return None

        delta = soc - self._start_soc
        if abs(delta) < MIN_SWING_PCT:
            return None
        capacity = self._energy_kwh / (delta / 100.0)
        self._restart(soc)
        if not _PLAUSIBLE_KWH[0] <= capacity <= _PLAUSIBLE_KWH[1]:
            return None
        self.samples = [*self.samples, capacity][-MAX_SAMPLES:]
        return capacity

    def measured_kwh(self) -> float | None:
        """Median der Proben, sobald genug vorliegen."""
        if len(self.samples) < MIN_SAMPLES:
            return None
        return median(self.samples)


def capacity_mismatch(measured_kwh: float | None, configured_kwh: float) -> bool:
    """True wenn die eingestellte Kapazität deutlich von der gemessenen abweicht."""
    if measured_kwh is None or measured_kwh <= 0 or configured_kwh <= 0:
        return False
    return abs(configured_kwh - measured_kwh) / measured_kwh > MISMATCH_RATIO
