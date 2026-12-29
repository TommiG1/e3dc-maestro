"""Octopus Germany (thecem/octopus_germany) → Maestro-Preiskurve.

Der Sensor ``…_electricity_price_with_variable_grid_fee`` enthält den Bruttopreis
inklusive Modul-3-Netzentgelt. Die Intervalle von heute stehen im Attribut
``price_combinations``: je Preis ein Eintrag mit ``intervals`` (``start``/``end``).

Zeittarife wie Octopus Go haben jeden Tag dieselben Preise. Für sie wiederholt
Maestro den Tag, damit der Preisplan über Mitternacht hinaus rechnen kann. Beim
dynamischen Tarif gilt jeder Tag für sich, dort bleibt es bei heute.

Der Sensor ``…_electricity_price`` (Tarif ohne Modul 3) führt bei Zeittarifen wie
Heat und Go die Fenster im Attribut ``timeslots``: Preis in Cent brutto plus
``activation_rules`` mit Uhrzeiten in Ortszeit.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Any, Mapping

from .price_curve import _parse_dt, _to_float

_COMBINATIONS = "price_combinations"
_COMBINED_PRICE = "combined_price_gross_eur_per_kwh"
_TARIFF_PRICE = "tariff_price_gross_eur_per_kwh"
# Go hat zwei Tarifpreise, Heat drei; der dynamische Tarif bis zu 96 am Tag.
_MAX_DAILY_TARIFF_PRICES = 4
_TIMESLOTS = "timeslots"
_FORECAST_RATES = "rates"
_STEP = _dt.timedelta(minutes=15)
_MIDNIGHT = _dt.time(0, 0)
# Heute plus zwei Tage deckt den 48-Stunden-Horizont ab.
_REPEAT_DAYS = 3


@dataclass(frozen=True)
class OctopusGermanyCurve:
    slots: list[dict[str, Any]]  # price_curve-Format: start, end, price (€/kWh)
    repeats_daily: bool


def includes_grid_fee(attributes: Mapping[str, Any]) -> bool:
    """True, wenn der Sensor das Modul-3-Netzentgelt schon eingerechnet hat."""
    return isinstance(attributes.get(_COMBINATIONS), list)


def read_octopus_germany(
    attributes: Mapping[str, Any], now: _dt.datetime
) -> OctopusGermanyCurve | None:
    """Kurve aus einem der beiden Preis-Sensoren oder ``None``."""
    return octopus_germany_curve(attributes, now.tzinfo) or timeslot_curve(attributes, now)


def octopus_germany_curve(
    attributes: Mapping[str, Any], tz: _dt.tzinfo | None
) -> OctopusGermanyCurve | None:
    """Preis-Slots aus ``price_combinations`` oder ``None`` ohne nutzbare Daten."""
    raw = attributes.get(_COMBINATIONS)
    if not isinstance(raw, list):
        return None
    tz = tz or _dt.timezone.utc
    today: list[tuple[_dt.datetime, _dt.datetime, float]] = []
    tariff_prices: set[float | None] = set()
    for combination in raw:
        if not isinstance(combination, Mapping):
            continue
        price = _to_float(combination.get(_COMBINED_PRICE))
        intervals = combination.get("intervals")
        if price is None or not isinstance(intervals, list):
            continue
        for interval in intervals:
            if not isinstance(interval, Mapping):
                continue
            start = _parse_dt(interval.get("start"), tz)
            end = _parse_dt(interval.get("end"), tz)
            if start is None or end is None or end <= start:
                continue
            today.append((start.astimezone(tz), end.astimezone(tz), price))
            tariff_prices.add(_to_float(combination.get(_TARIFF_PRICE)))
    if not today:
        return None

    # Ohne Tarifpreis ist offen, ob morgen dasselbe gilt.
    repeats = None not in tariff_prices and len(tariff_prices) <= _MAX_DAILY_TARIFF_PRICES
    slots: list[dict[str, Any]] = []
    for offset in range(_REPEAT_DAYS if repeats else 1):
        # In Ortszeit verschieben, damit 00:30 auch nach der Zeitumstellung 00:30 bleibt.
        shift = _dt.timedelta(days=offset)
        for start, end, price in today:
            slots.append(
                {
                    "start": (start + shift).astimezone(_dt.timezone.utc),
                    "end": (end + shift).astimezone(_dt.timezone.utc),
                    "price": price,
                }
            )
    slots.sort(key=lambda slot: slot["start"])
    return OctopusGermanyCurve(slots=slots, repeats_daily=repeats)


def _parse_clock(value: Any) -> _dt.time | None:
    if not isinstance(value, str):
        return None
    try:
        return _dt.time.fromisoformat(value).replace(tzinfo=None)
    except ValueError:
        return None


def _in_window(clock: _dt.time, start: _dt.time, end: _dt.time) -> bool:
    """Wie in der Integration: Ende 00:00 heißt Tagesende, 00:00–00:00 ganztägig."""
    if end == _MIDNIGHT:
        return clock >= start
    if start <= end:
        return start <= clock < end
    return clock >= start or clock < end


def timeslot_curve(
    attributes: Mapping[str, Any], now: _dt.datetime
) -> OctopusGermanyCurve | None:
    """Preis-Slots aus ``timeslots`` (feste Uhrzeiten, jeden Tag gleich).

    Viertelstunden statt ganzer Fenster, damit die Modul-3-Schicht auch dann
    stimmt, wenn deren Zeiten mitten in einem Tariffenster wechseln.
    """
    raw = attributes.get(_TIMESLOTS)
    # Dynamischer Tarif: Die echte Kurve steht in ``rates``.
    if not isinstance(raw, list) or attributes.get(_FORECAST_RATES):
        return None
    windows: list[tuple[_dt.time, _dt.time, float]] = []
    for timeslot in raw:
        if not isinstance(timeslot, Mapping):
            continue
        rules = timeslot.get("activation_rules")
        if not isinstance(rules, list):
            continue
        cents = _to_float(timeslot.get("rate"))
        if cents is None or cents <= 0:
            return None  # "0" heißt dort: Preis unbekannt
        for rule in rules:
            if not isinstance(rule, Mapping):
                continue
            start = _parse_clock(rule.get("from_time"))
            end = _parse_clock(rule.get("to_time"))
            if start is not None and end is not None:
                windows.append((start, end, round(cents / 100.0, 6)))
    # Ein einziger Preis ist kein Zeittarif, sehr viele sind ein dynamischer.
    if not 2 <= len({price for _, _, price in windows}) <= _MAX_DAILY_TARIFF_PRICES:
        return None

    tz = now.tzinfo or _dt.timezone.utc
    midnight = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
    # In UTC weitergehen und in Ortszeit nachschlagen: lückenlos bei Zeitumstellung.
    cursor = midnight.astimezone(_dt.timezone.utc)
    end_utc = (midnight + _dt.timedelta(days=_REPEAT_DAYS)).astimezone(_dt.timezone.utc)
    slots: list[dict[str, Any]] = []
    while cursor < end_utc:
        clock = cursor.astimezone(tz).time()
        price = next((p for start, end, p in windows if _in_window(clock, start, end)), None)
        if price is not None:
            slots.append({"start": cursor, "end": cursor + _STEP, "price": price})
        cursor += _STEP
    return OctopusGermanyCurve(slots=slots, repeats_daily=True) if slots else None
