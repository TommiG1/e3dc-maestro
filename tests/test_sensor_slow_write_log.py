"""The slow-write log names garbage collections in every phase (Issue #67)."""
import gc
import logging
import re
import time
from types import SimpleNamespace

import pytest

from custom_components.e3dc_maestro.sensor import SENSOR_DESCRIPTIONS, MaestroSensor

_LOGGER_NAME = "custom_components.e3dc_maestro.sensor"


@pytest.fixture
def writes(monkeypatch):
    """Count state writes; the HA base class is only a stub in the tests."""
    calls = []
    monkeypatch.setattr(
        MaestroSensor.__mro__[1],
        "_handle_coordinator_update",
        lambda self: calls.append(self),
        raising=False,
    )
    return calls


def _entity(monkeypatch, build, key="forecast_trajectory"):
    desc = next(d for d in SENSOR_DESCRIPTIONS if d.key == key)
    coordinator = SimpleNamespace(
        entry=SimpleNamespace(entry_id="abc"), data=None, forecast=None
    )
    entity = MaestroSensor(coordinator, desc)
    entity.coordinator = coordinator
    monkeypatch.setattr(MaestroSensor, "native_value", property(lambda self: 1))
    monkeypatch.setattr(MaestroSensor, "_build_attributes", lambda self: build())
    return entity


def test_gc_during_fingerprint_is_reported(monkeypatch, caplog, writes):
    def build():
        gc.collect()
        time.sleep(0.12)
        return {"a": 1}

    entity = _entity(monkeypatch, build)
    before = list(gc.callbacks)
    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        entity._handle_coordinator_update()
    match = re.search(r"fingerprint (\d+) ms.*cpu \d+ ms, gc \d+ ms in (\d+) runs", caplog.text)
    assert match, caplog.text
    assert int(match[1]) >= 100
    assert int(match[2]) >= 1
    assert writes == [entity]
    assert gc.callbacks == before


def test_slow_but_unchanged_update_is_logged_without_a_write(monkeypatch, caplog, writes):
    delay = [0.0]

    def build():
        time.sleep(delay[0])
        return {"a": 1}

    entity = _entity(monkeypatch, build)
    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        entity._handle_coordinator_update()
        assert "Slow state write" not in caplog.text
        delay[0] = 0.12
        entity._handle_coordinator_update()
    assert "Slow state write" in caplog.text
    assert len(writes) == 1


def test_callback_is_removed_when_reading_fails(monkeypatch, writes):
    def build():
        raise ValueError("kaputt")

    entity = _entity(monkeypatch, build)
    before = list(gc.callbacks)
    with pytest.raises(ValueError):
        entity._handle_coordinator_update()
    assert gc.callbacks == before


def test_light_sensor_always_writes(monkeypatch, writes):
    entity = _entity(monkeypatch, dict, key="last_action")
    entity._handle_coordinator_update()
    entity._handle_coordinator_update()
    assert len(writes) == 2
