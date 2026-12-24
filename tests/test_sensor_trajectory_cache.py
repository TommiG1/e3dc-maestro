"""The forecast curves are only rebuilt when they change (Issue #67)."""
from datetime import datetime, timezone
from types import SimpleNamespace

import custom_components.e3dc_maestro.sensor as sensor_mod
from custom_components.e3dc_maestro.sensor import SENSOR_DESCRIPTIONS, MaestroSensor


def _forecast(soc=50.0):
    vals = [soc] * 192
    return SimpleNamespace(
        trajectory_soc=vals, trajectory_pv_w=vals, trajectory_house_w=vals,
        trajectory_grid_w=vals, trajectory_battery_w=vals, trajectory_phases=["x"] * 192,
        min_soc=soc, max_soc=soc, grid_draw_kwh=0.0, grid_feed_in_kwh=0.0,
        self_sufficiency=0.5,
    )


def _entity(forecast):
    coordinator = SimpleNamespace(
        entry=SimpleNamespace(entry_id="abc"), data=None, forecast=forecast
    )
    desc = next(d for d in SENSOR_DESCRIPTIONS if d.key == "forecast_trajectory")
    entity = MaestroSensor(coordinator, desc)
    entity.coordinator = coordinator  # the CoordinatorEntity test stub does not store it
    return entity, coordinator


def _at(monkeypatch, minute, second=0):
    now = datetime(2026, 12, 24, 9, minute, second, tzinfo=timezone.utc)
    monkeypatch.setattr(sensor_mod.dt_util, "utcnow", lambda: now, raising=False)


def test_same_forecast_and_quarter_returns_the_same_object(monkeypatch):
    entity, _ = _entity(_forecast())
    _at(monkeypatch, 1)
    first = entity.extra_state_attributes
    _at(monkeypatch, 14, 59)
    assert entity.extra_state_attributes is first
    assert first["horizon_h"] == 48
    assert first["self_sufficiency_pct"] == 50.0
    assert len(first["pv_points"]) == 192


def test_new_quarter_moves_the_time_grid(monkeypatch):
    entity, _ = _entity(_forecast())
    _at(monkeypatch, 14)
    first = entity.extra_state_attributes
    _at(monkeypatch, 15)
    second = entity.extra_state_attributes
    assert second["trajectory_points"][0][0] - first["trajectory_points"][0][0] == 15 * 60 * 1000


def test_new_forecast_is_picked_up_and_lost_forecast_is_empty(monkeypatch):
    entity, coordinator = _entity(_forecast(50.0))
    _at(monkeypatch, 1)
    assert entity.extra_state_attributes["min_soc"] == 50.0
    coordinator.forecast = _forecast(40.0)
    assert entity.extra_state_attributes["min_soc"] == 40.0
    coordinator.forecast = None
    assert entity.extra_state_attributes["trajectory_points"] == []
