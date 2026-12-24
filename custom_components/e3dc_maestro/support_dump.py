"""Build a redacted support dump for GitHub issues / panel download."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant

from .const import CONF_PRICE_SENSOR, DOMAIN, VERSION
from .control_engine import wallbox_status


def redact_options(options: dict[str, Any]) -> dict[str, Any]:
    """Copy options and scrub tokens, passwords and service payloads."""
    redacted = dict(options)
    for key in list(redacted):
        lowered = key.lower()
        if "service" in lowered or lowered.endswith("_token") or "password" in lowered:
            redacted[key] = "**REDACTED**"
    return redacted


def price_plan_dump(snapshot: Any | None, pv_sources: dict[str, Any] | None) -> dict[str, Any] | None:
    """Preisplan für den Support-Dump: Eckwerte, PV-Quellen und alle Planzeilen."""
    if snapshot is None:
        return None

    def _iso(value: Any) -> str | None:
        return value.isoformat() if value is not None else None

    return {
        "status": snapshot.status,
        "message": snapshot.message,
        "computed_at": _iso(snapshot.computed_at),
        "known_until": _iso(snapshot.known_until),
        "provider_until": _iso(snapshot.provider_until),
        "floor_pct": snapshot.floor_pct,
        "ceiling_pct": snapshot.ceiling_pct,
        "efficiency": snapshot.efficiency,
        "min_spread": snapshot.min_spread,
        "wear_eur_per_kwh": snapshot.wear_eur_per_kwh,
        "safety_factor": snapshot.safety_factor,
        "terminal_need_kwh": snapshot.terminal_need_kwh,
        "terminal_price": snapshot.terminal_price,
        # Welche PV-Profile der Plan lesen konnte (False = historische Kurve).
        "pv_profile_found": pv_sources,
        "diagnostics": dict(getattr(snapshot, "diagnostics", None) or {}),
        "rows": list(snapshot.rows),
    }


def price_sensor_dump(hass: HomeAssistant, coordinator: Any, options: dict[str, Any]) -> dict[str, Any]:
    """Preis-Sensor: Rohwert, Einheit und welchen Preis Akku und Wallbox sehen."""
    entity_id = options.get(CONF_PRICE_SENSOR)
    st = hass.states.get(entity_id) if entity_id else None
    state = (getattr(coordinator, "data", None) or {}).get("state")
    return {
        "entity_id": entity_id,
        "state": st.state if st else None,
        "unit": st.attributes.get("unit_of_measurement") if st else None,
        "last_changed": st.last_changed.isoformat() if st else None,
        "price_battery": getattr(coordinator, "current_price", None),
        "price_wallbox": getattr(state, "wallbox_price", None),
    }


def wallbox_dump(coordinator: Any) -> dict[str, Any] | None:
    """Regelstatus, Erklärsatz und Verlauf der Wallbox, wie im Wallbox-Tab."""
    state = (getattr(coordinator, "data", None) or {}).get("state")
    if state is None:
        return None
    return {
        **wallbox_status(
            state,
            coordinator._params,
            plugged=coordinator._wallbox_plugged,
            set_current=coordinator._last_wallbox_current,
            current_price=coordinator.current_price,
        ),
        "wallbox_power_w": state.wallbox_power,
        "history": list(coordinator._wallbox_history),
    }


def build_support_dump(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: Any | None,
) -> dict[str, Any]:
    """Assemble a JSON-serialisable support bundle (no secrets)."""
    data: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "integration_version": VERSION,
        "ha_version": HA_VERSION,
        "domain": DOMAIN,
        "hint": (
            "Attach this file to a GitHub issue. Secrets are redacted; "
            "entity IDs stay for support. Enable Debug logging in the panel "
            "before reproducing if the debug_log section is empty."
        ),
        "entry": {
            "title": entry.title,
            "entry_id": entry.entry_id,
            "version": entry.version,
            "domain": entry.domain,
        },
        "options": redact_options(dict(entry.options)),
        "coordinator": None,
    }
    if coordinator is None:
        return data

    decision = getattr(coordinator, "last_decision", None)
    params = getattr(coordinator, "_params", None)
    auto_result = getattr(coordinator, "_auto_result", None)
    data["coordinator"] = {
        "regelung_aktiv": getattr(coordinator, "regelung_aktiv", None),
        "last_phase": getattr(coordinator, "last_phase", None),
        "forecast_pv_source": getattr(coordinator, "_forecast_pv_source", None),
        "auto_mode_enabled": getattr(params, "auto_mode_enabled", None) if params else None,
        "auto_last_run": (
            coordinator._auto_last_run.isoformat()
            if getattr(coordinator, "_auto_last_run", None)
            else None
        ),
        "auto_run_failed": getattr(coordinator, "_auto_run_failed", False),
        "horizon_hint": getattr(auto_result, "horizon_h", None) if auto_result else None,
        "last_decision": (
            {
                "phase": decision.phase,
                "reason": decision.reason,
                "charge_power_limit": decision.charge_power_limit,
                "discharge_power_limit": decision.discharge_power_limit,
                "power_mode": decision.power_mode,
                "target_soc": getattr(decision, "target_soc", None),
                "target_charge_power": getattr(decision, "target_charge_power", None),
                "feed_in_excess_w": getattr(decision, "feed_in_excess_w", None),
                "battery_priority": getattr(decision, "battery_priority", None),
            }
            if decision
            else None
        ),
        "sent_limits": {
            "charge": getattr(coordinator, "last_sent_charge_limit", None),
            "discharge": getattr(coordinator, "last_sent_discharge_limit", None),
        },
        "effective_discharge_limit": getattr(coordinator, "effective_discharge_limit", None),
        "low_yield_coverage": getattr(coordinator, "low_yield_coverage", None),
        "rscp_ok": getattr(coordinator, "_last_rscp_act_ok", None),
        "consecutive_failures": getattr(coordinator, "_consecutive_failures", None),
        "consecutive_rscp_failures": getattr(coordinator, "_consecutive_rscp_failures", None),
        "debug_enabled": bool(getattr(coordinator, "debug_enabled", False)),
        "price_plan_active": bool(getattr(params, "price_plan_active", False)) if params else None,
        "price_plan_enabled": bool(getattr(params, "price_plan_enabled", False)) if params else None,
    }
    data["price_plan"] = price_plan_dump(
        getattr(coordinator, "price_plan", None),
        getattr(coordinator, "_price_plan_pv_sources", None),
    )
    for key, build in (
        ("price_sensor", lambda: price_sensor_dump(hass, coordinator, entry.options)),
        ("wallbox", lambda: wallbox_dump(coordinator)),
    ):
        try:
            data[key] = build()
        except Exception as err:  # noqa: BLE001 — dump must not fail on one section
            data[key] = {"error": repr(err)}
    data["debug_log"] = list(getattr(coordinator, "debug_log", []) or [])
    data["last_action"] = dict(getattr(coordinator, "last_action_info", {}) or {})
    data["hp_history"] = list(getattr(coordinator, "_hp_history", []) or [])
    data["action_history"] = list(getattr(coordinator, "_action_history", []) or [])
    try:
        from homeassistant.util import dt as dt_util

        from .modul3 import modul3_runtime_status, parse_modul3_profile

        data["modul3"] = modul3_runtime_status(
            parse_modul3_profile(entry.options), dt_util.now()
        )
    except Exception:  # noqa: BLE001 — dump must not fail on Modul 3
        data["modul3"] = None
    return data
