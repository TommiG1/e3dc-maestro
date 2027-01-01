"""Entscheidungsprotokoll füllen und speichern (coordinator mixin)."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .decision_log import (
    MAX_ENTRIES,
    MAX_SETTINGS,
    decision_entry,
    history_item,
    is_new,
    merged_history,
    prune,
    setting_changes,
    settings_snapshot,
)

_LOGGER = logging.getLogger(__name__)
_SAVE_DELAY_S = 15 * 60


class CoordinatorDecisionLogMixin:
    def _init_decision_log(self, hass: Any, entry_id: str) -> None:
        self._decision_store: Store = Store(hass, version=1, key=f"{DOMAIN}.decisions.{entry_id}")
        self._decision_log: list[dict[str, Any]] = []
        self._setting_log: list[dict[str, Any]] = []
        self._decision_settings: dict[str, Any] | None = None
        self._decision_options: Any = None
        self._decision_loaded: bool = False
        self._decision_dirty: bool = False
        self._decision_scheduled: bool = False

    async def _async_load_decision_log(self) -> None:
        if self._decision_loaded:
            return
        try:
            data = await self._decision_store.async_load()
        except Exception as err:  # noqa: BLE001
            # Nicht als geladen markieren: ein Speichern würde sonst alles überschreiben.
            _LOGGER.warning("Entscheidungsprotokoll: Laden fehlgeschlagen: %s", err)
            return
        self._decision_loaded = True
        if not isinstance(data, dict):
            return
        now = dt_util.now()
        entries, settings = data.get("entries"), data.get("settings")
        self._decision_log = prune(entries, now, MAX_ENTRIES) if isinstance(entries, list) else []
        self._setting_log = prune(settings, now, MAX_SETTINGS) if isinstance(settings, list) else []
        if isinstance(data.get("snapshot"), dict):
            self._decision_settings = data["snapshot"]
        # Der Verlauf im Panel beginnt nach einem Neustart nicht mehr leer.
        if not self._action_history:
            newest = reversed(self._decision_log[-(self._action_history.maxlen or 40):])
            self._action_history.extend(history_item(e) for e in newest)

    def _decision_data(self) -> dict[str, Any]:
        """Aktueller Stand. Home Assistant ruft das erst beim Schreiben auf."""
        self._decision_scheduled = False
        self._decision_dirty = False
        return {
            "entries": self._decision_log,
            "settings": self._setting_log,
            "snapshot": self._decision_settings,
        }

    async def _async_save_decision_log(self) -> None:
        """Sofort speichern, beim Entladen der Integration."""
        if not self._decision_loaded or not self._decision_dirty:
            return
        try:
            await self._decision_store.async_save(self._decision_data())
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Entscheidungsprotokoll: Speichern fehlgeschlagen: %s", err)

    async def _async_tick_decision_log(
        self, now: datetime, decision: Any, state: Any, price: float | None
    ) -> None:
        """Wechsel merken. Ein Fehler hier darf die Regelung nicht anhalten."""
        if not self._decision_loaded:
            return
        try:
            self._note_settings(now)
            entry = decision_entry(
                decision, state, now, price=price,
                sent_charge_w=self._last_sent_charge_limit,
                sent_discharge_w=self._last_sent_discharge_limit,
                max_charge_w=self._params.max_charge_power,
                max_discharge_w=self._discharge_ceiling_w(),
            )
            if is_new(self._decision_log[-1] if self._decision_log else None, entry):
                self._decision_log = prune([*self._decision_log, entry], now, MAX_ENTRIES)
                self._decision_dirty = True
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Entscheidungsprotokoll: Eintrag verworfen: %s", err)
            return
        # Beim Neustart von Home Assistant wird die Integration nicht entladen. Ein geplantes
        # Speichern holt Home Assistant dann beim Herunterfahren nach. Nur einmal planen, denn
        # jeder weitere Aufruf würde es hinausschieben.
        if self._decision_dirty and not self._decision_scheduled:
            self._decision_scheduled = True
            self._decision_store.async_delay_save(self._decision_data, _SAVE_DELAY_S)

    def _note_settings(self, now: datetime) -> None:
        options = self.entry.options
        # Home Assistant ersetzt das Objekt bei jeder Änderung.
        if options is self._decision_options:
            return
        self._decision_options = options
        current = settings_snapshot(options)
        if self._decision_settings is not None:
            changes = setting_changes(self._decision_settings, current, now)
            if not changes:
                return
            self._setting_log = prune([*self._setting_log, *changes], now, MAX_SETTINGS)
        self._decision_settings = current
        self._decision_dirty = True

    def decision_history(self) -> list[dict[str, Any]]:
        """Verlauf für „Warum war es um HH:MM so?“, neueste zuerst."""
        return merged_history(list(self._action_history), self._decision_log)
