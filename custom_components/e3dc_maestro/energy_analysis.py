"""KI-Bericht: Faktenpaket, Auftrag an die KI und Prüfung der Antwort.

Maestro rechnet und gewichtet. Die KI schreibt nur Text und nennt Werte als
``{{platzhalter}}``, die erst hier durch Zahlen ersetzt werden.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import date, datetime, tzinfo
from statistics import median
from typing import Any

from .monthly_report import _number, month_label

Hourly = Mapping[datetime, float]

MAX_TOPICS = 4
MAX_STEPS = 3
_MAX_FIELD_CHARS = 1500
_NIGHT_HOURS = range(1, 5)
_MIN_NIGHTS = 7
_CAR_HOUR_KWH = 0.05
_CAR_DAY_KWH = 5.0
_MIN_CAR_KWH = 10.0
_MIN_BASE_W = 150.0
_HIGH_SOC = 90.0
_IDLE_SOC = 70.0
_IDLE_CYCLES_PER_DAY = 0.35
_MIN_WAPE_GAIN = 5.0
_MIN_TARIFF_DAYS = 300
_MIN_TARIFF_GAIN_EUR = 20.0
_GOOD_PAYBACK_YEARS = 12.0

# Faktum -> Einheit, Beschreibung deutsch, Beschreibung englisch.
FACTS: dict[str, tuple[str, str, str]] = {
    "net_cost": ("eur", "Netzstrom minus Einspeiseerlös im Monat, ohne Grundgebühr", "Grid power minus feed-in revenue this month, without base fee"),
    "net_income": ("eur", "Überschuss aus Einspeisung minus Netzstrom im Monat, ohne Grundgebühr", "Surplus of feed-in revenue over grid power this month, without base fee"),
    "grid_cost": ("eur", "Kosten für Netzstrom", "Cost of grid power"),
    "previous_cost": ("eur", "Kosten für Netzstrom im Vormonat", "Cost of grid power in the previous month"),
    "year_ago_cost": ("eur", "Kosten für Netzstrom im gleichen Monat des Vorjahres", "Cost of grid power in the same month last year"),
    "grid_kwh": ("kwh", "Strom aus dem Netz", "Energy from the grid"),
    "pv_kwh": ("kwh", "PV-Ertrag", "PV yield"),
    "feed_in_kwh": ("kwh", "Eingespeister Strom", "Energy fed into the grid"),
    "autarky": ("pct", "Autarkie, Anteil der Eigenversorgung", "Self-sufficiency"),
    "avg_price": ("ct", "Durchschnittlich bezahlter Netzstrompreis", "Average price paid for grid power"),
    "base_load": ("w", "Dauerlast des Hauses in der Nacht", "Constant load of the house at night"),
    "base_load_share": ("pct", "Anteil der Dauerlast am Hausverbrauch ohne Auto", "Share of the constant load in household use without the car"),
    "base_load_cost": ("eur_max", "Kosten der Dauerlast im Monat, falls ganz aus dem Netz", "Monthly cost of the constant load if fully from the grid"),
    "hundred_watts": ("w", "Vergleichsgröße für weniger Dauerlast", "Reference amount of reduced constant load"),
    "hundred_watts_saving": ("eur_max", "Ersparnis im Monat, wenn die Dauerlast um {{hundred_watts}} sinkt", "Monthly saving if the constant load drops by {{hundred_watts}}"),
    "house_per_day": ("kwh", "Hausverbrauch pro Tag ohne Auto", "Household use per day without the car"),
    "car_kwh": ("kwh", "An der Wallbox geladen", "Charged at the wallbox"),
    "car_cost": ("eur_max", "Kosten der Autoladungen, falls ganz aus dem Netz", "Cost of car charging if fully from the grid"),
    "car_days": ("n", "Tage mit Autoladung", "Days with car charging"),
    "car_days_share": ("pct", "Anteil dieser Tage an den Monatskosten, einschließlich Hausverbrauch", "Share of those days in monthly cost, including household use"),
    "cost_other_days": ("eur2", "Kosten an einem Tag ohne Autoladung im Schnitt", "Average cost of a day without car charging"),
    "soc_mean": ("pct", "Akkustand im Monatsmittel", "Average battery level this month"),
    "soc_high_days": ("n", "Tage mit einem mittleren Akkustand ab {{soc_high_limit}}", "Days with an average battery level of at least {{soc_high_limit}}"),
    "soc_high_limit": ("pct", "Schwelle für einen hohen Akkustand", "Threshold for a high battery level"),
    "cycles": ("n1", "Volle Akkuzyklen im Monat", "Full battery cycles this month"),
    "soh": ("pct", "Akkugesundheit des schwächsten Moduls", "Health of the weakest battery module"),
    "soh_loss": ("points", "Verlust an Akkugesundheit pro Jahr, aus bisherigen Messwerten", "Battery health lost per year, from past readings"),
    "reserve": ("pct", "Aktuell gehaltene Akkureserve", "Battery reserve currently held"),
    "reserve_hours": ("h", "So lange reicht diese Reserve beim mittleren Hausverbrauch", "How long this reserve lasts at average household use"),
    "forecast_gap": ("pct", "Um so viel lag der PV-Ertrag unter der Prognose", "PV yield was this far below the forecast"),
    "forecast_plus": ("pct", "Um so viel lag der PV-Ertrag über der Prognose", "PV yield was this far above the forecast"),
    "forecast_error": ("pct", "Aktueller Prognosefehler ohne Korrektur", "Current forecast error without correction"),
    "forecast_error_corrected": ("pct", "Prognosefehler mit der gelernten Korrektur", "Forecast error with the learned correction"),
    "grid_charge_kwh": ("kwh", "Aus dem Netz in den Akku geladen", "Charged into the battery from the grid"),
    "grid_charge_price": ("ct", "Mittlerer Preis dieser Netzladung", "Average price of that grid charging"),
    "month_price": ("ct", "Mittlerer Strompreis im Monat", "Average power price this month"),
    "tariff_diff": ("eur", "Unterschied der Jahreskosten zum besten Vergleichstarif", "Difference in yearly cost to the best comparison tariff"),
    "expansion_battery": ("kwh", "Zusätzlicher Akku in der wirtschaftlichsten Variante", "Additional battery in the most economical variant"),
    "expansion_pv": ("kwp", "Zusätzliche PV in der wirtschaftlichsten Variante", "Additional PV in the most economical variant"),
    "expansion_cost": ("eur", "Kosten dieser Variante mit den Preisen aus Maestro", "Cost of that variant at the prices set in Maestro"),
    "expansion_saving": ("eur", "Gerechnete Ersparnis pro Jahr", "Calculated saving per year"),
    "expansion_years": ("years", "Zeit, bis sich diese Variante rechnet", "Time until that variant pays off"),
}

_OVERVIEW = (
    "net_cost", "net_income", "grid_cost", "previous_cost", "year_ago_cost", "grid_kwh", "pv_kwh",
    "feed_in_kwh", "autarky", "avg_price",
)

# Thema -> Fakten, Hintergrund deutsch, Hintergrund englisch.
TOPICS: dict[str, tuple[tuple[str, ...], str, str]] = {
    "base_load": (
        ("base_load", "base_load_share", "base_load_cost", "hundred_watts", "hundred_watts_saving", "house_per_day"),
        "Diese Last läuft Tag und Nacht und fällt deshalb kaum auf. Welche Geräte dahinterstecken, weiß Maestro nicht. Man findet sie, indem man Geräte einzeln misst oder abschaltet. Kühlgeräte, Heizung, medizinische Geräte und Netzwerk bleiben dabei an.",
        "This load runs day and night, so it goes unnoticed. Maestro does not know which devices cause it. You find them by measuring or switching off devices one at a time. Fridges, heating, medical devices and network gear stay on.",
    ),
    "car": (
        ("car_kwh", "car_cost", "car_days", "car_days_share", "cost_other_days"),
        "Autoladungen erzeugen einzelne teure Tage. Ob die Ladung zu dieser Zeit nötig war, weiß Maestro nicht.",
        "Car charging creates single expensive days. Maestro does not know whether charging at that time was necessary.",
    ),
    "battery_idle": (
        ("soc_mean", "soc_high_days", "soc_high_limit", "cycles", "soh", "soh_loss", "reserve", "reserve_hours"),
        "Der Akku stand lange hoch und wurde wenig genutzt. Lange hohe Ladestände lassen Lithium-Akkus schneller altern. Wie viel Notstrom nötig ist, entscheidet der Besitzer. Warum der Akku so hoch stand, ist nicht gemessen.",
        "The battery stayed high for long and was barely used. Long periods at a high level make lithium batteries age faster. How much backup power is needed is the owner's decision. Why the battery stayed high was not measured.",
    ),
    "forecast_correction": (
        ("forecast_error", "forecast_error_corrected", "forecast_gap", "forecast_plus"),
        "Maestro hat eine Korrektur gelernt, sie ist aber ausgeschaltet. Der Schalter heißt 'PV-Prognose-Korrektur'. Er kostet nichts und lässt sich jederzeit zurücknehmen.",
        "Maestro has learned a correction, but it is switched off. The switch is called 'PV forecast correction'. It costs nothing and can be undone at any time.",
    ),
    "grid_charge_expensive": (
        ("grid_charge_kwh", "grid_charge_price", "month_price"),
        "Der Akku wurde zu überdurchschnittlichen Preisen aus dem Netz geladen. Das kann eine Reserve gewesen sein.",
        "The battery was charged from the grid at above-average prices. That may have been for a reserve.",
    ),
    "tariff_better": (
        ("tariff_diff",),
        "Der beste gespeicherte Vergleichstarif wäre im Jahr um diesen Betrag günstiger gewesen, gerechnet mit eigenen Messwerten. Vergangene Preise garantieren keine künftigen.",
        "The best saved comparison tariff would have been cheaper by this amount per year, based on the owner's readings. Past prices do not guarantee future ones.",
    ),
    "expansion_worth": (
        ("expansion_battery", "expansion_pv", "expansion_cost", "expansion_saving", "expansion_years"),
        "Diese Variante rechnet sich mit den in Maestro eingetragenen Preisen. Vor einer Entscheidung gehört ein echtes Angebot dazu.",
        "This variant pays off at the prices set in Maestro. A real quote is needed before deciding.",
    ),
}

# Was sich nicht lohnt. Eigener Abschnitt, damit keine Empfehlung daraus wird.
SKIPS: dict[str, tuple[tuple[str, ...], str, str]] = {
    "tariff_worse": (
        ("tariff_diff",),
        "Alle gespeicherten Vergleichstarife wären teurer. Der beste wäre im Jahr um diesen Betrag teurer als der jetzige.",
        "All saved comparison tariffs would cost more. The best one would cost this much more per year than the current one.",
    ),
    "expansion_slow": (
        ("expansion_battery", "expansion_pv", "expansion_cost", "expansion_saving", "expansion_years"),
        "Selbst die wirtschaftlichste Ausbauvariante braucht mit den in Maestro eingetragenen Preisen sehr lange.",
        "Even the most economical expansion takes very long at the prices set in Maestro.",
    ),
}


# ---------------------------------------------------------------- Rechnen


def _by_day(series: Hourly, tz: tzinfo, *, mean: bool = False) -> dict[date, float]:
    rows: dict[date, list[float]] = {}
    for hour, value in series.items():
        rows.setdefault(hour.astimezone(tz).date(), []).append(value)
    return {d: sum(v) / len(v) if mean else sum(v) for d, v in rows.items()}


def night_load_w(series: Mapping[str, Hourly], tz: tzinfo) -> float | None:
    """Median der Hauslast zwischen 1 und 5 Uhr, ohne Stunden mit Autoladung."""
    parts = [series.get(k) or {} for k in ("self_use", "discharge", "import")]
    if not all(parts):
        return None
    grid_charge, car = series.get("grid_to_battery") or {}, series.get("wallbox") or {}
    loads: list[float] = []
    nights: set[date] = set()
    for hour in parts[2]:
        local = hour.astimezone(tz)
        if local.hour not in _NIGHT_HOURS or car.get(hour, 0.0) > _CAR_HOUR_KWH:
            continue
        if any(hour not in part for part in parts):
            continue
        loads.append(max(0.0, sum(part[hour] for part in parts) - grid_charge.get(hour, 0.0)))
        nights.add(local.date())
    return median(loads) * 1000.0 if len(nights) >= _MIN_NIGHTS else None


def build_analysis(
    report: Mapping[str, Any],
    series: Mapping[str, Hourly],
    soc: Hourly,
    tz: tzinfo,
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """Fakten, nach möglicher Wirkung sortierte Themen und Tageswerte des Monats.

    ``context`` trägt den Stand von heute (Akku, Reserve, Tarif, Ausbau) und bleibt
    für ältere Monate leer.
    """
    v = report["values"]
    days = report["days_covered"]
    price = v.get("avg_price")
    facts: dict[str, float | None] = {
        "grid_cost": v.get("cost"),
        "previous_cost": ((report.get("previous") or {}).get("values") or {}).get("cost"),
        "year_ago_cost": ((report.get("year_ago") or {}).get("values") or {}).get("cost"),
        "grid_kwh": v.get("import"),
        "pv_kwh": v.get("pv"),
        "feed_in_kwh": v.get("export"),
        "autarky": v.get("autarky"),
        "avg_price": price,
    }
    if v.get("net") is not None:
        facts["net_cost" if v["net"] >= 0 else "net_income"] = abs(v["net"])
    # Thema -> mögliche Wirkung in Euro pro Monat; ohne Geldwert ein kleiner fester Rang.
    impact: dict[str, float] = {}
    skips: list[str] = []

    car = v.get("wallbox") or 0.0
    house = None if v.get("consumption") is None else max(0.0, v["consumption"] - car)
    if house:
        facts["house_per_day"] = house / days

    base = night_load_w(series, tz)
    if base is not None and base >= _MIN_BASE_W and house and price:
        kwh_day = base / 1000.0 * 24
        saving = 0.1 * 24 * days * price
        facts |= {
            "base_load": base,
            "base_load_share": min(100.0, kwh_day * days / house * 100.0),
            "base_load_cost": kwh_day * days * price,
            "hundred_watts": 100.0,
            "hundred_watts_saving": saving,
        }
        impact["base_load"] = saving

    cost_day = _by_day(series.get("cost") or {}, tz)
    car_day = _by_day(series.get("wallbox") or {}, tz)
    if car >= _MIN_CAR_KWH and price:
        charging = {d for d, kwh in car_day.items() if kwh >= _CAR_DAY_KWH}
        other = [c for d, c in cost_day.items() if d not in charging]
        total = sum(cost_day.values())
        facts |= {"car_kwh": car, "car_cost": car * price}
        if charging and other and total > 0:
            facts |= {
                "car_days": len(charging),
                "car_days_share": sum(cost_day.get(d, 0.0) for d in charging) / total * 100.0,
                "cost_other_days": sum(other) / len(other),
            }
        impact["car"] = 3.0

    soc_day = _by_day(soc, tz, mean=True)
    capacity = context.get("capacity_kwh") or 0.0
    if soc_day:
        facts["soc_mean"] = sum(soc_day.values()) / len(soc_day)
        high = sum(1 for s in soc_day.values() if s >= _HIGH_SOC)
        if high:
            facts |= {"soc_high_days": high, "soc_high_limit": _HIGH_SOC}
        if capacity > 0 and v.get("discharge") is not None:
            facts["cycles"] = v["discharge"] / capacity
            if facts["soc_mean"] >= _IDLE_SOC and facts["cycles"] / days < _IDLE_CYCLES_PER_DAY:
                impact["battery_idle"] = 6.0
    facts["soh"], facts["soh_loss"] = context.get("soh"), context.get("soh_loss")
    reserve = context.get("reserve")
    if reserve and capacity > 0 and house:
        facts["reserve"] = reserve
        facts["reserve_hours"] = reserve / 100.0 * capacity / (house / days / 24)

    deviation = v.get("forecast_deviation")
    if deviation is not None and abs(deviation) >= 1:
        facts["forecast_gap" if deviation < 0 else "forecast_plus"] = abs(deviation)
    raw, corrected = context.get("wape_raw"), context.get("wape_corrected")
    if raw is not None and corrected is not None and raw - corrected >= _MIN_WAPE_GAIN:
        if not context.get("correction_on"):
            facts |= {"forecast_error": raw, "forecast_error_corrected": corrected}
            impact["forecast_correction"] = 5.0

    for finding in report["findings"]:
        if finding["id"] == "grid_charge_expensive":
            f = finding["values"]
            facts |= {"grid_charge_kwh": f["kwh"], "grid_charge_price": f["price"], "month_price": f["mean"]}
            impact["grid_charge_expensive"] = f["kwh"] * (f["price"] - f["mean"])

    tariff = context.get("tariff_diff")
    if tariff is not None and abs(tariff) >= _MIN_TARIFF_GAIN_EUR:
        facts["tariff_diff"] = abs(tariff)
        if tariff < 0:
            impact["tariff_better"] = -tariff / 12
        else:
            skips.append("tariff_worse")

    expansion = context.get("expansion")
    if expansion:
        facts |= {f"expansion_{k}": expansion.get(k) for k in ("cost", "saving", "years")}
        facts |= {f"expansion_{k}": expansion.get(k) or None for k in ("battery", "pv")}
        if expansion["years"] <= _GOOD_PAYBACK_YEARS:
            impact["expansion_worth"] = expansion["saving"] / 12
        else:
            skips.append("expansion_slow")

    grid_day = _by_day(series.get("import") or {}, tz)
    return {
        "facts": {k: round(float(x), 4) for k, x in facts.items() if x is not None},
        "topics": sorted(impact, key=lambda t: -impact[t])[:MAX_TOPICS],
        "skips": skips,
        "daily": [
            {
                "day": d.isoformat(),
                "cost": round(cost_day[d], 2),
                "grid": round(grid_day.get(d, 0.0), 1),
                "car": round(car_day.get(d, 0.0), 1),
                "soc": round(soc_day[d], 1) if d in soc_day else None,
            }
            for d in sorted(cost_day)
        ],
    }


def tariff_difference(result: Any) -> float | None:
    """Jahreskosten des besten Vergleichstarifs minus aktueller Tarif (Euro)."""
    if not isinstance(result, dict) or result.get("status") != "ok":
        return None
    if (result.get("days_covered") or 0) < _MIN_TARIFF_DAYS:
        return None
    costs = {
        t.get("key"): t.get("cost_real_flows_eur")
        for t in result.get("tariffs") or []
        if isinstance(t, dict) and isinstance(t.get("cost_real_flows_eur"), (int, float))
    }
    current = costs.pop("current", None)
    return min(costs.values()) - current if costs and current is not None else None


# ---------------------------------------------------------------- Formatieren


def format_fact(key: str, value: float, lang: str) -> str:
    unit = FACTS[key][0]
    de = lang == "de"
    if unit in ("eur", "eur_max", "eur2"):
        text = _number(value, 2 if unit == "eur2" else 0, lang)
        amount = f"{text} €" if de else f"€{text}"
        return amount if unit != "eur_max" else f"{'bis zu' if de else 'up to'} {amount}"
    if unit == "pct":
        return f"{_number(value, 0, lang)}{' ' if de else ''}%"
    if unit == "ct":
        return f"{_number(value * 100, 1, lang)} ct/kWh"
    if unit == "w":
        return f"{_number(round(value, -1), 0, lang)} Watt" + ("" if de else "s")
    if unit in ("kwh", "kwp"):
        name = "kWh" if unit == "kwh" else "kWp"
        return f"{_number(value, 1 if value < 10 else 0, lang)} {name}"
    if unit == "points":
        text = _number(value, 1, lang)
        return f"{text} {'Prozentpunkte' if de else 'percentage points'}"
    if unit == "h":
        return f"{_number(value, 0, lang)} {'Stunden' if de else 'hours'}"
    if unit == "years":
        return f"{_number(value, 0, lang)} {'Jahre' if de else 'years'}"
    return _number(value, 1 if unit == "n1" else 0, lang)


_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")
# "nach 18 Jahre" -> "nach 18 Jahren"
_DATIVE = re.compile(
    r"\b((?:nach|in|seit|von|mit|bei|aus)(?: (?:etwa|rund|nur|erst|über))? [\d.,]+ (?:Jahre|Prozentpunkte))\b", re.I
)
_SENTENCE_LIMIT = re.compile(r"(^|[.!?]\s)([bu])(?=is zu |p to )")


def fill(text: str, facts: Mapping[str, float], lang: str) -> str:
    text = _PLACEHOLDER.sub(lambda m: format_fact(m[1], facts[m[1]], lang), text)
    if lang == "de":
        text = _DATIVE.sub(r"\1n", text)
    return _SENTENCE_LIMIT.sub(lambda m: m[1] + m[2].upper(), text)


def _used_facts(analysis: Mapping[str, Any]) -> list[str]:
    """Nur Fakten, die zu einem gesendeten Thema oder zum Überblick gehören."""
    keys = list(_OVERVIEW)
    for topic in analysis["topics"]:
        keys += TOPICS[topic][0]
    for skip in analysis["skips"]:
        keys += SKIPS[skip][0]
    return [k for k in dict.fromkeys(keys) if k in analysis["facts"]]


# ---------------------------------------------------------------- Auftrag

_PROMPT = {
    "de": """Du bist ein erfahrener Energieberater und schreibst dem Besitzer einer PV-Anlage mit Hausakku die Analyse für {month}. Er soll verstehen, was er in keiner Übersicht sieht, und wissen, was er tun kann. Schreibe prägnant, warm und direkt.

REGELN
1. Schreibe keine Ziffern. Jeder Wert steht als Platzhalter in doppelten geschweiften Klammern, genau wie unten benannt. Einheit und "bis zu" sind im Platzhalter schon enthalten, schreibe sie nicht dazu.
2. Verwende nur die Fakten unten. Verbinde sie und erkläre Ursache und Wirkung.
3. Vermutungen kennzeichnest du mit "vermutlich". Versprich keine Ersparnis, die nicht dasteht.
4. Die Reihenfolge der Themen hat Maestro berechnet. Das erste Thema bestimmt die Schlagzeile.
5. Du-Form, kurze Sätze, keine Gedankenstriche, keine Semikolons, keine Floskeln. Jeder Gedanke nur einmal.
6. Schreibe auf Deutsch.""",
    "en": """You are an experienced energy adviser writing the analysis for {month} to the owner of a PV system with a home battery. They should understand what no overview shows and know what they can do. Write concisely, warmly and directly.

RULES
1. Write no digits. Every value is a placeholder in double curly braces, named exactly as below. The unit and "up to" are already part of the placeholder, do not add them.
2. Use only the facts below. Connect them and explain cause and effect.
3. Mark assumptions with "probably". Promise no saving that is not listed.
4. Maestro calculated the order of the topics. The first topic sets the headline.
5. Address the reader as "you", short sentences, no dashes, no semicolons, no filler. Make each point only once.
6. Write in English.""",
}

_WORDS = {
    "de": {
        "partial": "Der Monat läuft noch, die Werte sind ein Zwischenstand.",
        "gaps": "An einigen Tagen fehlen Messwerte.",
        "overview": "ÜBERBLICK", "topic": "THEMA", "skip": "LOHNT SICH NICHT",
        "background": "Hintergrund",
        "edit": "ÜBERARBEITUNG\nUnten steht ein Entwurf. Schreibe ihn als Chefredakteur neu: überraschender Einstieg, klare Rangfolge, kein Satz zu viel. Alle Regeln gelten weiter.",
        "errors": "Diese Fehler müssen weg",
        "headline": "Kernaussage zum ersten Thema, höchstens vierzehn Wörter",
        "intro": "Drei Sätze: Was hat den Monat bestimmt und was nicht",
        "title": "Titel zum Thema {t}, höchstens acht Wörter",
        "text": "Drei bis fünf Sätze zum Thema {t}",
        "step": "Konkreter Schritt zum Thema {t}, ein bis zwei Sätze, beginnt mit einem Verb",
        "skips": "Zwei bis drei Sätze: Was sich nicht lohnt und warum",
        "outlook": "Zwei Sätze: Worauf im nächsten Monat zu achten ist, mit einer messbaren Aufgabe",
        "question": "Eine Frage an den Besitzer, deren Antwort bei einer Entscheidung hilft",
    },
    "en": {
        "partial": "The month is still running, the values are interim.",
        "gaps": "Readings are missing on some days.",
        "overview": "OVERVIEW", "topic": "TOPIC", "skip": "NOT WORTH IT",
        "background": "Background",
        "edit": "REVISION\nBelow is a draft. Rewrite it as an editor-in-chief: a surprising opening, a clear order, no sentence too many. All rules still apply.",
        "errors": "These errors must go",
        "headline": "Key message of the first topic, at most fourteen words",
        "intro": "Three sentences: what shaped the month and what did not",
        "title": "Title for topic {t}, at most eight words",
        "text": "Three to five sentences on topic {t}",
        "step": "Concrete step for topic {t}, one or two sentences, starts with a verb",
        "skips": "Two to three sentences: what is not worth it and why",
        "outlook": "Two sentences: what to watch next month, with one measurable task",
        "question": "One question to the owner whose answer helps with a decision",
    },
}


def build_prompt(report: Mapping[str, Any], lang: str) -> str:
    """Der vollständige Auftrag. Genau dieser Text wird auch als Vorschau gezeigt."""
    analysis = report["analysis"]
    facts, words = analysis["facts"], _WORDS[lang]
    column = 1 if lang == "de" else 2

    def _lines(keys: tuple[str, ...]) -> list[str]:
        return [
            f"{{{{{k}}}}} = {format_fact(k, facts[k], lang)}: "
            + fill(FACTS[k][column], {**facts, "soc_high_limit": _HIGH_SOC, "hundred_watts": 100.0}, lang)
            for k in keys
            if k in facts
        ]

    out = [_PROMPT[lang].replace("{month}", month_label(report["month"], lang)), "", words["overview"]]
    if report["partial"]:
        out.append(words["partial"])
    if report["days_covered"] < report["days_total"]:
        out.append(words["gaps"])
    out += _lines(_OVERVIEW)
    for heading, ids, table in (
        (words["topic"], analysis["topics"], TOPICS),
        (words["skip"], analysis["skips"], SKIPS),
    ):
        for name in ids:
            out += ["", f"{heading} {name}", *_lines(table[name][0]), f"{words['background']}: {table[name][column]}"]
    return "\n".join(out)


def build_structure(analysis: Mapping[str, Any], lang: str) -> dict[str, dict[str, Any]]:
    """Felder der Antwort, passend zu den Themen des Monats."""
    words = _WORDS[lang]
    fields = {"headline": words["headline"], "intro": words["intro"]}
    for topic in analysis["topics"]:
        fields[f"{topic}_title"] = words["title"].format(t=topic)
        fields[f"{topic}_text"] = words["text"].format(t=topic)
    for topic in analysis["topics"][:MAX_STEPS]:
        fields[f"{topic}_step"] = words["step"].format(t=topic)
    if analysis["skips"]:
        fields["skips"] = words["skips"]
    fields["outlook"], fields["question"] = words["outlook"], words["question"]
    return {
        name: {"description": text, "required": True, "selector": {"text": {"multiline": True}}}
        for name, text in fields.items()
    }


def edit_prompt(base: str, draft: Mapping[str, Any], errors: list[str], lang: str) -> str:
    words = _WORDS[lang]
    parts = [base, "", words["edit"]]
    if errors:
        parts.append(f"{words['errors']}: " + "; ".join(errors))
    parts.append(json.dumps(dict(draft), ensure_ascii=False, indent=1))
    return "\n".join(parts)


# ---------------------------------------------------------------- Prüfen

_UNIT_AFTER = re.compile(r"\}\}\s*(?:€|%|Euro\b|Prozent\b|percent\b|kWh\b|kWp\b|Watts?\b|ct\b|Stunden\b|hours\b|Jahren?\b|years\b)", re.I)
_LIMIT_BEFORE = re.compile(r"(?:bis zu|höchstens|maximal|up to|at most)\s*\{\{\s*(\w+)\s*\}\}", re.I)


def clean_answer(answer: Any, analysis: Mapping[str, Any], lang: str) -> tuple[dict[str, str], list[str]]:
    """Antwort auf die erwarteten Felder kürzen und jeden Wert prüfen."""
    allowed = set(_used_facts(analysis))
    raw = answer if isinstance(answer, dict) else {}
    texts: dict[str, str] = {}
    errors: list[str] = []
    for name in build_structure(analysis, lang):
        value = raw.get(name)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{name}: fehlt")
            continue
        text = re.sub(r"\s+", " ", value).strip()
        text = re.sub(r";\s+(\w)", lambda m: ". " + m[1].upper(), text)
        text = re.sub(r"\s+[–—]\s+", ", ", text)
        # "bis zu" steckt bei Obergrenzen schon im Wert.
        text = _LIMIT_BEFORE.sub(
            lambda m: f"{{{{{m[1]}}}}}" if FACTS.get(m[1], ("",))[0] == "eur_max" else m[0], text
        )
        texts[name] = text
        unknown = [k for k in _PLACEHOLDER.findall(text) if k not in allowed]
        rest = _PLACEHOLDER.sub("", text)
        if unknown:
            errors.append(f"{name}: unbekannte Platzhalter {', '.join(unknown)}")
        if re.search(r"\d", rest):
            errors.append(f"{name}: Ziffern ohne Platzhalter")
        if "{" in rest or "}" in rest:
            errors.append(f"{name}: kaputte Platzhalter")
        if _UNIT_AFTER.search(text):
            errors.append(f"{name}: Einheit doppelt")
        if len(text) > _MAX_FIELD_CHARS:
            errors.append(f"{name}: zu lang")
    return texts, errors


def render(report: Mapping[str, Any]) -> dict[str, Any] | None:
    """Gespeicherten KI-Text mit Zahlen füllen, ``None`` ohne gültigen Text."""
    ai, analysis = report.get("ai"), report.get("analysis")
    if not ai or not analysis:
        return None
    lang, facts = ai["lang"], analysis["facts"]
    texts, errors = clean_answer(ai["texts"], analysis, lang)
    if errors:
        return None
    text = {k: fill(t, facts, lang) for k, t in texts.items()}
    topics = analysis["topics"]
    return {
        "lang": lang,
        "created": ai["created"],
        "headline": text["headline"],
        "intro": text["intro"],
        "sections": [{"id": t, "title": text[f"{t}_title"], "text": text[f"{t}_text"]} for t in topics],
        "steps": [text[f"{t}_step"] for t in topics[:MAX_STEPS]],
        "skips": text.get("skips"),
        "outlook": text["outlook"],
        "question": text["question"],
    }
