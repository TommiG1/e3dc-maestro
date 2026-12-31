"""Audit: feste Prüfungen, eigene Ergebnisse je Anlage.

Hier stehen die Bereiche 1 bis 4 und die Jahresrechnung, ``audit_more`` ergänzt 5 bis 11.

Der Katalog steht in ``docs/audit-pruefkatalog.md``. Jede Prüfung liefert Fakten
und einen Status, die Sätze dazu baut ``audit_text``. Wirkungen in Euro kommen
aus der Jahressimulation (``year_replay``) mit der echten Regellogik.

Reines Python ohne Home-Assistant-Aufrufe, läuft im Executor.
"""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone, tzinfo
from typing import TYPE_CHECKING, Any

from .audit_base import (
    CHANGE,
    CHOOSE,
    INFO,
    OK,
    SKIPPED,
    TIDY,
    YEAR_DAYS,
    AuditInput,
)
from .audit_base import make_check as _check
from .audit_more import more_checks
from .capacity_estimate import MISMATCH_RATIO
from .const import (
    DEFAULT_RESERVE_EQUINOX_PERCENT,
    DEFAULT_RESERVE_WINTER_PERCENT,
    GRID_CHARGE_OFF,
    PHASE_EMERGENCY,
    PHASE_RESERVE_PROTECTION,
    TARIFF_MODE_DYNAMIC,
)
from .control_engine import MaestroParams, reserve_band
from .grid_charge_strategy import strategy_updates
from .year_replay import ReplayDay, YearResult, build_days, reserve_on, run_year

if TYPE_CHECKING:
    from .battery_sizing import HourlyRecord

FULL_YEAR_MIN_DAYS = 330
MIN_DAYS = 60
MIN_GAIN_EUR = 10.0
MIN_GAIN_KWH = 40.0
MAX_STEPS = 5
RESERVE_LEVELS = (0, 10, 20, 30, 40, 60, 80)
_CAP_LEVELS = (30, 50, 70)
# Varianten derselben Einstellung: Gezeigt wird nur die beste.
_VARIANTS = ("cap_", "end_", "slot_")
_WINTER = frozenset({"10", "11", "12", "01", "02", "03"})
_FIT_GOOD_PCT = 5.0
_FIT_MAX_PCT = 15.0
_STALE_MIN = 60.0
_COUNTER_TOLERANCE = 0.15
_MIN_COUNTER_KWH = 20.0
_CLOSED_SHARE_OK = 0.8
_MIN_BALANCE_HOURS = 48
_GRID_LOW = re.compile(r"Netz\s+L([123])\s*Min", re.IGNORECASE)


@dataclass
class _Lever:
    """Eine geänderte Einstellung und ihre gerechnete Wirkung."""

    check: str
    id: str
    changes: dict[str, Any]
    wish: bool = False
    # Nur als Preisschild: wird gerechnet, aber nie als Schritt empfohlen
    offer: bool = True
    gain: float = 0.0
    gain_kwh: float = 0.0
    result: YearResult | None = None


# ------------------------------------------------------- Bereich 1: Datenbasis


def check_sensors(inp: AuditInput) -> dict[str, Any]:
    keys = tuple(str(s["key"]) for s in inp.sensors)
    problems: list[tuple[str, str]] = []
    for sensor in inp.sensors:
        units = {"%"} if sensor["key"] == "soc_sensor" else {"W", "kW", "MW"}
        if sensor.get("state") is None:
            problems.append((sensor["key"], "missing"))
        elif sensor.get("unit") not in units:
            problems.append((sensor["key"], "unit"))
        elif (sensor.get("age_min") or 0.0) > _STALE_MIN:
            problems.append((sensor["key"], "stale"))
    if not problems:
        return _check("1.1", OK, "sensors_ok", count=len(keys))
    return _check(
        "1.1", CHANGE, "sensors_bad", tuple(k for k, _ in problems), problems=[list(p) for p in problems]
    )


def _closed_share(inp: AuditInput, *, wallbox: bool, additional: bool, flip: bool) -> tuple[float, int]:
    """Anteil der Stunden, in denen Erzeugung und Verbrauch zusammenpassen."""
    power = inp.power
    closed = total = 0
    sign = -1.0 if flip else 1.0
    for hour, pv in power["pv"].items():
        if any(hour not in power[k] for k in ("house", "grid", "battery")):
            continue
        source = pv + (power.get("additional", {}).get(hour, 0.0) if additional else 0.0)
        house = power["house"][hour]
        if wallbox:
            house += power.get("wallbox", {}).get(hour, 0.0)
        grid, battery = power["grid"][hour] * sign, power["battery"][hour]
        size = max(abs(source), abs(house), abs(grid), abs(battery))
        total += 1
        closed += abs(source - house - grid - battery) <= max(150.0, 0.1 * size)
    return (closed / total if total else 0.0), total


def check_balance(inp: AuditInput) -> dict[str, Any]:
    keys = ("grid_power_invert",)
    if any(not inp.power.get(k) for k in ("pv", "house", "grid", "battery")):
        return _check("1.2", SKIPPED, "no_statistics", keys)
    separate = not inp.options.get("wallbox_included_in_house", False)
    share, hours = _closed_share(inp, wallbox=separate, additional=True, flip=False)
    if hours < _MIN_BALANCE_HOURS:
        return _check("1.2", SKIPPED, "no_statistics", keys)
    if share >= _CLOSED_SHARE_OK:
        return _check("1.2", OK, "balance_ok", keys, share=share * 100)
    others = {
        "grid_power_invert": _closed_share(inp, wallbox=separate, additional=True, flip=True)[0],
        "wallbox_included_in_house": _closed_share(inp, wallbox=not separate, additional=True, flip=False)[0],
        "additional_generation_sensor": _closed_share(inp, wallbox=separate, additional=False, flip=False)[0],
    }
    best = max(others, key=lambda k: others[k])
    if others[best] >= share + 0.2:
        fix = {} if best == "additional_generation_sensor" else {best: not inp.options.get(best, False)}
        return _check(
            "1.2", CHANGE, "balance_fix", (best,), fix, share=share * 100, better=others[best] * 100, key=best
        )
    return _check("1.2", INFO, "balance_open", keys, share=share * 100)


def check_counters(inp: AuditInput) -> dict[str, Any]:
    keys = (
        "battery_charged_today_sensor", "battery_discharged_today_sensor",
        "pv_production_today_sensor", "house_consumption_today_sensor",
    )
    sources: dict[str, Callable[[datetime], float | None]] = {
        "pv": lambda h: inp.power.get("pv", {}).get(h),
        "house": lambda h: inp.power.get("house", {}).get(h),
        "charge": lambda h: _positive(inp.power.get("battery", {}).get(h), 1),
        "discharge": lambda h: _positive(inp.power.get("battery", {}).get(h), -1),
    }
    # Lädt und entlädt der Akku in derselben Stunde, hebt sich das im Leistungsmittel auf.
    # Verglichen werden deshalb nur Stunden mit einer klaren Richtung.
    opposite = {"charge": "discharge", "discharge": "charge"}
    checked = 0
    off: list[list[Any]] = []
    for name, source in sources.items():
        other = inp.counters.get(opposite.get(name, ""), {})
        pairs = [
            (kwh, watts / 1000.0)
            for hour, kwh in inp.counters.get(name, {}).items()
            if (watts := source(hour)) is not None
            and (
                name not in opposite
                or (other.get(hour, 0.0) <= 0.02 and max(kwh, watts / 1000.0) >= 0.2)
            )
        ]
        counted, measured = sum(p[0] for p in pairs), sum(p[1] for p in pairs)
        if max(counted, measured) < _MIN_COUNTER_KWH:
            continue
        checked += 1
        if abs(counted - measured) > _COUNTER_TOLERANCE * max(counted, measured):
            off.append([name, round(counted, 1), round(measured, 1)])
    if not checked:
        return _check("1.3", SKIPPED, "no_statistics", keys)
    if off:
        return _check("1.3", CHANGE, "counters_off", keys, off=off)
    return _check("1.3", OK, "counters_ok", keys, count=checked)


def _positive(value: float | None, sign: int) -> float | None:
    return None if value is None else max(0.0, value * sign)


def check_additional(inp: AuditInput) -> dict[str, Any]:
    keys = ("additional_generation_sensor", "additional_energy_total_sensor", "sizing_pv_energy_sensor")
    # Nur wo der Hauszähler eigene Werte liefert, verrät die Bilanz einen doppelten Zähler.
    recs = [r for r in inp.records if r.timestamp >= inp.now - timedelta(days=YEAR_DAYS)]
    pv = sum(r.pv_kwh for r in recs)
    real = sum(
        r.house_kwh + r.grid_out_kwh + r.batt_charge_kwh - r.grid_in_kwh - r.batt_discharge_kwh for r in recs
    )
    own_house = inp.options.get("sizing_house_energy_sensor") and not inp.options.get("sizing_house_from_balance")
    if own_house and pv > 200 and real > 0 and pv > real * (1 + _COUNTER_TOLERANCE):
        return _check("1.4", CHANGE, "pv_double", keys, extra=(pv / real - 1) * 100)
    if not own_house or pv <= 200:
        return _check("1.4", SKIPPED, "pv_unchecked", keys)
    if not inp.options.get("additional_generation_sensor"):
        return _check("1.4", OK, "additional_none", keys)
    if not inp.has_additional_total:
        return _check("1.4", INFO, "additional_no_total", ("additional_energy_total_sensor",))
    return _check("1.4", OK, "additional_ok", keys)


_SIZING_KEYS = (
    "sizing_pv_energy_sensor", "sizing_grid_import_energy_sensor", "sizing_grid_export_energy_sensor",
    "sizing_battery_charge_energy_sensor", "sizing_battery_discharge_energy_sensor",
)


def check_meters(inp: AuditInput, days: list[ReplayDay]) -> dict[str, Any]:
    missing = tuple(k for k in _SIZING_KEYS if not inp.options.get(k))
    if missing:
        return _check("1.5", CHANGE, "meters_missing", missing, missing=list(missing))
    if not days:
        return _check("1.5", CHANGE, "meters_empty", _SIZING_KEYS)
    span = (days[-1].start - days[0].start).days + 1
    gaps = span - len(days)
    if gaps > max(3, span * 0.03):
        return _check("1.5", INFO, "meters_gaps", _SIZING_KEYS, gaps=gaps, span=span)
    return _check("1.5", OK, "meters_ok", _SIZING_KEYS, days=len(days))


def check_consumers(inp: AuditInput) -> dict[str, Any]:
    keys = ("flow_consumers",)
    house = inp.power.get("house", {})
    if len(house) < _MIN_BALANCE_HOURS:
        return _check("1.6", SKIPPED, "no_statistics", keys)
    total = sum(house.values()) / 1000.0 * 24 / len(house)
    night = [w for h, w in house.items() if 1 <= h.astimezone(inp.tz).hour < 5]
    base_w = sorted(night)[len(night) // 2] if night else 0.0
    if not inp.consumer_count:
        return _check("1.6", INFO, "consumers_none", keys, base_w=base_w, day_kwh=total)
    known = sum(sum(w for h, w in series.items() if h in house) for series in inp.consumers)
    share = min(100.0, known / max(1.0, sum(house.values())) * 100)
    return _check(
        "1.6", INFO, "consumers_share", keys,
        count=inp.consumer_count, rest=100 - share, base_w=base_w, day_kwh=total,
    )


# ------------------------------------------------------ Bereich 2: Anlagendaten


def check_capacity(inp: AuditInput) -> dict[str, Any]:
    keys = ("battery_capacity_kwh",)
    configured, measured = inp.params.battery_capacity_kwh, inp.measured_capacity_kwh
    if measured is None:
        return _check("2.1", SKIPPED, "capacity_unknown", keys, configured=configured)
    off = abs(configured - measured) / measured
    if off <= 0.05:
        return _check("2.1", OK, "capacity_ok", keys, configured=configured, measured=measured)
    return _check(
        "2.1", CHANGE if off > MISMATCH_RATIO else TIDY, "capacity_off", keys,
        {"battery_capacity_kwh": round(measured, 1)}, configured=configured, measured=measured, off=off * 100,
    )


def check_power_limits(inp: AuditInput) -> dict[str, Any]:
    p = inp.params
    keys = ("max_charge_power", "min_charge_power", "inverter_power")
    pairs = [
        ("max_charge_power", p.max_charge_power, inp.device.get("chargeMax")),
        ("inverter_power", p.inverter_power, inp.device.get("acMax")),
    ]
    known = [(k, own, dev) for k, own, dev in pairs if dev]
    if p.min_charge_power > p.max_charge_power * 0.5:
        return _check("2.2", CHANGE, "min_charge_high", ("min_charge_power",), own=p.min_charge_power)
    if not known:
        return _check("2.2", SKIPPED, "device_unknown", keys)
    off = [[k, own, dev] for k, own, dev in known if abs(own - dev) > 0.1 * dev]
    if off:
        low = any(own < dev for _, own, dev in off)
        return _check("2.2", CHANGE if low else TIDY, "limits_off", tuple(o[0] for o in off),
                      {k: float(round(dev)) for k, _, dev in off}, off=off)
    return _check("2.2", OK, "limits_ok", keys)


def _peak_hour_kw(inp: AuditInput, field_name: str) -> float:
    """Höchster Stundenwert, ohne die drei größten (Zählersprünge)."""
    values = sorted((getattr(r, field_name) for r in inp.records), reverse=True)
    return values[3] if len(values) > 24 * MIN_DAYS else 0.0


def check_kwp(inp: AuditInput) -> dict[str, Any]:
    keys = ("installed_kwp",)
    own, device, peak = inp.params.installed_kwp, inp.device.get("installedPeak"), _peak_hour_kw(inp, "pv_kwh")
    if peak > own * 1.05:
        return _check("2.3", CHANGE, "kwp_low", keys, own=own, peak=peak)
    if device and abs(own - device) > 0.05 * device:
        return _check("2.3", TIDY, "kwp_device", keys, own=own, device=device, peak=peak)
    if device or peak > own * 0.5:
        return _check("2.3", OK, "kwp_ok", keys, own=own, peak=peak)
    return _check("2.3", SKIPPED, "kwp_unknown", keys, own=own)


def check_feed_in(inp: AuditInput) -> dict[str, Any]:
    keys = ("feed_in_limit_percent",)
    p = inp.params
    limit_kw = p.feed_in_limit_percent / 100 * p.installed_kwp
    peak = _peak_hour_kw(inp, "grid_out_kwh")
    device = inp.device.get("deratePercent")
    if limit_kw > 0 and peak > limit_kw * 1.05:
        return _check("2.4", CHANGE, "limit_exceeded", keys, limit=limit_kw, peak=peak)
    if device is not None and abs(device - p.feed_in_limit_percent) > 1:
        return _check("2.4", CHANGE, "limit_device", keys,
                      {"feed_in_limit_percent": round(device, 1)}, own=p.feed_in_limit_percent, device=device)
    if peak <= 0:
        return _check("2.4", SKIPPED, "need_history", keys)
    return _check("2.4", OK, "limit_ok", keys, limit=limit_kw, peak=peak, percent=p.feed_in_limit_percent)


def check_location(inp: AuditInput) -> dict[str, Any]:
    keys = ("astro_latitude", "astro_longitude")
    if inp.home is None:
        return _check("2.5", SKIPPED, "location_unknown", keys)
    lat, lon = inp.home
    off = max(abs(lat - inp.params.astro_latitude), abs(lon - inp.params.astro_longitude))
    if (lat, lon) == (0.0, 0.0) or off > 0.5:
        return _check("2.5", CHANGE, "location_off", keys)
    return _check("2.5", OK, "location_ok", keys)


# ----------------------------------------------------- Bereich 3: Plausibilität


def check_storm(inp: AuditInput, reserve_now: float) -> dict[str, Any]:
    """Einrichtung der Unwetterreserve, dazu die Warnungen, die Home Assistant noch kennt."""
    result = _storm_setup(inp, reserve_now)
    seen = inp.facts.get("storm")
    if seen and result["code"] != "storm_no_sensor":
        result["values"] |= {"warnings": seen["count"], "seen_days": round(seen["days"])}
        if seen.get("soc") is not None:
            result["values"]["start_soc"] = round(seen["soc"], 1)
    return result


def _storm_setup(inp: AuditInput, reserve_now: float) -> dict[str, Any]:
    p = inp.params
    keys = ("storm_reserve_enabled", "storm_reserve_soc", "storm_grid_charge_enabled", "storm_warning_sensor")
    if not p.storm_reserve_enabled:
        if inp.storm_sensor_ok and inp.has_emergency_power:
            return _check("3.4", INFO, "storm_available", keys, soc=float(p.storm_reserve_soc))
        return _check("3.4", OK, "storm_off", keys)
    if not inp.storm_sensor_ok:
        return _check("3.4", CHANGE, "storm_no_sensor", ("storm_warning_sensor",))
    if p.storm_reserve_soc <= reserve_now:
        return _check(
            "3.4", TIDY, "storm_no_effect", keys, soc=float(p.storm_reserve_soc), reserve=reserve_now
        )
    if not p.storm_grid_charge_enabled:
        return _check("3.4", INFO, "storm_hold_only", keys, soc=float(p.storm_reserve_soc))
    return _check("3.4", OK, "storm_ok", keys, soc=float(p.storm_reserve_soc), hours=float(p.storm_lead_hours))


def grid_events(log: list[Mapping[str, Any]], tz: tzinfo) -> list[str]:
    """Tage, an denen das Gerät Unterspannung auf allen drei Phasen gemeldet hat."""
    phases: dict[str, set[str]] = defaultdict(set)
    for item in log:
        hit = _GRID_LOW.search(str(item.get("msg") or ""))
        stamp = item.get("time")
        if hit and isinstance(stamp, (int, float)):
            day = datetime.fromtimestamp(stamp / 1000, timezone.utc).astimezone(tz).date().isoformat()
            phases[day].add(hit.group(1))
    return sorted(day for day, seen in phases.items() if len(seen) == 3)


def check_outages(inp: AuditInput, hours: float | None) -> dict[str, Any]:
    if inp.device_log is None:
        return _check("3.5", SKIPPED, "log_missing")
    events = grid_events(inp.device_log, inp.tz)
    if not events:
        return _check("3.5", OK, "log_quiet", count=len(inp.device_log))
    return _check("3.5", INFO, "log_events", days=events, hours=hours)


def check_outage_setup(inp: AuditInput) -> dict[str, Any]:
    keys = ("outage_notify_targets", "outage_loads_enabled", "outage_loads_delay_min")
    if not inp.has_emergency_power:
        return _check("3.6", SKIPPED, "no_emergency_power", keys)
    if not inp.options.get("outage_notify_targets"):
        return _check("3.6", CHANGE, "outage_no_target", ("outage_notify_targets",))
    if inp.params.outage_loads_enabled:
        return _check("3.6", INFO, "outage_loads_on", keys, minutes=float(inp.params.outage_loads_delay_min))
    return _check("3.6", OK, "outage_ok", keys)


def check_reserve_conflicts(inp: AuditInput, reserve_max: float) -> dict[str, Any]:
    p = inp.params
    keys = ("fixed_reserve_enabled", "seasonal_reserve_enabled", "adaptive_reserve_enabled")
    if p.fixed_reserve_enabled and p.seasonal_reserve_enabled:
        return _check("3.7", TIDY, "reserve_fixed_wins", keys,
                      {"seasonal_reserve_enabled": False}, soc=float(p.fixed_reserve_soc))
    if p.adaptive_reserve_enabled and not p.seasonal_reserve_enabled:
        return _check("3.7", TIDY, "adaptive_idle", keys, {"adaptive_reserve_enabled": False})
    ceiling = min(p.charge_target, p.hard_soc_limit if p.hard_soc_limit_enabled else 100.0)
    if reserve_max > ceiling:
        return _check("3.7", CHANGE, "reserve_above_target", keys, reserve=reserve_max, target=float(ceiling))
    if inp.rescue_battery_on and reserve_max > 0:
        return _check("3.7", INFO, "device_reserve", keys)
    return _check("3.7", OK, "reserve_clean", keys)


# ------------------------------------------------------------ Hebel zum Rechnen


def _shift(value: float, by: float, low: float, high: float) -> float:
    return min(high, max(low, float(value) + by))


def _levers(p: MaestroParams, reserve_max: float, limit_binding: bool, priced: bool = False) -> list[_Lever]:
    """Was gegen den heutigen Stand gerechnet wird. Nur, was einen Unterschied machen kann."""
    levers: list[_Lever] = []

    def add(check: str, lever_id: str, *, wish: bool = False, offer: bool = True, **changes: Any) -> None:
        if any(getattr(p, k) != v for k, v in changes.items()):
            levers.append(_Lever(check, lever_id, changes, wish, offer))

    default = {
        "fixed_reserve_enabled": False,
        "adaptive_reserve_enabled": False,
        "seasonal_reserve_enabled": True,
        "reserve_winter_percent": float(DEFAULT_RESERVE_WINTER_PERCENT),
        "reserve_equinox_percent": float(DEFAULT_RESERVE_EQUINOX_PERCENT),
    }
    if reserve_max > 0 and any(getattr(p, k) != v for k, v in default.items()):
        add("3.1", "reserve_default", wish=True, **default)
    if reserve_max > 0 and p.seasonal_grid_charge_enabled and not p.fixed_reserve_enabled:
        add("3.3", "reserve_grid_off", wish=True, seasonal_grid_charge_enabled=False)
    if p.charge_target < 100 and not p.hard_soc_limit_enabled:
        add("4.1", "target_full", charge_target=100.0)
    if not p.charge_ramp_disabled:
        for lever_id, by in (("end_early", -2.0), ("end_late", 2.0)):
            if p.astro_enabled:
                add("4.1", lever_id, charge_end_sunset_offset_h=_shift(p.charge_end_sunset_offset_h, by, -8, 2))
            else:
                add("4.1", lever_id, winter_minimum_hour=_shift(p.winter_minimum_hour, by, 6, 18),
                    summer_charge_end=_shift(p.summer_charge_end, by, 12, 23))
    if p.charge_threshold > 0:
        add("4.2", "threshold_zero", charge_threshold=0.0)
    if not p.charge_ramp_disabled:
        add("4.3", "ramp_off", charge_ramp_disabled=True)
        if not p.fast_charge_floor_enabled:
            add("4.3", "floor_on", fast_charge_floor_enabled=True)
        if p.lower_corridor_pause_enabled:
            add("4.3", "corridor_off", lower_corridor_pause_enabled=False)
        if p.advanced_corridor and p.upper_corridor < p.max_charge_power:
            add("4.3", "corridor_wide", upper_corridor=float(p.max_charge_power))
    if p.spreading_enabled and not p.charge_ramp_disabled:
        add("4.4", "spreading_off", spreading_enabled=False)
        add("4.4", "spreading_full", spreading_target_soc=100.0)
    elif limit_binding:
        add("4.4", "spreading_on", spreading_enabled=True, charge_ramp_disabled=False)
    add("4.4", "late_off" if p.two_tier_enabled else "late_on", two_tier_enabled=not p.two_tier_enabled)
    if p.curtailment_guard_enabled:
        add("4.5", "guard_off", curtailment_guard_enabled=False)
    elif limit_binding:
        add("4.5", "guard_on", curtailment_guard_enabled=True)
    if p.morning_cap_enabled:
        add("4.6", "morning_off", morning_cap_enabled=False)
    if p.morning_cap_enabled or limit_binding:
        for level in _CAP_LEVELS:
            add("4.6", f"cap_{level}", morning_cap_enabled=True, morning_cap_soc=float(level))
    if p.morning_discharge_mode != "off":
        add("4.6", "unload_off", morning_discharge_mode="off")
    add("4.7", "astro_off" if p.astro_enabled else "astro_on", astro_enabled=not p.astro_enabled)
    # Ohne bekannte Preisunterschiede sähe jede Netzladung wie ein Verlust aus.
    # Den Bedarf aus den Prognosen von damals kennt die Jahresrechnung nicht und lüde zu viel.
    if priced and p.low_slot_grid_charge_enabled and not p.low_slot_forecast_based:
        add("6.5", "grid_charge_off", **strategy_updates(GRID_CHARGE_OFF, p))
        for lever_id, by in (("slot_less", -20.0), ("slot_more", 20.0)):
            add("6.5", lever_id, low_slot_target_soc=_shift(p.low_slot_target_soc, by, 10, 100))
    if priced and p.ht_enabled:
        add("6.7", "ht_off", ht_enabled=False)
    if p.hard_soc_limit_enabled:
        add("9.3", "hard_off", offer=False, hard_soc_limit_enabled=False)
    return levers


def _level_params(p: MaestroParams, level: float) -> MaestroParams:
    """Dieselbe Anlage mit das ganze Jahr gleicher Reserve."""
    return replace(
        p,
        fixed_reserve_enabled=False,
        adaptive_reserve_enabled=False,
        seasonal_reserve_enabled=level > 0,
        reserve_winter_percent=float(level),
        reserve_equinox_percent=float(level),
        seasonal_grid_charge_enabled=p.seasonal_grid_charge_enabled or p.fixed_reserve_enabled,
    )


def _free_params(p: MaestroParams) -> MaestroParams:
    """Akku ohne jede Bremse: so wenig Netzbezug, wie die Anlage hergibt."""
    return replace(
        _level_params(p, 0),
        charge_threshold=0.0, charge_target=100.0, charge_ramp_disabled=True, spreading_enabled=False,
        lower_corridor_pause_enabled=False, hard_soc_limit_enabled=False, gentle_charge_enabled=False,
        morning_cap_enabled=False, morning_discharge_mode="off",
    )


def _split(values: Mapping[str, float]) -> tuple[float, float]:
    winter = sum(v for month, v in values.items() if month[5:] in _WINTER)
    return winter, sum(values.values()) - winter


def _fit_pct(days: list[ReplayDay], runs: list[YearResult]) -> float:
    """Wie weit der echte Netzbezug außerhalb des Rechenbereichs liegt, in % des Bezugs.

    Die Einstellungen können sich im Jahr geändert haben. Deshalb gilt nicht der
    heutige Stand als Maßstab, sondern je Monat die Spanne vom freien Akku bis zur
    höchsten Reserve.
    """
    real: dict[str, float] = defaultdict(float)
    for day in days:
        real[day.month] += day.import_kwh
    outside = 0.0
    for month, value in real.items():
        spans = [run.month_import.get(month, 0.0) for run in runs]
        outside += max(0.0, min(spans) - value, value - max(spans))
    # Bei fast autarken Anlagen wären wenige kWh sonst riesige Prozentwerte.
    house = sum(sum(day.house_w) for day in days) / 1000.0
    return outside / max(sum(real.values()), house * 0.05, 1.0) * 100


def _efficiency(records: list[HourlyRecord], default: float) -> tuple[float, bool]:
    charged = sum(r.batt_charge_kwh for r in records)
    used = sum(r.batt_discharge_kwh for r in records)
    if charged >= 300 and 0.75 <= used / charged <= 0.99:
        return used / charged, True
    return default, False


# ---------------------------------------------------------------- Gesamtablauf


def run_audit(
    inp: AuditInput,
    progress: Callable[[int], None] | None = None,
    stop: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Alle Prüfungen. Ergebnis ist speicherbar (JSON)."""
    p = inp.params
    every = build_days(
        inp.records, lookback_days=p.adaptive_reserve_lookback_days, tz=inp.tz, prices=inp.prices
    )
    cutoff = inp.now.astimezone(timezone.utc) - timedelta(days=YEAR_DAYS + 1)
    days = [d for d in every if d.start >= cutoff]
    dynamic = p.tariff_mode == TARIFF_MODE_DYNAMIC
    if dynamic:
        priced = [d for d in days if d.price_q is not None]
        # Ohne echte Preise gibt es bei einem dynamischen Tarif keine Euro.
        euro = len(priced) >= MIN_DAYS and len(priced) >= 0.8 * len(days)
        days = priced if euro else days
    else:
        euro = p.fixed_buy_price > 0
    known = {d.start for d in days}
    earlier = [d for d in every if d.start < cutoff and d.start not in known]

    reserves = [reserve_on(d, p, inp.tz) for d in days]
    reserve_now = reserves[-1] if reserves else 0.0
    checks = [
        check_sensors(inp), check_balance(inp), check_counters(inp), check_additional(inp),
        check_meters(inp, days), check_consumers(inp),
        check_capacity(inp), check_power_limits(inp), check_kwp(inp), check_feed_in(inp), check_location(inp),
    ]
    capacity = inp.measured_capacity_kwh or p.battery_capacity_kwh
    efficiency, measured_eff = _efficiency(
        [r for r in inp.records if r.timestamp >= cutoff], inp.default_efficiency
    )
    hours_per_pct = _hours_per_pct(days, capacity, efficiency)
    base = {
        "created": inp.now.isoformat(timespec="seconds"),
        "days": len(days),
        "full_year": len(days) >= FULL_YEAR_MIN_DAYS,
        "euro": euro,
        "control_active": inp.control_active,
        "efficiency": round(efficiency * 100, 1),
        "efficiency_measured": measured_eff,
        "capacity_kwh": round(capacity, 1),
    }
    static = [
        check_storm(inp, reserve_now),
        check_outages(inp, hours_per_pct[0] * reserve_now if reserve_now else None),
        check_outage_setup(inp),
        check_reserve_conflicts(inp, max(reserves, default=0.0)),
    ]
    if len(days) < MIN_DAYS:
        checks.append(_check("1.7", INFO, "history_short", days=len(days), needed=MIN_DAYS))
        checks += [_check(c, SKIPPED, "need_history") for c in _SIMULATED]
        checks += more_checks(inp, days, capacity, efficiency)
        return {**base, "fit": None, "checks": _sorted(checks + static), "steps": [], "reserve": None}

    scale = YEAR_DAYS / len(days) if base["full_year"] else 1.0
    limit_kw = p.feed_in_limit_percent / 100 * p.installed_kwp
    binding = limit_kw > 0 and _peak_hour_kw(inp, "grid_out_kwh") >= 0.9 * limit_kw
    levers = _levers(p, max(reserves), binding, any(d.price_q is not None for d in days))
    total_runs = 2 + len(RESERVE_LEVELS) + len(levers) + 3 * MAX_STEPS
    done = 0

    def simulate(params: MaestroParams, sample: list[ReplayDay] = days, eff: float = efficiency) -> YearResult:
        nonlocal done
        out = run_year(
            sample, params, tz=inp.tz, capacity_kwh=capacity,
            max_discharge_w=inp.max_discharge_w, efficiency=eff, stop=stop,
        )
        done += 1
        if progress is not None:
            progress(min(99, int(done / total_runs * 100)))
        return out

    now_run = simulate(p)
    level_runs = {level: simulate(_level_params(p, level)) for level in RESERVE_LEVELS}
    for lever in levers:
        lever.result = simulate(replace(p, **lever.changes))
        lever.gain = (now_run.net_eur - lever.result.net_eur) * scale
        lever.gain_kwh = (now_run.import_kwh - lever.result.import_kwh) * scale

    fit = _fit_pct(days, [now_run, simulate(_free_params(p)), *level_runs.values()])
    trusted = fit <= _FIT_MAX_PCT
    checks.append(_check_history(days, now_run, fit, base["full_year"]))
    steps, combined = (
        _pick_steps(p, levers, now_run, simulate, earlier, efficiency, scale, euro) if trusted else ([], None)
    )
    picked = {step["id"] for step in steps}
    reserve = _reserve_view(level_runs, hours_per_pct, reserves, scale)
    if p.storm_reserve_enabled and euro and trusted:
        static[0]["values"]["day_eur"] = _storm_day_cost(reserve, p.storm_reserve_soc, reserve_now)
    checks += static
    checks += _reserve_checks(inp, now_run, level_runs[0], reserves, hours_per_pct, scale, levers, picked, trusted)
    checks += _charge_checks(inp, now_run, levers, picked, scale, binding, trusted, len(days))
    checks += more_checks(
        inp, days, capacity, efficiency, now_run=now_run, scale=scale, binding=binding, trusted=trusted,
        effects={c: _effects(levers, c) for c in ("6.5", "6.7", "9.3")}, picked={s["check"] for s in steps},
    )
    return {
        **base,
        "fit": round(fit, 1),
        "trusted": trusted,
        "now": _numbers(now_run, scale, capacity),
        "combined": _numbers(combined, scale, capacity) if combined else None,
        "steps": steps,
        "reserve": reserve,
        "checks": _sorted(checks),
    }


_SIMULATED = ("3.1", "3.2", "3.3", "4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7")


def _sorted(checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(checks, key=lambda c: [int(part) for part in c["id"].split(".")])


def _numbers(run: YearResult, scale: float, capacity: float) -> dict[str, float]:
    return {
        "net": round(run.net_eur * scale, 2),
        "import": round(run.import_kwh * scale, 1),
        "export": round(run.export_kwh * scale, 1),
        "autarky": round(run.autarky_pct, 1),
        "cycles": round(run.throughput_kwh / 2 / capacity * scale, 1),
        "curtailed": round(run.curtailed_kwh * scale, 1),
    }


def _hours_per_pct(days: list[ReplayDay], capacity: float, efficiency: float) -> tuple[float, float]:
    """Stunden Notstrom je Prozent Reserve beim mittleren Verbrauch (Winter, Sommer)."""
    out = []
    for winter in (True, False):
        loads = [sum(d.house_w) / 24 for d in days if (d.month[5:] in _WINTER) == winter]
        watts = sum(loads) / len(loads) if loads else 0.0
        out.append(capacity * 10 * efficiency**0.5 / watts if watts > 0 else 0.0)
    if not out[0] or not out[1]:
        out = [max(out)] * 2
    return out[0], out[1]


def _reserve_view(
    runs: Mapping[int, YearResult], hours: tuple[float, float], reserves: list[float], scale: float
) -> dict[str, Any]:
    """Preis jeder Reservehöhe, Winter und Sommer getrennt. Beides lässt sich addieren."""
    zero = _split(runs[0].month_net)
    return {
        "levels": list(runs),
        "winter": [round((_split(r.month_net)[0] - zero[0]) * scale, 1) for r in runs.values()],
        "summer": [round((_split(r.month_net)[1] - zero[1]) * scale, 1) for r in runs.values()],
        "winter_hours": [round(level * hours[0], 1) for level in runs],
        "summer_hours": [round(level * hours[1], 1) for level in runs],
        "now": [round(max(reserves)), round(min(reserves))],
    }


def _pick_steps(
    p: MaestroParams,
    levers: list[_Lever],
    now_run: YearResult,
    simulate: Callable[..., YearResult],
    earlier: list[ReplayDay],
    efficiency: float,
    scale: float,
    euro: bool,
) -> tuple[list[dict[str, Any]], YearResult | None]:
    """Beste Schritte zusammen rechnen. Jeder muss auch in der Gegenprobe helfen."""
    limit = MIN_GAIN_EUR if euro else MIN_GAIN_KWH
    levers = [lv for lv in levers if lv.offer]
    touched: dict[str, Any] = {}

    def value(run: YearResult) -> float:
        return run.net_eur if euro else run.import_kwh

    ranked = sorted(levers, key=lambda lv: -(lv.gain if euro else lv.gain_kwh))
    params, current = p, now_run
    steps: list[dict[str, Any]] = []
    previous_year = len(earlier) >= FULL_YEAR_MIN_DAYS
    worse_eff = max(0.6, efficiency - 0.07)
    sample = {"sample": earlier} if previous_year else {"eff": worse_eff}
    control = simulate(p, **sample) if any(
        (lv.gain if euro else lv.gain_kwh) >= limit for lv in ranked
    ) else None
    for lever in ranked:
        alone = lever.gain if euro else lever.gain_kwh
        if len(steps) >= MAX_STEPS or alone < limit or control is None:
            break
        trial_params = replace(params, **lever.changes)
        # Zwei Schritte dürfen dieselbe Einstellung nicht gegeneinander verändern.
        if trial_params == params or any(touched.get(k, v) != v for k, v in lever.changes.items()):
            continue
        trial = simulate(trial_params)
        if (value(current) - value(trial)) * scale < limit:
            continue
        counter = simulate(trial_params, **sample)
        # Kippt die Wirkung mit dem Vorjahr oder mehr Verlust, gibt es keine Empfehlung.
        if (value(control) - value(counter)) * scale < limit / 2:
            continue
        steps.append(
            {
                "id": lever.id,
                "check": lever.check,
                "wish": lever.wish,
                # Gegen heute und gegen die Schritte davor: Jeder Schritt lässt sich auch einzeln übernehmen.
                "changes": {
                    k: v for k, v in lever.changes.items() if getattr(params, k) != v or getattr(p, k) != v
                },
                "gain": round((current.net_eur - trial.net_eur) * scale, 1) if euro else None,
                "gain_kwh": round((current.import_kwh - trial.import_kwh) * scale, 1),
                "counter": "previous_year" if previous_year else "efficiency",
                "counter_gain": round((control.net_eur - counter.net_eur) * scale, 1) if euro else None,
            }
        )
        touched.update(lever.changes)
        params, current, control = trial_params, trial, counter
    return steps, current if steps else None


def _check_history(
    days: list[ReplayDay], now_run: YearResult, fit: float, full_year: bool
) -> dict[str, Any]:
    real = sum(d.import_kwh for d in days)
    values = {"days": len(days), "fit": fit, "real": real, "model": now_run.import_kwh}
    keys = ("sizing_analysis_days",)
    if fit > _FIT_MAX_PCT:
        return _check("1.7", CHANGE, "model_off", keys, **values)
    # Deutlich anderer Bezug als gerechnet heißt: Die Einstellungen standen im Jahr anders.
    if abs(now_run.import_kwh - real) > 0.15 * max(real, 1.0):
        return _check("1.7", INFO, "settings_moved", keys, **values)
    return _check("1.7", OK if full_year and fit <= _FIT_GOOD_PCT else INFO, "model_ok", keys, **values)


def _by_id(levers: list[_Lever]) -> dict[str, _Lever]:
    return {lever.id: lever for lever in levers}


def _reserve_checks(
    inp: AuditInput, now_run: YearResult, free: YearResult, reserves: list[float],
    hours: tuple[float, float], scale: float, levers: list[_Lever], picked: set[str], trusted: bool,
) -> list[dict[str, Any]]:
    p, by_id = inp.params, _by_id(levers)
    keys = ("fixed_reserve_enabled", "fixed_reserve_soc", "seasonal_reserve_enabled",
            "reserve_winter_percent", "reserve_equinox_percent")
    top = max(reserves)
    price = (now_run.net_eur - free.net_eur) * scale
    price_kwh = (now_run.import_kwh - free.import_kwh) * scale
    if top <= 0:
        first = _check("3.1", CHOOSE if inp.has_emergency_power else INFO, "reserve_none", keys)
    else:
        lever = by_id.get("reserve_default")
        first = _check(
            "3.1", CHOOSE, "reserve_price", keys,
            high=top, low=min(reserves), price=price, price_kwh=price_kwh,
            hours=hours[0] * top, gain=lever.gain if lever else 0.0,
            gain_kwh=lever.gain_kwh if lever else 0.0,
            default_hours=hours[0] * DEFAULT_RESERVE_WINTER_PERCENT,
            winter=DEFAULT_RESERVE_WINTER_PERCENT, summer=DEFAULT_RESERVE_EQUINOX_PERCENT,
        )
    if not trusted and top > 0:
        first = _check("3.1", INFO, "model_untrusted", keys)

    adaptive_keys = ("adaptive_reserve_enabled", "adaptive_reserve_max_soc", "adaptive_reserve_min_soc",
                     "adaptive_reserve_safety_factor")
    if not (p.adaptive_reserve_enabled and p.seasonal_reserve_enabled and not p.fixed_reserve_enabled):
        second = _check("3.2", OK, "adaptive_off", adaptive_keys)
    else:
        at_max = sum(r >= p.adaptive_reserve_max_soc - 0.01 for r in reserves) / len(reserves) * 100
        at_min = sum(r <= p.adaptive_reserve_min_soc + 0.01 for r in reserves) / len(reserves) * 100
        if at_max >= 90 or at_min >= 90:
            second = _check(
                "3.2", CHANGE, "adaptive_stuck", adaptive_keys,
                share=max(at_max, at_min),
                soc=float(p.adaptive_reserve_max_soc if at_max >= at_min else p.adaptive_reserve_min_soc),
            )
        else:
            second = _check("3.2", OK, "adaptive_moves", adaptive_keys, low=min(reserves), high=top)

    grid_kwh = now_run.grid_charge_kwh.get(PHASE_RESERVE_PROTECTION, 0.0) * scale
    booked = _journal_kwh(inp.journal, PHASE_RESERVE_PROTECTION)
    grid_keys = ("seasonal_grid_charge_enabled", "soc_hysteresis_percent")
    if top <= 0:
        third = _check("3.3", OK, "reserve_grid_none", grid_keys)
    elif not (p.seasonal_grid_charge_enabled or p.fixed_reserve_enabled):
        third = _check("3.3", OK, "reserve_grid_sun", grid_keys)
    elif not trusted:
        third = _check("3.3", INFO, "model_untrusted", grid_keys)
    else:
        third = _check(
            "3.3", CHANGE if "reserve_grid_off" in picked else INFO, "reserve_grid_on", grid_keys,
            kwh=grid_kwh, booked=booked,
            hold=reserve_band(top, p.soc_hysteresis_percent)[1],
        )
    return [first, second, third]


def _journal_kwh(journal: Mapping[str, Any], phase: str) -> float:
    return float(sum(day["grid_kwh"].get(phase, 0.0) for day in journal.values()))


def _effects(levers: list[_Lever], check: str) -> list[dict[str, Any]]:
    """Wirkung je Änderung. Von mehreren Werten derselben Einstellung bleibt der beste."""
    out: dict[str, _Lever] = {}
    for lever in levers:
        if lever.check != check:
            continue
        group = next((v for v in _VARIANTS if lever.id.startswith(v)), lever.id)
        if group not in out or (lever.gain, lever.gain_kwh) > (out[group].gain, out[group].gain_kwh):
            out[group] = lever
    return [{"id": lv.id, "gain": round(lv.gain, 1), "gain_kwh": round(lv.gain_kwh, 1)} for lv in out.values()]


def _storm_day_cost(reserve: Mapping[str, Any], storm: float, now: float) -> float:
    """Was ein Wintertag mit der Unwetterreserve statt der üblichen kostet, in Euro."""
    levels, prices = reserve["levels"], reserve["winter"]

    def price(level: float) -> float:
        for low, high, a, b in zip(levels, levels[1:], prices, prices[1:], strict=False):
            if level <= high:
                return a + (b - a) * (level - low) / (high - low)
        return prices[-1]

    return round(max(0.0, price(storm) - price(now)) / 182, 2)


_CHARGE_KEYS: dict[str, tuple[str, ...]] = {
    "4.1": ("charge_target", "winter_minimum_hour", "summer_charge_end", "charge_end_sunset_offset_h"),
    "4.2": ("charge_threshold",),
    "4.3": ("charge_ramp_disabled", "fast_charge_floor_enabled", "lower_corridor_pause_enabled", "upper_corridor"),
    "4.4": ("spreading_enabled", "spreading_target_soc", "two_tier_enabled"),
    "4.5": ("curtailment_guard_enabled", "feed_in_limit_percent"),
    "4.6": ("morning_cap_enabled", "morning_cap_soc", "morning_discharge_mode"),
    "4.7": ("astro_enabled",),
}


def _charge_checks(
    inp: AuditInput, now_run: YearResult, levers: list[_Lever], picked: set[str],
    scale: float, binding: bool, trusted: bool, days: int,
) -> list[dict[str, Any]]:
    p = inp.params
    facts: dict[str, dict[str, Any]] = {
        "4.1": {"target": float(p.charge_target), "full_share": now_run.full_days / days * 100},
        "4.2": {
            "threshold": float(p.charge_threshold),
            "kwh": now_run.grid_charge_kwh.get(PHASE_EMERGENCY, 0.0) * scale,
            "booked": _journal_kwh(inp.journal, PHASE_EMERGENCY),
        },
        "4.3": {"ramp_off": bool(p.charge_ramp_disabled)},
        "4.4": {},
        "4.5": {"kwh": now_run.curtailed_kwh * scale, "binding": binding},
        "4.6": {"active": bool(p.morning_cap_enabled or p.morning_discharge_mode != "off")},
        "4.7": {"active": bool(p.astro_enabled)},
    }
    out = []
    for check, keys in _CHARGE_KEYS.items():
        if not trusted:
            out.append(_check(check, SKIPPED, "model_untrusted", keys))
            continue
        effects = _effects(levers, check)
        status = CHANGE if any(e["id"] in picked for e in effects) else OK
        out.append(_check(check, status, "charge", keys, effects=effects, **facts[check]))
    return out
