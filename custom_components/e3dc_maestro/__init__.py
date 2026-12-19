"""E3DC Maestro – charge orchestration for E3DC storage systems."""
from __future__ import annotations

import inspect
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN, E3DC_RSCP_DOMAIN
from .coordinator import E3DCMaestroCoordinator

_LOGGER = logging.getLogger(__name__)

# Repair shown when plant entities stay disabled_by=integration on RSCP.
# Maestro must not enable or reload another integration's registry entries
# (HACS review); tell the user which ones to turn on instead.
_RSCP_PLANT_REPAIR_ID = "rscp_plant_entities_disabled"

# Entity-ID-Migration: `sensor.py` hat den Anzeigenamen dieser Sensoren mehrfach
# umbenannt (z. B. "Aktives Lade-Limit" -> "Soll-Lade-Limit"). Home Assistant
# ändert die entity_id dabei NIE automatisch mit – nur der Anzeigename und die
# unique_id (die am `key=` hängt) folgen dem Code. Bestandsinstallationen
# bleiben also auf der alten entity_id sitzen, während Neuinstallationen die
# neue bekommen. Dashboards können immer nur eine der beiden ID referenzieren
# (siehe GitHub-Issue #3). Diese Migration zieht bestehende Installationen auf
# die ID nach, die auch eine Neuinstallation heute bekommen würde.
_ENTITY_ID_RENAMES: dict[str, str] = {
    # unique_id-Suffix (== SensorEntityDescription.key) -> Ziel-Object-ID
    "charge_power_limit": "soll_lade_limit",
    "discharge_power_limit": "soll_entlade_limit",
    "feed_in_avoided_today": "dc_abregelung_verhindert_heute",
    # Anzeigename HT* → Entladeschutz* (entity_id folgt dem Name-Slug)
    "ht_enabled": "entladeschutz",
    "ht_sat": "entladeschutz_samstag",
    "ht_sun": "entladeschutz_sonntag",
    "ht_protection_active": "entladeschutz_aktiv",
    "ht_on": "entladeschutz_beginn",
    "ht_off": "entladeschutz_ende",
    "ht_min": "entladeschutz_reserve_winter",
    "ht_sockel": "entladeschutz_sockel_aquinoktium",
}

# Object-ID-Slugs vor Dashboard-Renames (name= in alter Version) – nur diese
# werden bei jedem Setup noch auf _ENTITY_ID_RENAMES umgezogen.
_ENTITY_ID_LEGACY: dict[str, frozenset[str]] = {
    "charge_power_limit": frozenset({"aktives_lade_limit"}),
    "discharge_power_limit": frozenset({"aktives_entlade_limit"}),
    "feed_in_avoided_today": frozenset({"abregelung_verhindert_heute"}),
    "ht_enabled": frozenset({"ht_nt_schutz"}),
    "ht_sat": frozenset({"ht_samstag"}),
    "ht_sun": frozenset({"ht_sonntag"}),
    "ht_protection_active": frozenset({"ht_schutz_aktiv"}),
    "ht_on": frozenset({"hochtarif_beginn"}),
    "ht_off": frozenset({"hochtarif_ende"}),
    "ht_min": frozenset({"speicherreserve_winter"}),
    "ht_sockel": frozenset({"speicherreserve_sommer", "ht_sockel"}),
}


def _maestro_object_suffixes(key: str) -> frozenset[str]:
    """``e3dc_maestro_*``-Suffixe, die zur Integration gehören (Area-Strip)."""
    suffixes: set[str] = {f"e3dc_maestro_{key}"}
    target = _ENTITY_ID_RENAMES.get(key)
    if target is not None:
        suffixes.add(f"e3dc_maestro_{target}")
    for legacy in _ENTITY_ID_LEGACY.get(key, ()):
        suffixes.add(f"e3dc_maestro_{legacy}")
    return frozenset(suffixes)


def _entity_maestro_slug(entity_id: str) -> str | None:
    """Teil nach ``e3dc_maestro_``, oder None wenn kein Maestro-Object-ID."""
    try:
        _domain, object_id = entity_id.split(".", 1)
    except ValueError:
        return None
    prefix = "e3dc_maestro_"
    if not object_id.startswith(prefix):
        return None
    return object_id[len(prefix) :]


# Removing `entity_registry_enabled_default=False` from a description only
# affects new installations: existing ones keep `disabled_by = "integration"` in
# the registry and the entity stays gone forever. That left dashboard cards
# permanently empty (GitHub-Issue #3, "Debug-Log" and "Einspeiselimit
# gesichert"). No description carries the flag anymore, so every entity the
# integration disabled should be handed back.
#
# INVARIANT: add a key here whenever a description gets
# `entity_registry_enabled_default=False`, otherwise this migration would
# immediately re-enable it again on the next restart.
_KEYS_INTENTIONALLY_DISABLED: frozenset[str] = frozenset()


def _is_disabled_by_integration(entity_entry: Any) -> bool:
    """True when HA disabled the entity via `entity_registry_enabled_default`."""
    disabled_by = entity_entry.disabled_by
    if disabled_by is None:
        return False
    # RegistryEntryDisabler is a StrEnum; compare on the raw value so this also
    # works when the enum is unavailable (tests/stubs).
    return getattr(disabled_by, "value", disabled_by) == "integration"


def _strip_area_prefix(
    ent_reg: Any, entity_entry: Any, *, allowed_suffixes: frozenset[str] | None = None
) -> str:
    """Rename ``sensor.keller_e3dc_maestro_x`` back to ``sensor.e3dc_maestro_x``.

    Installs whose device sits in an area got an area prefix from HA, which
    breaks the hardcoded dashboard entity_ids. Skipped when the target is taken.
    """
    domain, object_id = entity_entry.entity_id.split(".", 1)
    idx = object_id.find("e3dc_maestro_")
    if idx <= 0:
        return entity_entry.entity_id
    suffix = object_id[idx:]
    if allowed_suffixes is not None and suffix not in allowed_suffixes:
        return entity_entry.entity_id
    new_entity_id = f"{domain}.{object_id[idx:]}"
    if ent_reg.async_get(new_entity_id) is not None:
        _LOGGER.warning(
            "E3DC Maestro: kann %s nicht nach %s migrieren – Ziel-entity_id "
            "ist bereits belegt",
            entity_entry.entity_id,
            new_entity_id,
        )
        return entity_entry.entity_id
    _LOGGER.info(
        "E3DC Maestro: entferne Bereichs-Präfix %s -> %s",
        entity_entry.entity_id,
        new_entity_id,
    )
    ent_reg.async_update_entity(entity_entry.entity_id, new_entity_id=new_entity_id)
    return new_entity_id


async def _async_migrate_entity_ids(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Repair registry entries that code changes alone cannot fix.

    Two things happen here, both only relevant for existing installations:
    renaming entity_ids left behind by past `name=` renames, and re-enabling
    sensors that used to ship with `entity_registry_enabled_default=False`.
    """
    ent_reg = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if entity_entry.platform != DOMAIN:
            continue
        prefix = f"{entry.entry_id}_"
        if not entity_entry.unique_id.startswith(prefix):
            continue
        key = entity_entry.unique_id[len(prefix):]

        if key not in _KEYS_INTENTIONALLY_DISABLED and _is_disabled_by_integration(
            entity_entry
        ):
            _LOGGER.info(
                "E3DC Maestro: aktiviere %s wieder – die Integration liefert "
                "diese Entity inzwischen standardmäßig aktiviert aus",
                entity_entry.entity_id,
            )
            ent_reg.async_update_entity(entity_entry.entity_id, disabled_by=None)

        allowed = _maestro_object_suffixes(key)
        current_id = _strip_area_prefix(ent_reg, entity_entry, allowed_suffixes=allowed)

        new_object_id = _ENTITY_ID_RENAMES.get(key)
        if new_object_id is None:
            continue

        slug = _entity_maestro_slug(current_id)
        if slug is None:
            continue
        legacy = _ENTITY_ID_LEGACY.get(key)
        if slug == new_object_id:
            continue
        if legacy is None or slug not in legacy:
            continue

        domain = current_id.split(".", 1)[0]
        new_entity_id = f"{domain}.e3dc_maestro_{new_object_id}"
        if current_id == new_entity_id:
            continue
        if ent_reg.async_get(new_entity_id) is not None:
            _LOGGER.warning(
                "E3DC Maestro: kann %s nicht nach %s migrieren – Ziel-entity_id "
                "ist bereits belegt",
                current_id,
                new_entity_id,
            )
            continue

        _LOGGER.info(
            "E3DC Maestro: migriere entity_id %s -> %s (Dashboard-Rename-Nachzug)",
            current_id,
            new_entity_id,
        )
        ent_reg.async_update_entity(current_id, new_entity_id=new_entity_id)


def _disabled_rscp_plant_entity_ids(hass: HomeAssistant) -> list[str]:
    """RSCP plant entities still disabled by the RSCP integration itself."""
    from .panel import _PLANT_ENABLE_KEYS

    ent_reg = er.async_get(hass)
    disabled: list[str] = []
    for rscp_entry in hass.config_entries.async_entries(E3DC_RSCP_DOMAIN):
        for entity_entry in er.async_entries_for_config_entry(
            ent_reg, rscp_entry.entry_id
        ):
            if getattr(entity_entry, "translation_key", None) not in _PLANT_ENABLE_KEYS:
                continue
            if not _is_disabled_by_integration(entity_entry):
                continue
            disabled.append(entity_entry.entity_id)
    return sorted(disabled)


@callback
def _async_sync_rscp_plant_repair(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Create or clear the repair that lists disabled RSCP plant entities."""
    disabled = _disabled_rscp_plant_entity_ids(hass)
    if not disabled:
        ir.async_delete_issue(hass, DOMAIN, _RSCP_PLANT_REPAIR_ID)
        return

    entities = "\n".join(f"- `{entity_id}`" for entity_id in disabled)
    issue_kwargs: dict[str, Any] = {
        "is_fixable": False,
        "severity": ir.IssueSeverity.WARNING,
        "translation_key": "rscp_plant_entities_disabled",
        "translation_placeholders": {"entities": entities},
    }
    # config_entry_id exists only in newer Home Assistant versions.
    params = inspect.signature(ir.async_create_issue).parameters
    if "config_entry_id" in params or any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
    ):
        issue_kwargs["config_entry_id"] = entry.entry_id
    try:
        ir.async_create_issue(hass, DOMAIN, _RSCP_PLANT_REPAIR_ID, **issue_kwargs)
    except Exception:  # noqa: BLE001 - a hint must never block setup
        _LOGGER.warning(
            "E3DC Maestro: Repair-Hinweis zu deaktivierten RSCP-Entities konnte nicht angelegt werden",
            exc_info=True,
        )
        return
    _LOGGER.info(
        "E3DC Maestro: %s RSCP-Anlagen-Entities sind noch deaktiviert – "
        "Repair unter Einstellungen → System → Reparaturen",
        len(disabled),
    )


async def _async_check_rscp_plant_entities(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Warn via repair when plant entities stay disabled; refresh on registry edits."""
    _async_sync_rscp_plant_repair(hass, entry)

    @callback
    def _on_registry_updated(event: Event) -> None:
        # Any entity_registry change can clear or introduce the disabled set.
        # The scan is cheap (few RSCP entries × plant keys).
        del event
        _async_sync_rscp_plant_repair(hass, entry)

    entry.async_on_unload(
        hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _on_registry_updated)
    )


PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.BUTTON,
]

# Maestro is configured exclusively through its Config Flow.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the integration domain (once) and register the dashboard strategy."""
    del config  # unused – config-entry only
    from .dashboard_frontend import async_setup_frontend

    await async_setup_frontend(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate config entry to the current schema version."""
    _LOGGER.debug("Migrating E3DC Maestro entry from version %s", entry.version)

    if entry.version < 2:
        # Phase B: power_factor removed – drop it from stored options
        new_options = dict(entry.options)
        new_options.pop("power_factor", None)
        hass.config_entries.async_update_entry(entry, options=new_options, version=2)
        _LOGGER.info("Migrated E3DC Maestro config entry to version 2 (power_factor removed)")

    if entry.version < 3:
        # v0.3.1: spreading_enabled wird zum Hardware-Schutz-Default.
        # Bestehende Installationen, die den Schalter nie explizit gesetzt haben
        # (oder ihn auf False stehen haben), werden auf True umgestellt, damit
        # die Auto-Lade-Bursts (0 W ↔ max_charge_power) nicht weiter Hardware
        # stressen. Wer das bewusst nicht möchte, kann den Switch im UI wieder
        # ausschalten.
        new_options = dict(entry.options)
        if not new_options.get("spreading_enabled", False):
            new_options["spreading_enabled"] = True
            _LOGGER.info(
                "E3DC Maestro v0.3.1: Spreading (Ladeverteilung) automatisch "
                "aktiviert – schützt die Hardware vor 0/max-Lade-Bursts. "
                "Kann im UI deaktiviert werden."
            )
        hass.config_entries.async_update_entry(entry, options=new_options, version=3)

    if entry.version < 4:
        # Max. Netzladung/Tag ist nur noch eine Sicherheitsgrenze (0 = keine).
        # Der alte Default von 3 kWh würde die bedarfsbasierte Netzladung
        # ausbremsen; selbst gewählte Werte bleiben.
        new_options = dict(entry.options)
        if new_options.get("max_grid_charge_kwh") == 3.0:
            new_options["max_grid_charge_kwh"] = 0.0
            _LOGGER.info(
                "E3DC Maestro: Max. Netzladung/Tag vom alten Standard 3 kWh auf "
                "0 (keine Grenze) gesetzt – der Wert ist jetzt nur noch eine "
                "Sicherheitsgrenze."
            )
        hass.config_entries.async_update_entry(entry, options=new_options, version=4)

    if entry.version < 5:
        # Wallbox-Energie: Loads-Sensor und Sizing/Energy-Dashboard-Sensor syncen.
        from .const import sync_wallbox_energy_options

        new_options = sync_wallbox_energy_options(dict(entry.options))
        hass.config_entries.async_update_entry(entry, options=new_options, version=5)
        _LOGGER.info(
            "E3DC Maestro: Wallbox-Energie-Sensor mit Sizing/Energy-Dashboard abgeglichen"
        )

    if entry.version < 6:
        # Modul 3: aus Modul 3 kopierte Tarif-Slots („Slots füllen“) werden zu
        # Live-Slots. Nur bei exakter Kopie, verhaltensgleich (alle Quartale).
        from .modul3 import TARIFF_SLOTS_BACKUP_KEY, migrate_copied_modul3_slots

        migrated = migrate_copied_modul3_slots(entry.options)
        new_options = migrated if migrated is not None else dict(entry.options)
        removed = (
            len(migrated[TARIFF_SLOTS_BACKUP_KEY]) - len(migrated["tariff_slots"])
            if migrated is not None
            else 0
        )
        hass.config_entries.async_update_entry(entry, options=new_options, version=6)
        if removed:
            _LOGGER.info(
                "E3DC Maestro: %d aus Modul 3 kopierte Tarif-Slots durch Live-Slots "
                "ersetzt (Sicherung unter %s)",
                removed,
                TARIFF_SLOTS_BACKUP_KEY,
            )

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up E3DC Maestro from a config entry."""
    # Verify that e3dc_rscp is configured
    rscp_entries = hass.config_entries.async_entries(E3DC_RSCP_DOMAIN)
    if not rscp_entries:
        raise ConfigEntryNotReady(
            f"E3DC Maestro requires the '{E3DC_RSCP_DOMAIN}' integration to be "
            "configured first. Please add the E3DC RSCP integration and restart."
        )
    # e3dc_rscp ist bewusst keine Manifest-Abhängigkeit: sonst startet
    # async_setup erst nach dem RSCP-Verbindungsaufbau, und Browser, die in
    # der Zwischenzeit laden, bekommen für das Strategy-JS ein 404 (Lovelace-
    # Timeout bis zum nächsten vollständigen Reload). Hier also selbst warten.
    loaded = [
        await hass.config_entries.async_wait_component(rscp_entry)
        for rscp_entry in rscp_entries
    ]
    if not any(loaded):
        raise ConfigEntryNotReady(f"'{E3DC_RSCP_DOMAIN}' is not loaded yet")

    # Ensure strategy is available even if async_setup was skipped (edge cases).
    from .dashboard_frontend import async_setup_frontend

    await async_setup_frontend(hass)
    await _async_migrate_entity_ids(hass, entry)
    await _async_check_rscp_plant_entities(hass, entry)

    # Persist RSCP day/additional sensors when options left them blank (runtime
    # fallback works, but the cockpit then looks unfinished).
    from .config_flow import seed_missing_rscp_source_options

    seeded = seed_missing_rscp_source_options(hass, dict(entry.options))
    if seeded is not None:
        hass.config_entries.async_update_entry(entry, options=seeded)
        _LOGGER.info("E3DC Maestro: fehlende Quell-Sensoren aus RSCP ergänzt")

    coordinator = E3DCMaestroCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    from .assist import async_setup_assist
    from .panel import async_register_panel

    await async_setup_assist(hass, entry)
    await async_register_panel(hass)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update – reload so entities pick up new settings.

    Skipped when the change came from a live entity toggle (coordinator sets
    ``skip_reload`` around ``async_update_entry`` calls for that).
    """
    from .coordinator import E3DCMaestroCoordinator
    coordinator: E3DCMaestroCoordinator | None = (
        hass.data.get(DOMAIN, {}).get(entry.entry_id)
    )
    if coordinator is not None and coordinator.skip_reload:
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload E3DC Maestro config entry."""
    coordinator: E3DCMaestroCoordinator = hass.data[DOMAIN][entry.entry_id]
    await coordinator.async_shutdown()

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
        if not hass.data[DOMAIN]:
            from .assist import async_unload_assist
            from .panel import async_unregister_panel

            await async_unload_assist(hass)
            async_unregister_panel(hass)

    return unload_ok
