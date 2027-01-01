"""Ladevorgang, Stromherkunft und Wallbox-Modus (reine Anzeige)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.e3dc_maestro import coordinator_wallbox_info as info
from custom_components.e3dc_maestro.wallbox_session import (
    normalize_mode,
    session_attrs,
    split_sources,
    tick_session,
    valid_session,
)

T0 = datetime(2026, 11, 15, 11, 40, tzinfo=timezone(timedelta(hours=1)))
SUN = {"sun": 6000.0, "battery": 0.0, "grid": 0.0}


@pytest.mark.parametrize(("wb", "pv", "house", "batt", "grid", "expected"), [
    (6000, 8000, 1000, 0, 1000, (6000, 0, 0)),  # Überschuss reicht
    (10000, 8000, 1000, -3000, 0, (7000, 3000, 0)),  # Akku hilft mit
    (11000, 0, 1000, 0, -12000, (0, 0, 11000)),  # nachts, Akku gesperrt
    (11000, 0, 1000, -1000, -11000, (0, 0, 11000)),  # Akku deckt nur das Haus
    (4000, 5000, 1000, 9000, -9000, (0, 0, 4000)),  # Akku lädt mit, Sonne ist vergeben
    (10000, 9500, 1000, 0, 0, (10000, 0, 0)),  # Messversatz ohne Netzbezug
    (0, 5000, 500, 0, 4500, (0, 0, 0)),
])
def test_split_sources(wb, pv, house, batt, grid, expected):
    out = split_sources(wb, pv, house, batt, grid)
    assert (out["sun"], out["battery"], out["grid"]) == expected
    assert sum(out.values()) == wb


def _tick(session, minutes, *, plugged=True, was=True, kwh=0.0, w=6000.0, sources=SUN):
    return tick_session(
        session, T0 + timedelta(minutes=minutes), plugged=plugged, was_plugged=was,
        meter_kwh=kwh, wallbox_w=w, sources=sources,
    )


def test_session_from_plug_to_unplug():
    s = _tick(None, 0, was=False)
    assert s["start_known"] is True
    for i in range(1, 5):
        s = _tick(s, i, kwh=0.1)
    s = _tick(s, 5, kwh=0.1, sources={"sun": 0.0, "battery": 6000.0, "grid": 0.0})
    s = _tick(s, 6, plugged=False, w=0)
    out = session_attrs(s)
    assert out["end"] == (T0 + timedelta(minutes=6)).isoformat()
    assert out["kwh"] == 0.5
    assert out["charging_min"] == 5
    assert (out["sun_kwh"], out["battery_kwh"], out["grid_kwh"]) == (0.4, 0.1, 0.0)
    assert _tick(s, 7, plugged=False, was=False, kwh=1) == s
    assert _tick(s, 8, was=False)["kwh"] == 0


def test_already_plugged_is_marked_and_plug_dropout_continues():
    s = _tick(None, 0, was=None)
    assert s["start_known"] is False
    assert _tick(s, 1, plugged=None, kwh=0.1)["kwh"] == 0.1
    assert _tick(None, 0, plugged=None, was=None) is None


def test_restart_gap_counts_meter_but_not_power_and_rejects_jumps():
    s = _tick(_tick(None, 0, was=False), 60, kwh=6)
    assert s["kwh"] == 6
    assert s["charging_s"] == 0
    assert "sun_kwh" not in session_attrs(s)
    assert _tick(s, 61, kwh=80)["kwh"] == 6
    assert _tick(s, 61, kwh=-3)["kwh"] == 6


def test_valid_session_roundtrip_and_garbage():
    s = _tick(None, 0, was=False)
    assert valid_session(s) == s
    for bad in (None, [], {}, {**s, "last": "x"}, {**s, "kwh": "viel"}, {**s, "start": "2026-11-15T10:00:00"}):
        assert valid_session(bad) is None


@pytest.mark.parametrize(("raw", "expected"), [
    ("PV Charging", "solar"), ("Instant Charging", "now"), ("minpv", "solar_grid"),
    ("Scheduled Charging", "target"), ("Stop", "off"), ("Turbo", "other"),
])
def test_normalize_mode(raw, expected):
    assert normalize_mode(raw) == {"id": expected, "raw": raw}


def test_normalize_mode_sun_mode_and_missing():
    assert normalize_mode("on", sun_mode=True)["id"] == "solar"
    assert normalize_mode("off", sun_mode=True)["id"] == "mixed"
    assert normalize_mode("unavailable", sun_mode=True) is None
    assert normalize_mode(None) is None


def _coord(monkeypatch, states, entities=()):
    monkeypatch.setattr(info, "Store", lambda *a, **k: MagicMock(async_load=AsyncMock(return_value=None)))
    registry = SimpleNamespace(entities={e.entity_id: e for e in entities})
    monkeypatch.setattr(info.er, "async_get", lambda hass: registry)
    coord = info.CoordinatorWallboxInfoMixin()
    coord.hass = SimpleNamespace(states=SimpleNamespace(
        get=lambda eid: SimpleNamespace(state=states[eid]) if eid in states else None))
    coord._init_wallbox_info(coord.hass, "x")
    coord._wb_session_loaded = True
    return coord


STATE = SimpleNamespace(
    pv_power=8000, house_power=1000, pv_power_instant=None, house_power_instant=None,
    battery_power=0, grid_power=1000,
)


def test_openwb_and_e3dc_give_the_same_attributes(monkeypatch):
    openwb = _coord(monkeypatch, {
        "binary_sensor.openwb_chargepoint_4_ladekabel": "on",
        "sensor.openwb_chargepoint_4_lademodus": "PV Charging",
    })
    openwb._tick_wallbox_info(
        {"wallbox_power_sensor": "sensor.openwb_chargepoint_4_ladeleistung", "wallbox_type": "generic"},
        STATE, 6000, 0,
    )

    def ent(eid, key):
        return SimpleNamespace(
            entity_id=eid, translation_key=key, platform="e3dc_rscp", disabled_by=None, device_id="wb")

    e3dc = _coord(
        monkeypatch, {"binary_sensor.wb_plug": "on", "binary_sensor.wb_sun": "on"},
        [ent("binary_sensor.wb_plug", "wallbox-plug"), ent("binary_sensor.wb_sun", "wallbox-sun-mode")],
    )
    e3dc._tick_wallbox_info(
        {"wallbox_power_sensor": "sensor.e3dc_wallbox", "wallbox_type": "e3dc"}, STATE, 6000, 0)

    a, b = openwb.wallbox_info_attrs(), e3dc.wallbox_info_attrs()
    assert a["sources"] == b["sources"] == {"sun": 6000, "battery": 0, "grid": 0}
    assert a["external_mode"]["id"] == b["external_mode"]["id"] == "solar"
    assert a["session"].keys() == b["session"].keys()
    openwb._wb_session_store.async_delay_save.assert_called_once()


def test_evcc_mode_entity_is_the_fallback_and_no_sensor_means_nothing(monkeypatch):
    coord = _coord(monkeypatch, {"sensor.evcc_mode": "minpv"})
    opts = {"wallbox_power_sensor": "sensor.x", "wallbox_type": "generic", "evcc_mode_entity": "sensor.evcc_mode"}
    coord._tick_wallbox_info(opts, STATE, 0, 0)
    assert coord.wallbox_info_attrs() == {
        "session": None, "sources": None, "external_mode": {"id": "solar_grid", "raw": "minpv"},
    }
    coord._tick_wallbox_info({}, STATE, 6000, 1)
    assert coord.wallbox_info_attrs()["external_mode"] is None
