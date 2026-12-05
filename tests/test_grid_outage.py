"""Netzausfall: Notstrom lesen, bestätigen, per Push melden."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.e3dc_maestro import coordinator as coordinator_module
from custom_components.e3dc_maestro import grid_outage
from custom_components.e3dc_maestro.const import CONF_OUTAGE_NOTIFY_TARGETS
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator
from custom_components.e3dc_maestro.panel_options import validate_panel_options


class _Services:
    def __init__(self, names: set[str]):
        self.names = names
        self.calls: list[tuple[str, str, dict]] = []

    def has_service(self, domain: str, service: str) -> bool:
        return domain == "notify" and service in self.names

    async def async_call(self, domain, service, data, blocking=False):
        self.calls.append((domain, service, data))


def _hass(services: _Services):
    return SimpleNamespace(
        services=services,
        states=SimpleNamespace(get=lambda _id: None),
        config_entries=SimpleNamespace(async_entries=lambda _domain: []),
    )


# --- clean + validate --------------------------------------------------------


def test_clean_notify_targets_drops_junk_and_duplicates():
    raw = ["mobile_app_pixel", "mobile_app_pixel", "Bad Name", 3, "mobile_app_ipad"]
    assert grid_outage.clean_notify_targets(raw) == ["mobile_app_pixel", "mobile_app_ipad"]
    assert grid_outage.clean_notify_targets("mobile_app_pixel") == []


def test_panel_options_accepts_existing_notify_services():
    hass = _hass(_Services({"mobile_app_pixel", "mobile_app_ipad"}))
    cleaned, errors = validate_panel_options(
        hass, {"outage_notify_targets": ["mobile_app_pixel", "mobile_app_ipad", "mobile_app_pixel"]}
    )
    assert errors == {}
    assert cleaned["outage_notify_targets"] == ["mobile_app_pixel", "mobile_app_ipad"]


def test_panel_options_rejects_unknown_notify_service():
    hass = _hass(_Services({"mobile_app_pixel"}))
    _, errors = validate_panel_options(hass, {"outage_notify_targets": ["mobile_app_gone"]})
    assert errors == {"outage_notify_targets": "unknown_service"}


def test_panel_options_rejects_non_list_and_bad_names():
    hass = _hass(_Services({"x"}))
    assert validate_panel_options(hass, {"outage_notify_targets": "mobile_app_pixel"})[1]
    assert validate_panel_options(hass, {"outage_notify_targets": ["Not Valid"]})[1]


def test_panel_options_empty_list_and_none_clear_the_option():
    hass = _hass(_Services(set()))
    assert validate_panel_options(hass, {"outage_notify_targets": []})[0] == {"outage_notify_targets": None}
    assert validate_panel_options(hass, {"outage_notify_targets": None})[0] == {"outage_notify_targets": None}


# --- push --------------------------------------------------------------------


def test_outage_push_is_time_sensitive_and_reaches_every_device():
    services = _Services({"mobile_app_a", "mobile_app_b"})
    asyncio.run(grid_outage.async_send_outage_push(_hass(services), ["mobile_app_a", "mobile_app_b"], True, 42.4))
    assert [call[1] for call in services.calls] == ["mobile_app_a", "mobile_app_b"]
    _, _, payload = services.calls[0]
    assert payload["title"] == "Netzausfall"
    assert "Akku 42 %" in payload["message"]
    assert payload["data"]["ttl"] == 0
    assert payload["data"]["push"] == {"interruption-level": "time-sensitive"}


def test_recovery_push_is_normal_priority():
    services = _Services({"mobile_app_a"})
    asyncio.run(grid_outage.async_send_outage_push(_hass(services), ["mobile_app_a"], False, None))
    _, _, payload = services.calls[0]
    assert payload["title"] == "Netz wieder da"
    assert "ttl" not in payload["data"]


def test_missing_service_does_not_stop_the_others():
    services = _Services({"mobile_app_b"})
    asyncio.run(grid_outage.async_send_outage_push(_hass(services), ["mobile_app_gone", "mobile_app_b"], True, None))
    assert [call[1] for call in services.calls] == ["mobile_app_b"]


def test_failing_device_does_not_stop_the_others():
    class _Failing(_Services):
        async def async_call(self, domain, service, data, blocking=False):
            if service == "mobile_app_a":
                raise RuntimeError("offline")
            await super().async_call(domain, service, data, blocking)

    services = _Failing({"mobile_app_a", "mobile_app_b"})
    asyncio.run(grid_outage.async_send_outage_push(_hass(services), ["mobile_app_a", "mobile_app_b"], True, None))
    assert [call[1] for call in services.calls] == ["mobile_app_b"]


# --- state reading -----------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "expected"),
    [("on", True), ("off", False), ("true", True), ("unavailable", None), ("unknown", None)],
)
def test_emergency_power_active_reads_the_rscp_entity(monkeypatch, state, expected):
    import custom_components.e3dc_maestro.panel as panel

    monkeypatch.setattr(panel, "_rscp_plant", lambda _h, _r: {"entities": {"emergencyPower": "binary_sensor.x"}})
    monkeypatch.setattr(grid_outage.er, "async_get", lambda _h: object())
    hass = SimpleNamespace(states=SimpleNamespace(get=lambda _id: SimpleNamespace(state=state)))
    assert grid_outage.emergency_power_active(hass) is expected


def test_emergency_power_active_is_none_without_entity(monkeypatch):
    import custom_components.e3dc_maestro.panel as panel

    monkeypatch.setattr(panel, "_rscp_plant", lambda _h, _r: {"entities": {}})
    monkeypatch.setattr(grid_outage.er, "async_get", lambda _h: object())
    hass = SimpleNamespace(states=SimpleNamespace(get=lambda _id: None))
    assert grid_outage.emergency_power_active(hass) is None


# --- coordinator transition --------------------------------------------------


class _Coord:
    _check_grid_outage = E3DCMaestroCoordinator._check_grid_outage

    def __init__(self, targets):
        self.hass = object()
        self.entry = SimpleNamespace(options={CONF_OUTAGE_NOTIFY_TARGETS: targets} if targets else {})
        self.grid_outage_active = False
        self._grid_outage_flips = 0
        self.tasks: list[str] = []
        self.logged: list[str] = []

    def _log(self, msg):
        self.logged.append(msg)

    def _create_background_task(self, coro, name):
        coro.close()
        self.tasks.append(name)


def _readings(monkeypatch, values):
    it = iter(values)
    monkeypatch.setattr(coordinator_module, "emergency_power_active", lambda _h: next(it))


def test_outage_needs_two_consecutive_readings(monkeypatch):
    c = _Coord(["mobile_app_a"])
    _readings(monkeypatch, [True, False, True, True])
    for _ in range(3):
        c._check_grid_outage(50.0)
    assert c.grid_outage_active is False and c.tasks == []
    c._check_grid_outage(50.0)
    assert c.grid_outage_active is True
    assert c.tasks == ["e3dc_maestro_grid_outage_push"]


def test_recovery_sends_a_second_push(monkeypatch):
    c = _Coord(["mobile_app_a"])
    _readings(monkeypatch, [True, True, False, False])
    for _ in range(4):
        c._check_grid_outage(50.0)
    assert c.grid_outage_active is False
    assert len(c.tasks) == 2


def test_unknown_reading_keeps_state_and_resets_the_counter(monkeypatch):
    c = _Coord(["mobile_app_a"])
    _readings(monkeypatch, [True, None, True])
    for _ in range(3):
        c._check_grid_outage(50.0)
    assert c.grid_outage_active is False


def test_no_targets_means_state_only_no_push(monkeypatch):
    c = _Coord(None)
    _readings(monkeypatch, [True, True])
    for _ in range(2):
        c._check_grid_outage(50.0)
    assert c.grid_outage_active is True
    assert c.tasks == []


# --- Großverbraucher im Notstrom ---------------------------------------------

T0 = datetime(2026, 12, 5, 17, 22, tzinfo=UTC)


def test_outage_since_keeps_the_first_moment():
    since = grid_outage.outage_since(None, True, T0)
    assert since == T0
    assert grid_outage.outage_since(since, True, T0 + timedelta(minutes=5)) == T0
    assert grid_outage.outage_since(since, False, T0 + timedelta(minutes=6)) is None


def test_loads_free_while_the_grid_is_up():
    assert grid_outage.outage_loads_blocked(None, T0, allowed=False, delay_min=15) is False


def test_loads_stay_off_without_the_switch():
    later = T0 + timedelta(hours=5)
    assert grid_outage.outage_loads_blocked(T0, later, allowed=False, delay_min=15) is True


def test_loads_wait_for_the_start_delay():
    assert grid_outage.outage_loads_blocked(
        T0, T0 + timedelta(minutes=14), allowed=True, delay_min=15
    ) is True
    assert grid_outage.outage_loads_blocked(
        T0, T0 + timedelta(minutes=15), allowed=True, delay_min=15
    ) is False


def test_outage_load_options_are_validated():
    hass = _hass(_Services(set()))
    cleaned, errors = validate_panel_options(
        hass, {"outage_loads_enabled": True, "outage_loads_delay_min": 30}
    )
    assert errors == {}
    assert cleaned["outage_loads_enabled"] is True
    assert cleaned["outage_loads_delay_min"] == 30
    assert validate_panel_options(hass, {"outage_loads_delay_min": 500})[1]


def test_raw_reading_is_kept_for_the_control_release(monkeypatch):
    c = _Coord(None)
    _readings(monkeypatch, [True, None, False])
    c._check_grid_outage(50.0)
    assert c._emergency_power_reading is True and c.grid_outage_active is False
    c._check_grid_outage(50.0)
    assert c._emergency_power_reading is False
    c._check_grid_outage(50.0)
    assert c._emergency_power_reading is False
