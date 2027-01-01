"""Ladevorgang, Stromherkunft und Modus der Wallbox (reine Anzeige, ohne Home Assistant).

Alles hier gilt für jede Wallbox gleich: Grundlage sind Leistung, Stecker und der
Maestro-Energiezähler. Die Regelung liest davon nichts.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

CHARGING_W = 100.0
# Größte Lücke zwischen zwei Takten, über die die Leistung noch hochgerechnet wird.
MAX_GAP_S = 300.0
# Mehr kann eine Wallbox nicht laden; größere Sprünge kommen vom Zähler.
_MAX_KW = 25.0
_METER_STEP_KWH = 0.5

_MODES = {
    "solar": ("pv_charging", "pv", "solar", "sun"),
    "solar_grid": ("minpv", "min_pv"),
    "now": ("instant_charging", "now", "sofortladen", "sofort"),
    "eco": ("eco_charging", "eco"),
    "target": ("scheduled_charging", "target_charging", "zielladen"),
    "time": ("time_charging", "zeitladen"),
    "standby": ("standby",),
    "off": ("stop", "off"),
}
_MODE_BY_RAW = {raw: mode for mode, raws in _MODES.items() for raw in raws}


def split_sources(
    wallbox_w: float, pv_w: float, house_w: float, battery_w: float, grid_w: float
) -> dict[str, float]:
    """Ladeleistung auf Sonne, Akku und Netz verteilen.

    Vorzeichen wie in ``MaestroState``: Akku positiv = lädt, Netz positiv = Einspeisung.
    Sonne versorgt zuerst Haus und Akkuladung, der Rest geht ins Auto, genau wie beim
    Überschuss der Regelung. Dem Auto wird nie mehr Netzstrom zugerechnet, als am
    Hausanschluss ankommt; Messversatz zwischen den Sensoren landet bei der Sonne.
    """
    wallbox = max(0.0, wallbox_w)
    sun = min(wallbox, max(0.0, pv_w - house_w - max(0.0, battery_w)))
    spare_discharge = max(0.0, max(0.0, -battery_w) - max(0.0, house_w - pv_w))
    battery = min(wallbox - sun, spare_discharge)
    grid = min(wallbox - sun - battery, max(0.0, -grid_w))
    return {"sun": wallbox - battery - grid, "battery": battery, "grid": grid}


def normalize_mode(raw: str | None, *, sun_mode: bool = False) -> dict[str, str] | None:
    """Modus der Wallbox vereinheitlichen; Unbekanntes bleibt als Klartext erhalten."""
    if raw is None or raw.strip().lower() in ("", "unknown", "unavailable"):
        return None
    if sun_mode:
        # E3DC kennt nur Sonnenmodus an oder aus.
        return {"id": "solar" if raw == "on" else "mixed", "raw": raw}
    key = raw.strip().lower().replace(" ", "_").replace("-", "_")
    return {"id": _MODE_BY_RAW.get(key, "other"), "raw": raw}


def _seconds(start: str, now: datetime) -> float:
    try:
        return max(0.0, (now - datetime.fromisoformat(start)).total_seconds())
    except (TypeError, ValueError):
        return 0.0


def tick_session(
    session: dict[str, Any] | None,
    now: datetime,
    *,
    plugged: bool | None,
    was_plugged: bool | None,
    meter_kwh: float,
    wallbox_w: float,
    sources: dict[str, float],
) -> dict[str, Any] | None:
    """Ladevorgang fortschreiben: vom Anstecken bis zum Abstecken.

    Die kWh kommen aus dem Zähler (``meter_kwh`` = Zuwachs in diesem Takt), die Anteile
    aus der Leistung. So stimmt die Summe auch, wenn der Zähler in Sprüngen zählt.
    Ohne Steckerstatus entsteht kein Vorgang; fällt er kurz aus, läuft der Vorgang weiter.
    """
    running = session is not None and session.get("end") is None
    if plugged and not running:
        return {
            "start": now.isoformat(timespec="seconds"),
            # Nur wenn das Anstecken beobachtet wurde, ist es wirklich der Beginn.
            "start_known": was_plugged is False,
            "end": None,
            "kwh": 0.0,
            "charging_s": 0.0,
            "sun": 0.0,
            "battery": 0.0,
            "grid": 0.0,
            "last": now.isoformat(timespec="seconds"),
        }
    if not running or session is None:
        return session

    out = dict(session)
    gap = _seconds(session["last"], now)
    if 0 < meter_kwh <= _MAX_KW * gap / 3600 + _METER_STEP_KWH:
        out["kwh"] += meter_kwh
    if wallbox_w > CHARGING_W and gap <= MAX_GAP_S:
        out["charging_s"] += gap
        for name in ("sun", "battery", "grid"):
            out[name] += sources[name] / 1000 * gap / 3600
    out["last"] = now.isoformat(timespec="seconds")
    if plugged is False:
        out["end"] = out["last"]
    return out


def valid_session(data: Any) -> dict[str, Any] | None:
    """Gespeicherten Vorgang prüfen; Unvollständiges verwerfen."""
    if not isinstance(data, dict):
        return None
    try:
        for key in ("start", "last"):
            if datetime.fromisoformat(data[key]).tzinfo is None:
                return None
        end = data["end"]
        if end is not None:
            datetime.fromisoformat(end)
        return {
            "start": data["start"],
            "start_known": bool(data["start_known"]),
            "end": end,
            **{k: max(0.0, float(data[k])) for k in ("kwh", "charging_s", "sun", "battery", "grid")},
            "last": data["last"],
        }
    except (KeyError, TypeError, ValueError):
        return None


def session_attrs(session: dict[str, Any] | None) -> dict[str, Any] | None:
    """Ladevorgang fürs Panel; die Anteile sind auf die Zähler-kWh umgerechnet."""
    if session is None:
        return None
    out: dict[str, Any] = {
        "start": session["start"],
        "start_known": session["start_known"],
        "end": session["end"],
        "kwh": round(session["kwh"], 2),
        "charging_min": round(session["charging_s"] / 60),
    }
    total = session["sun"] + session["battery"] + session["grid"]
    if total > 0:
        for name in ("sun", "battery", "grid"):
            out[f"{name}_kwh"] = round(session["kwh"] * session[name] / total, 2)
    return out
