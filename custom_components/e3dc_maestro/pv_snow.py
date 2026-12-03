"""Schnee auf den Modulen: PV-Prognose auf 0 und automatisches Ende."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .const import CONF_PV_SNOW_SINCE

# Endet, sobald die gemessene PV so lange über diesem Anteil der Prognose liegt.
SNOW_END_RATIO = 0.5
SNOW_END_HOLD = timedelta(minutes=20)
# Darunter sagt das Verhältnis nichts (Dämmerung, Nacht).
SNOW_END_MIN_FORECAST_W = 500.0
SNOW_MAX_DURATION = timedelta(days=7)

SNOW_END_MELTED = "melted"
SNOW_END_TIMEOUT = "timeout"


def snow_since(options: dict[str, Any]) -> datetime | None:
    """Einschaltzeitpunkt aus den Optionen; None = kein Schnee."""
    raw = options.get(CONF_PV_SNOW_SINCE)
    if not isinstance(raw, str):
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def snow_active(options: dict[str, Any]) -> bool:
    return snow_since(options) is not None


def snow_clear_since(
    clear_since: datetime | None, *, pv_w: float, forecast_w: float, now: datetime
) -> datetime | None:
    """Seit wann die Module frei wirken; None, sobald die Bedingung bricht."""
    if forecast_w >= SNOW_END_MIN_FORECAST_W and pv_w >= SNOW_END_RATIO * forecast_w:
        return clear_since or now
    return None


def snow_end_reason(
    since: datetime, clear_since: datetime | None, now: datetime
) -> str | None:
    if clear_since is not None and now - clear_since >= SNOW_END_HOLD:
        return SNOW_END_MELTED
    if now - since >= SNOW_MAX_DURATION:
        return SNOW_END_TIMEOUT
    return None
