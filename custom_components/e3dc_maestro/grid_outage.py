"""Netzausfall: Notstrom-Status des E3DC lesen und per Push melden."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)

NOTIFY_DOMAIN = "notify"
MAX_NOTIFY_TARGETS = 10
# Name eines notify-Dienstes ohne Domain, z. B. "mobile_app_pixel_8".
NOTIFY_TARGET = re.compile(r"^[a-z0-9_]+$")
_TRUE = frozenset({"on", "true", "1"})
_FALSE = frozenset({"off", "false", "0"})


def clean_notify_targets(value: Any) -> list[str]:
    """Dienstnamen aus den Optionen: nur gültige, ohne Doppelte, begrenzt."""
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, str) and NOTIFY_TARGET.match(item) and item not in out:
            out.append(item)
    return out[:MAX_NOTIFY_TARGETS]


def emergency_power_active(hass: HomeAssistant) -> bool | None:
    """True, wenn das E3DC Notstrom meldet. None, wenn der Wert fehlt oder unbekannt ist."""
    from .panel import _rscp_plant  # lazy: panel importiert den Koordinator-Stack

    try:
        plant = _rscp_plant(hass, er.async_get(hass))
    except Exception as err:  # noqa: BLE001 — Registry optional, Regelung darf nie daran scheitern
        _LOGGER.debug("Notstrom-Entität nicht auflösbar: %s", err)
        return None
    entity_id = (plant.get("entities") or {}).get("emergencyPower")
    state = hass.states.get(entity_id) if entity_id else None
    if state is None:
        return None
    value = str(state.state).lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    return None


def outage_since(previous: datetime | None, outage: bool, now: datetime) -> datetime | None:
    """Beginn des laufenden Netzausfalls; None, solange das Netz da ist."""
    if not outage:
        return None
    return previous if previous is not None else now


def outage_loads_blocked(
    since: datetime | None, now: datetime, *, allowed: bool, delay_min: float
) -> bool:
    """True, solange Wallbox und Wärmepumpe im Notstrom aus bleiben müssen."""
    if since is None:
        return False
    if not allowed:
        return True
    return now - since < timedelta(minutes=max(0.0, float(delay_min)))


def outage_message(active: bool, soc: float | None) -> tuple[str, str]:
    """Titel und Text der Push-Nachricht."""
    level = f" Akku {soc:.0f} %." if soc is not None else ""
    if active:
        return (
            "Netzausfall",
            f"Das E3DC läuft im Notstrom.{level} Große Verbraucher wie die Heizung jetzt möglichst abschalten.",
        )
    return "Netz wieder da", f"Das E3DC ist zurück im Netzbetrieb.{level}"


async def async_send_outage_push(
    hass: HomeAssistant, targets: list[str], active: bool, soc: float | None
) -> None:
    """Push an jedes gewählte Gerät. Ein Fehler bei einem Gerät stoppt die anderen nicht."""
    title, message = outage_message(active, soc)
    data: dict[str, Any] = {"tag": "e3dc_maestro_grid_outage"}
    if active:
        # Sofort zustellen: iOS als zeitkritisch, Android mit hoher Priorität.
        data.update({"ttl": 0, "priority": "high", "push": {"interruption-level": "time-sensitive"}})
    for target in targets:
        if not hass.services.has_service(NOTIFY_DOMAIN, target):
            _LOGGER.warning("Netzausfall-Push: notify.%s existiert nicht mehr", target)
            continue
        try:
            await hass.services.async_call(
                NOTIFY_DOMAIN, target, {"title": title, "message": message, "data": data}, blocking=True
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Netzausfall-Push über notify.%s fehlgeschlagen: %s", target, err)
