"""Batteriegesundheit: entnommene Energie aus tiefen Entladungen messen und einordnen.

Es zählen nur Entladungen. Laden und Entladen ergeben wegen der Verluste verschiedene
Kapazitäten, deshalb bleibt ``capacity_estimate`` (beide Richtungen) davon getrennt.

Pure Python (no Home Assistant imports) so it can be unit-tested.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import isfinite
from typing import Any

FULL = "full"
PARTIAL = "partial"
LIVE = "live"
STATISTICS = "statistics"

FULL_START_SOC = 98.0
MIN_DEPTH_PCT = 60.0
EMPTY_SOC = 0.5
# Zwischenladung, bis zu der eine Messung gilt.
MIN_CHARGE_KWH = 0.05
CHARGE_SHARE = 0.01
# Entladeende: 0 % und so lange kaum noch Leistung.
IDLE_W = 50.0
IDLE_TIME = timedelta(minutes=10)
# Mehr Punkte in einem Takt schafft kein Akku, das ist ein Sensor-Aussetzer.
MAX_TICK_DROP = 10.0
# Zähler und Leistungsmessung dürfen so weit auseinander liegen.
COUNTER_TOLERANCE = 0.02
# Rückblick: so weit darf eine Stunde vom Ladestand abweichen, gemessen an der ganzen Entladung.
HOUR_TOLERANCE = 0.08
VERDICT_SAMPLES = 3
MIN_TOLERANCE = 0.03
DEFAULT_WARRANTY_PCT = 80.0
_PLAUSIBLE_KWH = (1.0, 500.0)
_HOUR = timedelta(hours=1)


def charge_allowance(discharged_kwh: float) -> float:
    return max(MIN_CHARGE_KWH, CHARGE_SHARE * discharged_kwh)


def _measurement(
    *, start: datetime, end: datetime, start_soc: float, end_soc: float, energy: float,
    charged: float, kind: str, source: str, discharged: float, counter: float | None = None,
) -> dict[str, Any] | None:
    """Messung als JSON-taugliches Dict, ``None`` wenn sie nicht trägt."""
    depth = start_soc - end_soc
    hours = (end - start).total_seconds() / 3600.0
    if depth < MIN_DEPTH_PCT or hours <= 0:
        return None
    capacity = energy / depth * 100.0
    if not _PLAUSIBLE_KWH[0] <= capacity <= _PLAUSIBLE_KWH[1]:
        return None
    uncertain = counter is not None and abs(counter - discharged) > COUNTER_TOLERANCE * discharged
    return {
        "id": start.isoformat(timespec="seconds"),
        "start": start.isoformat(timespec="seconds"),
        "end": end.isoformat(timespec="seconds"),
        "start_soc": round(start_soc, 1),
        "end_soc": round(end_soc, 1),
        "energy_kwh": round(energy, 3),
        "capacity_kwh": round(capacity, 2),
        "charged_kwh": round(charged, 3),
        "counter_kwh": None if counter is None else round(counter, 3),
        "avg_w": round(energy / hours * 1000.0),
        "kind": kind,
        "source": source,
        "uncertain": uncertain,
        "excluded": False,
    }


class DischargeDetector:
    """Erkennt tiefe Entladungen im laufenden Betrieb."""

    def __init__(self) -> None:
        self._last: datetime | None = None
        self._last_counter: float | None = None
        self._reset(None, None)

    def _reset(self, now: datetime | None, soc: float | None) -> None:
        self._start = now
        self._start_soc = soc
        self._soc = soc
        self._discharged = 0.0
        self._charged = 0.0
        self._counter: float | None = 0.0
        # (SoC, Netto-Energie, Zeit) an der ersten und der letzten SoC-Stufe.
        self._first_edge: tuple[float, float, datetime] | None = None
        self._last_edge: tuple[float, float, datetime] | None = None
        self._best_net = 0.0
        self._best_at: datetime | None = now
        self._idle_since: datetime | None = None

    @property
    def depth(self) -> float:
        """Bisher entladene Prozentpunkte."""
        if self._start_soc is None or self._soc is None:
            return 0.0
        return max(0.0, self._start_soc - self._soc)

    def update(
        self, now: datetime, soc: float | None, battery_w: float | None,
        *, max_gap: timedelta, capacity_kwh: float = 0.0, counter_kwh: float | None = None,
    ) -> dict[str, Any] | None:
        """Einen Takt einrechnen (``battery_w`` positiv = Laden). Gibt eine fertige Messung zurück."""
        last, self._last = self._last, now
        last_counter, self._last_counter = self._last_counter, counter_kwh
        if soc is None or battery_w is None or not isfinite(soc) or not isfinite(battery_w):
            self._reset(None, None)
            return None
        if last is None or self._start is None or self._soc is None or self._start_soc is None:
            self._reset(now, soc)
            return None
        gap = now - last
        if gap <= timedelta(0) or gap > max_gap or abs(soc - self._soc) > MAX_TICK_DROP:
            self._reset(now, soc)
            return None

        energy = battery_w / 1000.0 * gap.total_seconds() / 3600.0
        self._charged += max(0.0, energy)
        self._discharged += max(0.0, -energy)
        if counter_kwh is None or last_counter is None or self._counter is None:
            self._counter = None
        else:
            # Der Tageszähler springt um Mitternacht auf 0.
            step = counter_kwh - last_counter
            self._counter += step if step >= 0 else counter_kwh
        net = self._discharged - self._charged

        if soc > self._start_soc or (soc == self._start_soc and net <= 0):
            self._reset(now, soc)
            return None
        # Eine frühe Zwischenladung am ganzen Akku messen, entladen ist da noch wenig.
        if self._charged > charge_allowance(max(self._discharged, capacity_kwh)):
            done = self._finish(ended=False)
            self._reset(now, soc)
            return done

        if net > self._best_net:
            self._best_net, self._best_at = net, now
        if soc < self._soc and (self._last_edge is None or soc < self._last_edge[0]):
            self._last_edge = (soc, net, now)
            if self._first_edge is None:
                self._first_edge = self._last_edge
        self._soc = soc

        if soc > EMPTY_SOC or abs(battery_w) >= IDLE_W:
            self._idle_since = None
            return None
        if self._idle_since is None:
            self._idle_since = now
        if now - self._idle_since < IDLE_TIME:
            return None
        done = self._finish(ended=True)
        self._reset(now, soc)
        return done

    def _finish(self, *, ended: bool) -> dict[str, Any] | None:
        first, last = self._first_edge, self._last_edge
        if first is None or last is None or self._start is None or self._start_soc is None:
            return None
        counter = self._counter if self._counter else None
        common = {
            "charged": self._charged, "source": LIVE,
            "discharged": self._discharged, "counter": counter,
        }
        at_end = last[0] <= EMPTY_SOC
        end = self._best_at if at_end and self._best_at is not None else last[2]
        small_charge = self._charged <= charge_allowance(self._discharged)
        if ended and small_charge and self._start_soc >= FULL_START_SOC:
            return _measurement(
                start=self._start, end=end, start_soc=self._start_soc, end_soc=0.0,
                energy=self._best_net, kind=FULL, **common,
            )
        # Zwischen zwei Stufenkanten ist der Rundungsfehler der ganzen Prozente klein.
        energy = (self._best_net if at_end else last[1]) - first[1]
        return _measurement(
            start=first[2], end=end, start_soc=first[0], end_soc=last[0],
            energy=energy, kind=PARTIAL, **common,
        )


@dataclass(frozen=True)
class HourRow:
    """Eine Stunde aus der Langzeitstatistik."""

    start: datetime
    soc_min: float
    soc_max: float
    charged_kwh: float
    discharged_kwh: float


def measurements_from_hours(rows: Sequence[HourRow], capacity_kwh: float) -> list[dict[str, Any]]:
    """Frühere Entladungen aus Stundenwerten. Genauer als ganze Stunden geht es dabei nicht."""
    found: list[dict[str, Any]] = []
    run: list[HourRow] = []

    def close(following: HourRow | None) -> None:
        if not run:
            return
        discharged = sum(r.discharged_kwh for r in run)
        charged = sum(r.charged_kwh for r in run)
        low = run[-1].soc_min
        if charged > charge_allowance(discharged):
            return
        if following is not None and following.start - run[-1].start == _HOUR:
            # Steigt der Ladestand ohne passende Ladung, war der Tiefpunkt ein Aussetzer.
            jump = following.soc_max - low
            size = max(capacity_kwh, _PLAUSIBLE_KWH[0])
            explained = (following.charged_kwh + run[-1].charged_kwh) / size * 100.0
            if jump > MAX_TICK_DROP and explained < jump / 2:
                return
        empty = low <= EMPTY_SOC
        # Bucht der Zähler verspätet oder setzt der Ladestand aus, passt eine Stunde nicht zum Rest.
        energy = discharged - charged
        per_point = energy / max(run[0].soc_max - low, 1.0)
        if any(
            abs(r.discharged_kwh - r.charged_kwh - (r.soc_max - r.soc_min) * per_point)
            > HOUR_TOLERANCE * energy
            for r in run
        ):
            return
        full = empty and run[0].soc_max >= FULL_START_SOC
        item = _measurement(
            start=run[0].start, end=run[-1].start + _HOUR, start_soc=run[0].soc_max,
            end_soc=0.0 if empty else low, energy=energy, charged=charged,
            discharged=discharged, kind=FULL if full else PARTIAL, source=STATISTICS,
        )
        if item is not None:
            found.append(item)

    for row in sorted(rows, key=lambda r: r.start):
        if run:
            prev = run[-1]
            charged = sum(r.charged_kwh for r in run) + row.charged_kwh
            discharged = sum(r.discharged_kwh for r in run) + row.discharged_kwh
            was_empty = prev.soc_min <= EMPTY_SOC
            # Nach 0 % noch eine ruhige Stunde mitnehmen: der Zähler hinkt etwas nach.
            closing_hour = was_empty and prev.soc_max > EMPTY_SOC and row.soc_max <= EMPTY_SOC
            if (
                row.start - prev.start != _HOUR
                or row.soc_max > prev.soc_min + 1.0
                # Erhaltungsladung zu Beginn erst am Ende gegen die ganze Entladung halten.
                or charged > max(charge_allowance(discharged), CHARGE_SHARE * capacity_kwh)
                or (was_empty and not closing_hour)
            ):
                close(row)
                run = []
            elif row.soc_max >= run[0].soc_max:
                run = []
        run.append(row)
    close(None)
    return found


def merge_measurements(
    known: Sequence[dict[str, Any]], new: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Neue Messungen ergänzen. Bei Überschneidung gewinnt live vor Stundenwerten, sonst die bekannte."""
    out = list(known)
    for item in new:
        start, end = _time(item["start"]), _time(item["end"])
        same = [k for k in out if end > _time(k["start"]) and start < _time(k["end"])]
        if item["source"] == LIVE and all(k.get("source") == STATISTICS for k in same):
            out = [k for k in out if k not in same]
        elif same:
            continue
        out.append(item)
    return sorted(out, key=lambda m: _time(m["start"]))


def replace_history(
    known: Sequence[dict[str, Any]], found: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Ergebnis eines neuen Rückblicks übernehmen.

    Stundenwerte aus dem durchsuchten Zeitraum werden ersetzt. Ältere bleiben, falls die
    Statistik sie nicht mehr enthält, ebenso Live-Messungen und der Ausschluss durch den Nutzer.
    """
    if not found:
        return list(known)
    since = min(_time(m["start"]) for m in found)
    excluded = {m["id"] for m in known if m.get("excluded")}
    keep = [m for m in known if m.get("source") != STATISTICS or _time(m["start"]) < since]
    return merge_measurements(keep, [{**m, "excluded": m["id"] in excluded} for m in found])


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def valid_measurements(raw: Any) -> list[dict[str, Any]]:
    """Gespeicherte Messungen, ohne unlesbare Einträge."""
    out = []
    for item in raw if isinstance(raw, list) else []:
        try:
            start, end = _time(item["start"]), _time(item["end"])
            usable = start.tzinfo is not None and end.tzinfo is not None
            if usable and isfinite(float(item["capacity_kwh"])) and item["kind"] in (FULL, PARTIAL):
                out.append({**item, "id": str(item["id"])})
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda m: _time(m["start"]))


def assess(
    measurements: Sequence[dict[str, Any]], rated_kwh: float | None, warranty_pct: float
) -> dict[str, Any]:
    """Mittelwert der letzten Vollmessungen und Abstand zur Garantiegrenze.

    ``state``: ``no_rating``, ``collecting``, ``above``, ``borderline`` oder ``below``.
    """
    usable = [m for m in measurements if not m.get("excluded")]
    full = [
        float(m["capacity_kwh"]) for m in usable
        if m["kind"] == FULL and m.get("source") == LIVE and not m.get("uncertain")
    ][-VERDICT_SAMPLES:]
    shown = full or [float(m["capacity_kwh"]) for m in usable][-VERDICT_SAMPLES:]
    mean = sum(shown) / len(shown) if shown else None
    out: dict[str, Any] = {
        "state": "no_rating", "missing": max(0, VERDICT_SAMPLES - len(full)),
        "samples": len(shown), "from_full": bool(full),
        "capacity_kwh": None if mean is None else round(mean, 2),
        "percent": None, "limit_kwh": None, "tolerance_kwh": None,
    }
    if not rated_kwh:
        return out
    limit = rated_kwh * warranty_pct / 100.0
    out["limit_kwh"] = round(limit, 2)
    if mean is not None:
        out["percent"] = round(mean / rated_kwh * 100.0, 1)
        # Streuen die eigenen Messungen stärker als angenommen, gilt die größere Zahl.
        tolerance = max(MIN_TOLERANCE, (max(shown) - min(shown)) / mean) * limit
        out["tolerance_kwh"] = round(tolerance, 2)
    if mean is None or len(full) < VERDICT_SAMPLES:
        out["state"] = "collecting"
    elif abs(mean - limit) < tolerance:
        out["state"] = "borderline"
    else:
        out["state"] = "above" if mean > limit else "below"
    return out


def clean_settings(raw: Any) -> dict[str, Any]:
    """Angaben zur Garantie. Unbrauchbare Werte fallen auf die Vorgabe zurück."""
    data = raw if isinstance(raw, dict) else {}

    def number(key: str, low: float, high: float) -> float | None:
        try:
            value = float(data[key])
        except (KeyError, TypeError, ValueError):
            return None
        return value if low <= value <= high else None

    until = data.get("warranty_until")
    try:
        until = date.fromisoformat(until).isoformat() if until else None
    except (TypeError, ValueError):
        until = None
    return {
        "rated_kwh": number("rated_kwh", *_PLAUSIBLE_KWH),
        "warranty_pct": number("warranty_pct", 1.0, 100.0) or DEFAULT_WARRANTY_PCT,
        "warranty_until": until,
    }


def hour_rows(
    soc: Sequence[dict[str, Any]], charged: Sequence[dict[str, Any]],
    discharged: Sequence[dict[str, Any]], to_utc: Callable[[Any], datetime | None],
) -> list[HourRow]:
    """Statistikzeilen zusammenführen. Stunden mit fehlenden Werten fallen weg."""

    def changes(rows: Sequence[dict[str, Any]]) -> dict[datetime, float]:
        return {
            hour: max(0.0, float(row["change"])) for row in rows
            if row.get("change") is not None and (hour := to_utc(row.get("start"))) is not None
        }

    plus, minus = changes(charged), changes(discharged)
    out = []
    for row in soc:
        hour = to_utc(row.get("start"))
        low, high = row.get("min"), row.get("max")
        if hour in plus and hour in minus and low is not None and high is not None:
            out.append(HourRow(hour, float(low), float(high), plus[hour], minus[hour]))
    return out
