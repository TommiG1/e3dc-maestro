"""Home Assistant may hand over the home location as text."""
from __future__ import annotations

import sys
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.e3dc_maestro.control_engine import (
    astro_sunrise_sunset,
    target_soc_for_time,
)
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator


@pytest.fixture(autouse=True)
def _store_stub(monkeypatch):
    """The HA stub maps Store to object, which takes no arguments."""
    for name, module in list(sys.modules.items()):
        if name.startswith("custom_components.e3dc_maestro") and "Store" in vars(module):
            monkeypatch.setattr(module, "Store", MagicMock())


def _params(latitude, longitude):
    hass = MagicMock()
    hass.config.latitude = latitude
    hass.config.longitude = longitude
    entry = SimpleNamespace(options={}, data={}, entry_id="test")
    return E3DCMaestroCoordinator(hass, entry)._params


@pytest.mark.parametrize("location", [("48.15", "11.58"), (48.15, 11.58)])
def test_home_location_is_numeric(location):
    params = _params(*location)

    assert params.astro_latitude == 48.15
    assert params.astro_longitude == 11.58


def test_text_location_gives_same_sun_times_as_numbers():
    now = datetime(2026, 12, 28, 12, 0)
    text = _params("48.15", "11.58")
    numeric = _params(48.15, 11.58)

    assert astro_sunrise_sunset(now, text) == astro_sunrise_sunset(now, numeric)
    assert target_soc_for_time(now, text) == target_soc_for_time(now, numeric)
