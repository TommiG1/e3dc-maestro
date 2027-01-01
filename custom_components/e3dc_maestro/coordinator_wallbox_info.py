"""Ladevorgang, Stromherkunft und Wallbox-Modus mitschreiben (coordinator mixin, nur Anzeige)."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_EVCC_MODE_ENTITY,
    CONF_WALLBOX_PLUG_ENTITY,
    CONF_WALLBOX_POWER_SENSOR,
    CONF_WALLBOX_TYPE,
    DOMAIN,
    E3DC_RSCP_DOMAIN,
    WALLBOX_TYPE_E3DC,
)
from .coordinator_act import parse_plug_state
from .wallbox_session import (
    CHARGING_W,
    normalize_mode,
    session_attrs,
    split_sources,
    tick_session,
    valid_session,
)

_LOGGER = logging.getLogger(__name__)
_SAVE_DELAY_S = 5 * 60
_ENTITY_CACHE = timedelta(minutes=5)
_OPENWB_POWER_RE = re.compile(r"^sensor\.(openwb_chargepoint_\d+)_ladeleistung$")


class CoordinatorWallboxInfoMixin:
    def _init_wallbox_info(self, hass: Any, entry_id: str) -> None:
        self._wb_session_store: Store = Store(hass, version=1, key=f"{DOMAIN}.wallbox_session.{entry_id}")
        self._wb_session: dict[str, Any] | None = None
        self._wb_session_loaded = False
        self._wb_session_scheduled = False
        self._wb_session_plugged: bool | None = None
        self._wb_sources: dict[str, float] | None = None
        self._wb_mode: dict[str, str] | None = None
        self._wb_e3dc: dict[str, str] = {}
        self._wb_e3dc_read: datetime | None = None

    async def _async_load_wallbox_session(self) -> None:
        if self._wb_session_loaded:
            return
        try:
            self._wb_session = valid_session(await self._wb_session_store.async_load())
        except Exception as err:  # noqa: BLE001
            # Nicht als geladen markieren, sonst überschreibt das nächste Speichern den Stand.
            _LOGGER.warning("Ladevorgang: Laden fehlgeschlagen: %s", err)
            return
        self._wb_session_loaded = True

    def _wallbox_session_data(self) -> dict[str, Any] | None:
        self._wb_session_scheduled = False
        return self._wb_session

    async def _async_save_wallbox_session(self) -> None:
        """Sofort speichern, beim Entladen der Integration."""
        if not self._wb_session_loaded or not self._wb_session_scheduled:
            return
        try:
            await self._wb_session_store.async_save(self._wallbox_session_data())
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Ladevorgang: Speichern fehlgeschlagen: %s", err)

    def _e3dc_info_entities(self) -> dict[str, str]:
        """Stecker und Sonnenmodus der E3DC-Wallbox, auch wenn Maestro sie nicht regelt."""
        now = dt_util.utcnow()
        if self._wb_e3dc_read is not None and now - self._wb_e3dc_read < _ENTITY_CACHE:
            return self._wb_e3dc
        self._wb_e3dc_read = now
        by_device: dict[str, dict[str, str]] = {}
        for ent in er.async_get(self.hass).entities.values():
            if ent.platform != E3DC_RSCP_DOMAIN or ent.disabled_by is not None or not ent.device_id:
                continue
            key = ent.translation_key or ""
            if key in ("wallbox-plug", "wallbox-sun-mode"):
                by_device.setdefault(ent.device_id, {})[key] = ent.entity_id
        plugs = [by_device[d] for d in sorted(by_device) if "wallbox-plug" in by_device[d]]
        self._wb_e3dc = plugs[0] if plugs else {}
        return self._wb_e3dc

    def _state_of(self, entity_id: str | None) -> str | None:
        st = self.hass.states.get(entity_id) if entity_id else None
        return st.state if st is not None else None

    def _wallbox_info_readings(self, opts: Any) -> tuple[bool | None, dict[str, str] | None]:
        """(angesteckt, Modus) aus openWB, E3DC oder den eingetragenen Sensoren."""
        openwb = _OPENWB_POWER_RE.match(opts.get(CONF_WALLBOX_POWER_SENSOR) or "")
        e3dc: dict[str, str] = {}
        if openwb is None and opts.get(CONF_WALLBOX_TYPE, WALLBOX_TYPE_E3DC) == WALLBOX_TYPE_E3DC:
            e3dc = self._e3dc_info_entities()

        plug = opts.get(CONF_WALLBOX_PLUG_ENTITY) or (
            f"binary_sensor.{openwb[1]}_ladekabel" if openwb else e3dc.get("wallbox-plug")
        )
        mode = None
        if openwb:
            mode = normalize_mode(self._state_of(f"sensor.{openwb[1]}_lademodus")) or normalize_mode(
                self._state_of(f"select.{openwb[1]}_lademodus")
            )
        elif "wallbox-sun-mode" in e3dc:
            mode = normalize_mode(self._state_of(e3dc["wallbox-sun-mode"]), sun_mode=True)
        return (
            parse_plug_state(self._state_of(plug)),
            mode or normalize_mode(self._state_of(opts.get(CONF_EVCC_MODE_ENTITY))),
        )

    def _tick_wallbox_info(self, opts: Any, state: Any, wallbox_w: float, meter_kwh: float) -> None:
        """Einmal je Takt. Ein Fehler hier darf die Regelung nicht anhalten."""
        if not self._wb_session_loaded or not opts.get(CONF_WALLBOX_POWER_SENSOR):
            self._wb_sources = self._wb_mode = None
            return
        try:
            plugged, self._wb_mode = self._wallbox_info_readings(opts)
            pv = state.pv_power_instant if state.pv_power_instant is not None else state.pv_power
            house = state.house_power_instant if state.house_power_instant is not None else state.house_power
            split = split_sources(wallbox_w, pv, house, state.battery_power, state.grid_power)
            self._wb_sources = split if wallbox_w > CHARGING_W else None
            before = self._wb_session
            self._wb_session = tick_session(
                before, dt_util.now(), plugged=plugged, was_plugged=self._wb_session_plugged,
                meter_kwh=meter_kwh, wallbox_w=wallbox_w, sources=split,
            )
            if plugged is not None:
                self._wb_session_plugged = plugged
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Ladevorgang: Takt verworfen: %s", err)
            return
        # Nur einmal planen, jeder weitere Aufruf schöbe das Speichern hinaus. Beim
        # Herunterfahren von Home Assistant wird ein geplantes Speichern nachgeholt.
        if self._wb_session is not before and not self._wb_session_scheduled:
            self._wb_session_scheduled = True
            self._wb_session_store.async_delay_save(self._wallbox_session_data, _SAVE_DELAY_S)

    def wallbox_info_attrs(self) -> dict[str, Any]:
        """Zusatzangaben für den Wallbox-Tab."""
        return {
            "session": session_attrs(self._wb_session),
            "sources": {k: round(v) for k, v in self._wb_sources.items()} if self._wb_sources else None,
            "external_mode": self._wb_mode,
        }
