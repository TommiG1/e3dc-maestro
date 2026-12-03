"""Schnee auf den Modulen: PV-Prognose 0 und automatisches Ende."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from custom_components.e3dc_maestro import coordinator as coordinator_module
from custom_components.e3dc_maestro.const import CONF_PV_SNOW_SINCE
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator
from custom_components.e3dc_maestro.coordinator_forecast import CoordinatorForecastMixin
from custom_components.e3dc_maestro.pv_snow import (
    SNOW_END_MELTED,
    SNOW_END_TIMEOUT,
    snow_active,
    snow_clear_since,
    snow_end_reason,
    snow_since,
)

NOW = datetime(2026, 12, 4, 11, 0, tzinfo=timezone(timedelta(hours=1)))


def test_snow_since_reads_iso_and_ignores_junk():
    assert snow_since({CONF_PV_SNOW_SINCE: NOW.isoformat()}) == NOW
    assert snow_since({}) is None
    assert snow_since({CONF_PV_SNOW_SINCE: "gestern"}) is None
    assert snow_since({CONF_PV_SNOW_SINCE: True}) is None
    assert snow_active({CONF_PV_SNOW_SINCE: NOW.isoformat()}) is True


def test_clear_needs_meaningful_forecast_and_half_of_it():
    # Dämmerung: Prognose zu klein, egal wie viel PV gemessen wird
    assert snow_clear_since(None, pv_w=400, forecast_w=300, now=NOW) is None
    assert snow_clear_since(None, pv_w=900, forecast_w=2000, now=NOW) is None
    assert snow_clear_since(None, pv_w=1000, forecast_w=2000, now=NOW) == NOW


def test_clear_keeps_first_moment_and_resets_on_break():
    start = NOW - timedelta(minutes=5)
    assert snow_clear_since(start, pv_w=1500, forecast_w=2000, now=NOW) == start
    assert snow_clear_since(start, pv_w=100, forecast_w=2000, now=NOW) is None


def test_end_after_hold_or_seven_days():
    since = NOW - timedelta(hours=3)
    assert snow_end_reason(since, None, NOW) is None
    assert snow_end_reason(since, NOW - timedelta(minutes=19), NOW) is None
    assert snow_end_reason(since, NOW - timedelta(minutes=20), NOW) == SNOW_END_MELTED
    assert snow_end_reason(NOW - timedelta(days=7), None, NOW) == SNOW_END_TIMEOUT


def _forecast_fake(options: dict) -> SimpleNamespace:
    return SimpleNamespace(
        entry=SimpleNamespace(options=options),
        hass=SimpleNamespace(states=SimpleNamespace(get=lambda _id: None)),
        _pv_profile_sensor_ids={},
    )


def test_profiles_are_zero_with_snow_even_without_sensor():
    fake = _forecast_fake({CONF_PV_SNOW_SINCE: NOW.isoformat()})
    read = CoordinatorForecastMixin._read_pv_forecast_profile
    assert read(fake, NOW, 0, ignore_enabled=True) == [0.0] * 24
    assert read(fake, NOW, 1) == [0.0] * 24
    assert read(fake, NOW, 0, ignore_enabled=True, raw=True) is None
    assert CoordinatorForecastMixin._read_pv_p10_profile(fake, NOW, 0) == [0.0] * 24


def test_profiles_untouched_without_snow():
    fake = _forecast_fake({})
    assert CoordinatorForecastMixin._read_pv_forecast_profile(fake, NOW, 0, ignore_enabled=True) is None
    assert CoordinatorForecastMixin._read_pv_p10_profile(fake, NOW, 0) is None


def _coordinator(options: dict, forecast_w: float = 2000.0):
    entry = SimpleNamespace(options=dict(options))

    def async_update_entry(_entry, options):
        _entry.options = options

    coordinator = E3DCMaestroCoordinator.__new__(E3DCMaestroCoordinator)
    coordinator.entry = entry
    coordinator.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=async_update_entry)
    )
    coordinator._skip_reload = False
    coordinator._pv_snow_clear_since = None
    coordinator._pv_stats = None
    coordinator._forecast_fingerprint = "old"
    coordinator._log = lambda _msg: None
    coordinator._create_background_task = lambda *_a, **_kw: None
    coordinator.async_request_refresh = lambda: None
    coordinator._read_pv_forecast_profile = lambda *_a, **_kw: [forecast_w] * 24
    return coordinator, entry


def test_switch_stores_and_clears_since():
    coordinator, entry = _coordinator({})
    coordinator.set_pv_snow(True)
    assert snow_active(entry.options)
    assert coordinator._forecast_fingerprint is None
    assert coordinator._skip_reload is False
    coordinator.set_pv_snow(False)
    assert CONF_PV_SNOW_SINCE not in entry.options


def test_check_ends_snow_after_twenty_clear_minutes(monkeypatch):
    notes: list[str] = []
    monkeypatch.setattr(
        coordinator_module.persistent_notification,
        "async_create",
        lambda _hass, message, **_kw: notes.append(message),
        raising=False,
    )
    since = NOW - timedelta(hours=2)
    coordinator, entry = _coordinator({CONF_PV_SNOW_SINCE: since.isoformat()})

    coordinator._check_pv_snow(1200.0, NOW)
    assert snow_active(entry.options)
    coordinator._check_pv_snow(1200.0, NOW + timedelta(minutes=10))
    assert snow_active(entry.options)
    coordinator._check_pv_snow(1200.0, NOW + timedelta(minutes=20))
    assert not snow_active(entry.options)
    assert len(notes) == 1


def test_check_keeps_snow_while_panels_stay_dark():
    since = NOW - timedelta(hours=2)
    coordinator, entry = _coordinator({CONF_PV_SNOW_SINCE: since.isoformat()})
    for minutes in range(0, 60, 5):
        coordinator._check_pv_snow(300.0, NOW + timedelta(minutes=minutes))
    assert snow_active(entry.options)
    assert coordinator._pv_snow_clear_since is None


def test_day_forecast_sensor_shows_zero_while_snow_keeps_latch():
    """Anzeige folgt dem Schnee; der Latch bleibt auf dem Rohwert."""
    coordinator, _entry = _coordinator({CONF_PV_SNOW_SINCE: NOW.isoformat()})
    coordinator._low_yield_today_kwh = 6.5
    coordinator.data = {
        "state": SimpleNamespace(pv_forecast_today_kwh=0.0),
    }
    assert coordinator.low_yield_today_kwh == 0.0
    assert coordinator._low_yield_today_kwh == 6.5

    coordinator.entry.options = {}
    assert coordinator.low_yield_today_kwh == 6.5
