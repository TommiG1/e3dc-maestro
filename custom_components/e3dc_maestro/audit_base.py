"""Audit: gemeinsame Grundlage der Prüfungen (Status, Eingaben, Ergebnisform)."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from typing import TYPE_CHECKING, Any

from .control_engine import MaestroParams

if TYPE_CHECKING:
    from .battery_sizing import HourlyRecord

OK = "ok"
CHANGE = "change"
TIDY = "tidy"
CHOOSE = "choose"
INFO = "info"
SKIPPED = "skipped"

YEAR_DAYS = 365
HOT_CELL = 40.0  # °C, darüber altern die Zellen deutlich schneller

Hourly = Mapping[datetime, float]


@dataclass
class AuditInput:
    """Alles, was die Prüfungen brauchen. Fehlende Werte bleiben ``None`` oder leer."""

    params: MaestroParams
    options: Mapping[str, Any]
    records: list[HourlyRecord]
    tz: tzinfo
    now: datetime
    max_discharge_w: float
    default_efficiency: float = 0.92
    measured_capacity_kwh: float | None = None
    # chargeMax/acMax in W, installedPeak in kWp, deratePercent in %
    device: Mapping[str, float] = field(default_factory=dict)
    has_emergency_power: bool = False
    rescue_battery_on: bool | None = None
    # key, state, unit, age_min je Pflichtsensor
    sensors: list[Mapping[str, Any]] = field(default_factory=list)
    # Stundenmittel in W der letzten 30 Tage: pv, additional, house, grid, battery, wallbox
    power: Mapping[str, Hourly] = field(default_factory=dict)
    # Stundenzuwachs in kWh der letzten 30 Tage: pv, house, charge, discharge
    counters: Mapping[str, Hourly] = field(default_factory=dict)
    consumers: list[Hourly] = field(default_factory=list)
    consumer_count: int = 0
    has_additional_total: bool = False
    home: tuple[float, float] | None = None
    prices: Mapping[datetime, float] | None = None
    device_log: list[Mapping[str, Any]] | None = None
    journal: Mapping[str, Any] = field(default_factory=dict)
    storm_sensor_ok: bool | None = None
    control_active: bool = True
    # Fakten für die Bereiche 5 bis 11, siehe ``coordinator_audit._async_audit_facts``
    facts: Mapping[str, Any] = field(default_factory=dict)


def make_check(
    check: str, status: str, code: str, keys: tuple[str, ...] = (),
    fix: Mapping[str, Any] | None = None, **values: Any,
) -> dict[str, Any]:
    """``keys`` sind die betroffenen Einstellungen, ``fix`` eindeutige neue Werte zum Übernehmen."""
    clean = {k: round(v, 3) if isinstance(v, float) else v for k, v in values.items()}
    return {
        "id": check, "status": status, "code": code, "keys": list(keys), "values": clean, "fix": dict(fix or {}),
    }


def same_setting(a: Any, b: Any) -> bool:
    """Gleicher Wert? Eine nie gespeicherte Ja/Nein-Option gilt als aus."""
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6
    return a == b
