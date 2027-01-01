"""Entscheidungsprotokoll: Regelwechsel und geänderte Einstellungen der letzten 30 Tage.

Reines Python ohne Home-Assistant-Aufrufe. Gespeichert und gefüllt wird es in
``coordinator_decision_log``.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

from .const import PHASE_OFF

KEEP_DAYS = 30
# Bei einer schwingenden Regelung geht Alter verloren, nicht Speicherplatz.
MAX_ENTRIES = 3000
MAX_SETTINGS = 500
_SECRET = ("token", "password", "service", "api_key", "secret")
_MAX_TEXT = 120


def _num(value: Any, digits: int = 0) -> float | None:
    try:
        out = round(float(value), digits)
    except (TypeError, ValueError):
        return None
    return out if out == out and abs(out) != float("inf") else None


def _plain(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return _num(value, 3)
    return str(value)[:_MAX_TEXT]


def decision_entry(
    decision: Any,
    state: Any,
    now: datetime,
    *,
    price: float | None = None,
    sent_charge_w: float | None = None,
    sent_discharge_w: float | None = None,
    max_charge_w: float | None = None,
    max_discharge_w: float | None = None,
) -> dict[str, Any]:
    """Eine Entscheidung mit den Messwerten, auf denen sie beruht."""
    trace = getattr(decision, "trace", None)
    gate = getattr(trace, "winning_gate", None)
    won = next((g for g in trace.gates if g.name == gate), None) if trace is not None and gate else None
    return {
        "at": now.isoformat(timespec="seconds"),
        "phase": decision.phase,
        "gate": gate,
        "reason": decision.reason,
        "mode": decision.power_mode,
        "terms": [
            {
                "name": t.name,
                "actual": _plain(t.actual),
                "expected": _plain(t.expected),
                "setting_key": t.setting_key,
                "passed": bool(t.passed),
            }
            for t in (won.terms if won is not None else ())
        ],
        "soc": _num(state.soc, 1),
        "pv_w": _num(state.pv_power),
        "house_w": _num(state.house_power),
        "grid_w": _num(state.grid_power),
        "battery_w": _num(state.battery_power),
        "wallbox_w": _num(state.wallbox_power),
        "price": _num(price, 4),
        "charge_w": _num(decision.charge_power_limit),
        "discharge_w": _num(decision.discharge_power_limit),
        "sent_charge_w": _num(sent_charge_w),
        "sent_discharge_w": _num(sent_discharge_w),
        # Nur Vorgaben unter der offenen Obergrenze begrenzen wirklich.
        "limits": [
            name
            for name, value, top in (
                ("charge", decision.charge_power_limit, max_charge_w),
                ("discharge", decision.discharge_power_limit, max_discharge_w),
            )
            if value is not None and top is not None and value < top
        ],
    }


def is_new(last: Mapping[str, Any] | None, entry: Mapping[str, Any]) -> bool:
    """Wechsel von Phase, Regel oder Begrenzung zählen. Der Begründungstext enthält Messwerte."""
    return last is None or any(last.get(key) != entry[key] for key in ("phase", "gate", "limits"))


def settings_snapshot(options: Mapping[str, Any]) -> dict[str, Any]:
    """Einfache Einstellungswerte ohne Zugangsdaten und ohne Listen."""
    return {
        key: value
        for key, value in options.items()
        if (value is None or isinstance(value, (bool, int, float, str)))
        and not any(part in key.lower() for part in _SECRET)
    }


def setting_changes(
    before: Mapping[str, Any], after: Mapping[str, Any], now: datetime
) -> list[dict[str, Any]]:
    at = now.isoformat(timespec="seconds")
    return [
        {"at": at, "key": key, "old": _plain(before.get(key)), "new": _plain(after.get(key))}
        for key in sorted(set(before) | set(after))
        if before.get(key) != after.get(key)
    ]


def _when(item: Mapping[str, Any]) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(item.get("at")))
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def prune(items: list[dict[str, Any]], now: datetime, limit: int) -> list[dict[str, Any]]:
    """Älteste zuerst. Zu alte und unlesbare Einträge entfallen."""
    oldest = now - timedelta(days=KEEP_DAYS)
    kept = [i for i in items if isinstance(i, dict) and (when := _when(i)) is not None and when >= oldest]
    return kept[-limit:]


def on_day(items: list[dict[str, Any]], day: date, tz: tzinfo) -> list[dict[str, Any]]:
    return [i for i in items if (when := _when(i)) is not None and when.astimezone(tz).date() == day]


def before_day(items: list[dict[str, Any]], day: date, tz: tzinfo) -> list[dict[str, Any]]:
    """Der letzte Eintrag vor dem Tag, falls es einen gibt."""
    return [i for i in items if (when := _when(i)) is not None and when.astimezone(tz).date() < day][-1:]


def first_entry(items: list[dict[str, Any]]) -> datetime | None:
    """Beginn des Protokolls."""
    return next((when for i in items if (when := _when(i)) is not None), None)


def limits_on_day(
    items: list[dict[str, Any]], day: date, tz: tzinfo, now: datetime
) -> tuple[dict[str, list[tuple[datetime, datetime]]], bool, bool]:
    """Zeiten mit begrenztem Laden und Entladen, ob das Protokoll den Tag abdeckt, ob geregelt wurde."""
    start = datetime.combine(day, time(), tz)
    end = min(datetime.combine(day + timedelta(days=1), time(), tz), now)
    known = [(when, i) for i in items if "limits" in i and (when := _when(i)) is not None]
    ranges: dict[str, list[tuple[datetime, datetime]]] = {"charge": [], "discharge": []}
    active = False
    for n, (when, item) in enumerate(known):
        first = max(when, start)
        last = min(known[n + 1][0] if n + 1 < len(known) else end, end)
        if first >= last:
            continue
        active = active or item.get("phase") != PHASE_OFF
        for name, found in ranges.items():
            if name not in item["limits"]:
                continue
            if found and found[-1][1] == first:
                found[-1] = (found[-1][0], last)
            else:
                found.append((first, last))
    return ranges, bool(known) and known[0][0] <= start, active


def history_item(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Eintrag in der Form, die Verlauf und Warum-Abfrage lesen."""
    when = _when(entry)
    return {
        "phase": entry.get("phase"),
        "reason": entry.get("reason"),
        "power_mode": entry.get("mode"),
        "charge_power_limit": entry.get("charge_w"),
        "timestamp": entry.get("at"),
        "timestamp_display": when.strftime("%d.%m.%Y %H:%M:%S") if when else "",
        "warum_snapshot": {"winning_gate": entry.get("gate"), "terms": entry.get("terms") or []},
    }


def merged_history(
    live: list[dict[str, Any]], entries: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Kurzer Verlauf im Speicher und davor das Protokoll, neueste zuerst."""
    stamps = [when for i in live if (when := _when({"at": i.get("timestamp")})) is not None]
    first = min(stamps, default=None)
    older = [e for e in entries if first is None or ((when := _when(e)) is not None and when < first)]
    return [*live, *(history_item(e) for e in reversed(older))]
