"""Monatsbericht: Kennzahlen, Befunde und Text. Reine Rechenlogik ohne Home Assistant."""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any

from .const import (
    PHASE_EMERGENCY,
    PHASE_FEED_IN_LIMIT,
    PHASE_RESERVE_PROTECTION,
)

UTC = timezone.utc

# Berichtswert -> Schlüssel des Tageszähler-Sensors, dessen Langzeitstatistik zählt.
SERIES_SENSORS: dict[str, str] = {
    "pv": "pv_production_today",
    "import": "grid_draw_today",
    "export": "grid_feed_in_today",
    "charge": "charged_today",
    "discharge": "discharged_today",
    "self_use": "eigenverbrauch_heute",
    "wallbox": "wallbox_energy_today",
    "grid_to_battery": "grid_to_battery_today",
    "cost": "kosten_heute",
    "revenue": "einspeise_erloes_heute",
    "savings": "pv_ersparnis_heute",
    "wear": "akku_verschleiss_heute",
}

MIN_HOURS_PER_DAY = 20
MIN_COMPARE_COVERAGE = 0.8
MAX_FINDINGS = 5
JOURNAL_KEEP_DAYS = 70

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_MIN_GRID_CHARGE_KWH = 5.0
_MIN_JOURNAL_KWH = 1.0
_MIN_LIMIT_HOURS = 1.0
_PRICE_TOLERANCE = 0.05
_FORECAST_DEVIATION_PCT = 20.0
_PV_COUNTER_TOLERANCE = 0.15
_PV_COUNTER_MIN_KWH = 20.0
_MIN_FORECAST_DAYS = 10
_AUTARKY_STEP = 10.0
_PEAK_DAY_FACTOR = 2.0
_PEAK_DAY_MIN_EUR = 2.0

Hourly = Mapping[datetime, float]


# ---------------------------------------------------------------- Kalender


def is_month(value: Any) -> bool:
    return isinstance(value, str) and bool(_MONTH_RE.match(value))


def month_of(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def shift_month(month: str, delta: int) -> str:
    index = int(month[:4]) * 12 + int(month[5:7]) - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def month_bounds(month: str, tz: tzinfo) -> tuple[datetime, datetime]:
    """Anfang und Ende (exklusiv) des Ortsmonats in UTC."""

    def _start(value: str) -> datetime:
        return datetime(int(value[:4]), int(value[5:7]), 1, tzinfo=tz).astimezone(UTC)

    return _start(month), _start(shift_month(month, 1))


def days_in_month(month: str) -> int:
    nxt = shift_month(month, 1)
    first = date(int(month[:4]), int(month[5:7]), 1)
    return (date(int(nxt[:4]), int(nxt[5:7]), 1) - first).days


# ---------------------------------------------------------------- Tagesjournal


def journal_tick(
    journal: dict[str, dict[str, Any]],
    day: str,
    phase: str,
    hours: float,
    grid_to_battery_kwh: float,
) -> None:
    """Einen Regeltakt auf Phase und Netzladung des Tages buchen."""
    entry = journal.setdefault(day, {"phase_h": {}, "grid_kwh": {}})
    if hours > 0:
        entry["phase_h"][phase] = entry["phase_h"].get(phase, 0.0) + hours
    if grid_to_battery_kwh > 0:
        entry["grid_kwh"][phase] = entry["grid_kwh"].get(phase, 0.0) + grid_to_battery_kwh


def prune_journal(journal: Mapping[str, Any], today: date) -> dict[str, dict[str, Any]]:
    cutoff = (today - timedelta(days=JOURNAL_KEEP_DAYS)).isoformat()
    return {
        day: entry
        for day, entry in journal.items()
        if day >= cutoff
        and isinstance(entry, dict)
        and isinstance(entry.get("phase_h"), dict)
        and isinstance(entry.get("grid_kwh"), dict)
    }


def _journal_sum(journal: Mapping[str, Any], month: str, field: str, phase: str) -> float:
    return sum(
        float(entry[field].get(phase, 0.0))
        for day, entry in journal.items()
        if day.startswith(month)
    )


# ---------------------------------------------------------------- Kennzahlen


def covered_days(series: Hourly, tz: tzinfo) -> int:
    """Ortstage mit mindestens 20 Stundenwerten."""
    counts: dict[date, int] = {}
    for hour in series:
        day = hour.astimezone(tz).date()
        counts[day] = counts.get(day, 0) + 1
    return sum(1 for n in counts.values() if n >= MIN_HOURS_PER_DAY)


def month_values(series: Mapping[str, Hourly]) -> dict[str, float | None]:
    """Monatssummen. Fehlt eine Reihe ganz, bleibt der Wert ``None``."""
    values: dict[str, float | None] = {
        key: (sum(series[key].values()) if series.get(key) else None) for key in SERIES_SENSORS
    }
    direct = values.pop("self_use")
    grid_charge = values["grid_to_battery"] or 0.0
    # Verbrauch ohne den PV-Zähler: dessen Statistik kann doppelt gezählte Tage enthalten.
    consumption: float | None = None
    if direct is not None and values["import"] is not None and values["discharge"] is not None:
        consumption = max(0.0, direct + values["discharge"] + values["import"] - grid_charge)
    values["consumption"] = consumption
    values["pv_from_flows"] = None
    if direct is not None and values["export"] is not None and values["charge"] is not None:
        flows = max(0.0, direct + values["export"] + values["charge"] - grid_charge)
        counter = values["pv"]
        tolerance = max(_PV_COUNTER_MIN_KWH, flows * _PV_COUNTER_TOLERANCE)
        if counter is None or abs(counter - flows) > tolerance:
            values["pv"] = values["pv_from_flows"] = flows
    grid_import, cost, revenue = values["import"], values["cost"], values["revenue"]
    values["autarky"] = (
        min(100.0, max(0.0, (1.0 - grid_import / consumption) * 100.0))
        if consumption and grid_import is not None
        else None
    )
    values["net"] = cost - revenue if cost is not None and revenue is not None else None
    values["avg_price"] = cost / grid_import if cost is not None and grid_import else None
    return values


def _comparison(
    month: str, series: Mapping[str, Hourly] | None, tz: tzinfo
) -> dict[str, Any] | None:
    if not series or not series.get("import"):
        return None
    if covered_days(series["import"], tz) < days_in_month(month) * MIN_COMPARE_COVERAGE:
        return None
    return {"month": month, "values": _rounded(month_values(series))}


def _rounded(values: Mapping[str, float | None]) -> dict[str, float | None]:
    return {
        key: None if value is None else round(value, 4 if key == "avg_price" else 2)
        for key, value in values.items()
    }


def forecast_deviation_pct(
    samples: Sequence[Mapping[str, Any]], start: datetime, end: datetime
) -> float | None:
    """Abweichung des PV-Ertrags von der Prognose, nur aus verwertbaren Stunden."""
    actual = forecast = 0.0
    days: set[date] = set()
    for sample in samples:
        try:
            when = datetime.fromisoformat(str(sample["start"]))
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            if not start <= when < end:
                continue
            a, f = float(sample["actual_wh"]), float(sample["forecast_wh"])
        except (KeyError, TypeError, ValueError):
            continue
        actual += a
        forecast += f
        days.add(when.date())
    if len(days) < _MIN_FORECAST_DAYS or forecast <= 0:
        return None
    return (actual / forecast - 1.0) * 100.0


# ---------------------------------------------------------------- Befunde


def _finding(fid: str, weight: int, **values: float | str) -> dict[str, Any]:
    return {
        "id": fid,
        "weight": weight,
        "values": {k: round(v, 4) if isinstance(v, float) else v for k, v in values.items()},
    }


def _price_finding(grid_charge: Hourly, prices: Hourly) -> dict[str, Any] | None:
    """Mittlerer Preis der Netzladung gegen den Monatsschnitt."""
    total = sum(v for v in grid_charge.values() if v > 0)
    priced = {h: v for h, v in grid_charge.items() if v > 0 and h in prices}
    kwh = sum(priced.values())
    if total < _MIN_GRID_CHARGE_KWH or kwh < total * MIN_COMPARE_COVERAGE or not prices:
        return None
    paid = sum(v * prices[h] for h, v in priced.items()) / kwh
    mean = sum(prices.values()) / len(prices)
    if paid > mean * (1.0 + _PRICE_TOLERANCE):
        return _finding("grid_charge_expensive", 3, kwh=total, price=paid, mean=mean)
    if paid < mean * (1.0 - _PRICE_TOLERANCE):
        return _finding("grid_charge_cheap", 1, kwh=total, price=paid, mean=mean)
    return None


def _peak_day(cost: Hourly, tz: tzinfo) -> dict[str, Any] | None:
    per_day: dict[date, float] = {}
    for hour, value in cost.items():
        day = hour.astimezone(tz).date()
        per_day[day] = per_day.get(day, 0.0) + value
    if len(per_day) < 7:
        return None
    day, top = max(per_day.items(), key=lambda item: item[1])
    mean = sum(per_day.values()) / len(per_day)
    if top < _PEAK_DAY_MIN_EUR or top < mean * _PEAK_DAY_FACTOR:
        return None
    return _finding("peak_day", 2, day=day.isoformat(), cost=top, mean=mean)


def build_report(
    month: str,
    series: Mapping[str, Hourly],
    tz: tzinfo,
    now: datetime,
    *,
    previous: Mapping[str, Hourly] | None = None,
    year_ago: Mapping[str, Hourly] | None = None,
    prices: Hourly | None = None,
    forecast_samples: Sequence[Mapping[str, Any]] = (),
    journal: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Bericht für einen Monat, ``None`` ohne einen einzigen vollen Messtag.

    ``prices`` nur bei dynamischer Abrechnung übergeben. Ein laufender Monat wird
    nicht verglichen, seine Summen sind noch unvollständig.
    """
    grid_import = series.get("import") or {}
    covered = covered_days(grid_import, tz)
    if covered == 0:
        return None
    start, end = month_bounds(month, tz)
    partial = now < end
    values = month_values(series)
    deviation = forecast_deviation_pct(forecast_samples, start, end)
    values["forecast_deviation"] = deviation

    prev = None if partial else _comparison(shift_month(month, -1), previous, tz)
    year = None if partial else _comparison(shift_month(month, -12), year_ago, tz)

    findings: list[dict[str, Any] | None] = [
        _price_finding(series.get("grid_to_battery") or {}, prices or {}),
        _peak_day(series.get("cost") or {}, tz),
    ]
    if deviation is not None and abs(deviation) >= _FORECAST_DEVIATION_PCT:
        fid = "forecast_low_yield" if deviation < 0 else "forecast_high_yield"
        findings.append(_finding(fid, 2, pct=abs(deviation)))
    if prev is not None and values["autarky"] is not None:
        before = prev["values"].get("autarky")
        if before is not None and abs(values["autarky"] - before) >= _AUTARKY_STEP:
            fid = "autarky_up" if values["autarky"] > before else "autarky_down"
            findings.append(_finding(fid, 2, points=abs(values["autarky"] - before)))
    if journal:
        reserve = _journal_sum(journal, month, "grid_kwh", PHASE_RESERVE_PROTECTION)
        emergency = _journal_sum(journal, month, "grid_kwh", PHASE_EMERGENCY)
        limited = _journal_sum(journal, month, "phase_h", PHASE_FEED_IN_LIMIT)
        if emergency >= _MIN_JOURNAL_KWH:
            findings.append(_finding("emergency_charge", 3, kwh=emergency))
        if reserve >= _MIN_JOURNAL_KWH:
            findings.append(_finding("reserve_charge", 2, kwh=reserve))
        if limited >= _MIN_LIMIT_HOURS:
            findings.append(_finding("feed_in_limited", 1, hours=limited))
    ranked = sorted((f for f in findings if f), key=lambda f: -f["weight"])[:MAX_FINDINGS]

    local_now = now.astimezone(tz)
    return {
        "month": month,
        "partial": partial,
        "created": local_now.isoformat(timespec="seconds"),
        "days_covered": covered,
        "days_total": local_now.day - 1 if partial else days_in_month(month),
        "values": _rounded(values),
        "previous": prev,
        "year_ago": year,
        "findings": ranked,
    }


# ---------------------------------------------------------------- Text

_MONTHS = {
    "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"),
}

_TEXT: dict[str, dict[str, str]] = {
    "de": {
        "head_cost": "Im {month} hat dich Strom netto {net} gekostet.",
        "head_credit": "Im {month} hast du mit Strom netto {net} eingenommen.",
        "head_plain": "Dein Bericht für {month}.",
        "cost_parts": "Für Netzstrom fielen {cost} an, die Einspeisung brachte {revenue}. Die Grundgebühr ist nicht enthalten.",
        "cheaper": "Das sind {diff} weniger als im {month}.",
        "dearer": "Das sind {diff} mehr als im {month}.",
        "autarky": "Du hast dich zu {autarky} selbst versorgt. Verbraucht hast du {consumption}, davon kamen {imported} aus dem Netz.",
        "partial": "Der Monat läuft noch. Vergleiche mit anderen Monaten folgen nach dem Monatsende.",
        "pv_from_flows": "Der gespeicherte PV-Zähler passt nicht zu den übrigen Messwerten. Der PV-Ertrag ist deshalb aus Eigenverbrauch, Einspeisung und Akkuladung berechnet.",
        "gaps": "Für {covered} von {total} Tagen liegen vollständige Messwerte vor. Die Summen fallen deshalb vermutlich zu niedrig aus.",
        "grid_charge_expensive": "Der Akku hat {kwh} aus dem Netz geladen, im Schnitt für {price}. Der Monatsschnitt lag bei {mean}. Prüfe, ob das gewollt war.",
        "grid_charge_cheap": "Der Akku hat {kwh} aus dem Netz geladen und dabei im Schnitt {price} bezahlt. Der Monatsschnitt lag bei {mean}.",
        "peak_day": "Der teuerste Tag war der {day} mit {cost}. Im Schnitt waren es {mean} pro Tag.",
        "forecast_low_yield": "Die PV-Anlage brachte {pct} weniger als vorhergesagt.",
        "forecast_high_yield": "Die PV-Anlage brachte {pct} mehr als vorhergesagt.",
        "autarky_up": "Deine Autarkie liegt {points} Prozentpunkte über dem Vormonat.",
        "autarky_down": "Deine Autarkie liegt {points} Prozentpunkte unter dem Vormonat.",
        "emergency_charge": "Der Akku fiel unter die Ladeschwelle und wurde mit {kwh} aus dem Netz nachgeladen.",
        "reserve_charge": "Um die Reserve zu halten, kamen {kwh} aus dem Netz in den Akku.",
        "feed_in_limited": "Die Einspeisebegrenzung hat {hours} lang eingegriffen.",
        "hours": "{n} Stunden",
    },
    "en": {
        "head_cost": "In {month}, electricity cost you {net} net.",
        "head_credit": "In {month}, you earned {net} net from electricity.",
        "head_plain": "Your report for {month}.",
        "cost_parts": "Grid power cost {cost} and feed-in earned {revenue}. The base fee is not included.",
        "cheaper": "That is {diff} less than in {month}.",
        "dearer": "That is {diff} more than in {month}.",
        "autarky": "You covered {autarky} of your needs yourself. You used {consumption}, of which {imported} came from the grid.",
        "partial": "This month is still running. Comparisons with other months follow once it ends.",
        "pv_from_flows": "The stored PV counter does not match the other readings, so the PV yield is calculated from self-consumption, feed-in and battery charging.",
        "gaps": "Complete readings exist for {covered} of {total} days, so the totals are probably too low.",
        "grid_charge_expensive": "The battery charged {kwh} from the grid at an average of {price}. The monthly average was {mean}. Check whether that was intended.",
        "grid_charge_cheap": "The battery charged {kwh} from the grid at an average of {price}. The monthly average was {mean}.",
        "peak_day": "The most expensive day was {day} at {cost}. The daily average was {mean}.",
        "forecast_low_yield": "Your PV system produced {pct} less than forecast.",
        "forecast_high_yield": "Your PV system produced {pct} more than forecast.",
        "autarky_up": "Your self-sufficiency is {points} percentage points above the previous month.",
        "autarky_down": "Your self-sufficiency is {points} percentage points below the previous month.",
        "emergency_charge": "The battery fell below the charge threshold and was topped up with {kwh} from the grid.",
        "reserve_charge": "Keeping the reserve took {kwh} from the grid into the battery.",
        "feed_in_limited": "The feed-in limit was active for {hours}.",
        "hours": "{n} hours",
    },
}


def _number(value: float, digits: int, lang: str) -> str:
    text = f"{value:,.{digits}f}"
    return text.translate(str.maketrans(",.", ".,")) if lang == "de" else text


def month_label(month: str, lang: str) -> str:
    return f"{_MONTHS[lang][int(month[5:7]) - 1]} {month[:4]}"


def _format(key: str, value: Any, lang: str) -> str:
    if key == "day":
        day = date.fromisoformat(str(value))
        name = _MONTHS[lang][day.month - 1]
        return f"{day.day}. {name}" if lang == "de" else f"{name} {day.day}"
    number = float(value)
    if key in ("price", "mean_price"):
        return f"{_number(number * 100, 1, lang)} ct/kWh"
    if key == "kwh":
        return f"{_number(number, 1 if number < 10 else 0, lang)} kWh"
    if key == "pct":
        return f"{_number(number, 0, lang)} %" if lang == "de" else f"{_number(number, 0, lang)}%"
    if key == "points":
        return _number(number, 0, lang)
    if key == "hours":
        return _TEXT[lang]["hours"].format(n=_number(number, 1 if number < 10 else 0, lang))
    amount = _number(number, 2, lang)
    return f"{amount} €" if lang == "de" else f"€{amount}"


def finding_text(finding: Mapping[str, Any], lang: str) -> str:
    fid = str(finding["id"])
    # "mean" ist je nach Befund ein Preis oder ein Betrag.
    mean_key = "mean" if fid == "peak_day" else "mean_price"
    return _TEXT[lang][fid].format(
        **{
            key: _format(mean_key if key == "mean" else key, value, lang)
            for key, value in finding["values"].items()
        }
    )


def report_text(report: Mapping[str, Any], lang: str) -> dict[str, Any]:
    """Überschrift, Zusammenfassung und Befunde als fertige Sätze."""
    lang = lang if lang in _TEXT else "de"
    texts = _TEXT[lang]
    values = report["values"]
    label = month_label(report["month"], lang)
    net = values.get("net")
    summary: list[str] = []
    if net is None:
        headline = texts["head_plain"].format(month=label)
    else:
        head = "head_cost" if net >= 0 else "head_credit"
        headline = texts[head].format(month=label, net=_format("eur", abs(net), lang))
        summary.append(
            texts["cost_parts"].format(
                cost=_format("eur", values["cost"], lang),
                revenue=_format("eur", values["revenue"], lang),
            )
        )
        previous = report.get("previous")
        before = previous["values"].get("net") if previous else None
        if before is not None and abs(net - before) >= 0.01:
            summary.append(
                texts["cheaper" if net < before else "dearer"].format(
                    diff=_format("eur", abs(net - before), lang),
                    month=month_label(previous["month"], lang),
                )
            )
    if values.get("autarky") is not None:
        summary.append(
            texts["autarky"].format(
                autarky=_format("pct", values["autarky"], lang),
                consumption=_format("kwh", values["consumption"], lang),
                imported=_format("kwh", values["import"], lang),
            )
        )
    if values.get("pv_from_flows") is not None:
        summary.append(texts["pv_from_flows"])
    if report["partial"]:
        summary.append(texts["partial"])
    if report["days_covered"] < report["days_total"]:
        summary.append(
            texts["gaps"].format(covered=report["days_covered"], total=report["days_total"])
        )
    return {
        "title": label,
        "headline": headline,
        "summary": summary,
        "findings": [finding_text(f, lang) for f in report["findings"]],
    }
