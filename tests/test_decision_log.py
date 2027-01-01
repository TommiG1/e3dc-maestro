"""Entscheidungsprotokoll: Auslöser, Aufbewahrung, Einstellungen, Neustart."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.e3dc_maestro import coordinator_decision_log as cdl
from custom_components.e3dc_maestro import decision_log as dl
from custom_components.e3dc_maestro.warum import find_history_snapshot

NOW = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
STATE = SimpleNamespace(
    soc=55.55, pv_power=1200.4, house_power=400, grid_power=-10, battery_power=800, wallbox_power=0
)


def _decision(phase="corridor", gate="corridor.main", reason="Korridor 1200 W"):
    term = SimpleNamespace(name="soc", actual=55.5, expected=90.0, setting_key="charge_target", passed=True)
    trace = SimpleNamespace(winning_gate=gate, gates=[SimpleNamespace(name=gate, result=True, terms=[term])])
    return SimpleNamespace(
        phase=phase, reason=reason, power_mode="auto", charge_power_limit=1500.0,
        discharge_power_limit=None, trace=trace,
    )


def _entry(at=NOW, top=1500, **kw):
    return dl.decision_entry(_decision(**kw), STATE, at, price=0.31234, max_charge_w=top, max_discharge_w=3000)


def test_entry_keeps_readings_and_the_deciding_terms():
    entry = _entry()
    assert (entry["pv_w"], entry["price"], entry["charge_w"]) == (1200, 0.3123, 1500)
    assert entry["soc"] == pytest.approx(55.55, abs=0.06)
    assert entry["discharge_w"] is None
    assert entry["terms"][0]["setting_key"] == "charge_target"


def test_only_phase_or_rule_changes_count():
    first = _entry()
    assert dl.is_new(None, first)
    assert not dl.is_new(first, _entry(reason="Korridor 900 W"))
    assert dl.is_new(first, _entry(gate="corridor.other"))
    assert dl.is_new(first, _entry(phase="idle"))
    assert dl.is_new(first, _entry(top=3000)), "Begrenzung beginnt in derselben Phase"


def test_prune_drops_old_broken_and_surplus_entries():
    old = _entry(NOW - timedelta(days=31))
    fresh = [_entry(NOW - timedelta(hours=h)) for h in (3, 2, 1)]
    assert dl.prune([old, {"at": "x"}, "y", *fresh], NOW, 2) == fresh[1:]


def test_settings_skip_secrets_and_lists():
    snap = dl.settings_snapshot({"charge_target": 90, "api_token": "x", "flow": [1], "wallbox_service_on": "a.b"})
    assert snap == {"charge_target": 90}
    changes = dl.setting_changes(snap, {"charge_target": 80, "new": True}, NOW)
    assert [(c["key"], c["old"], c["new"]) for c in changes] == [("charge_target", 90.0, 80.0), ("new", None, True)]


def test_limits_on_day_follow_the_entries_across_midnight():
    day = NOW.date()
    start = NOW.replace(hour=0)
    entries = [
        _entry(start - timedelta(hours=2), top=3000), _entry(start + timedelta(hours=3), top=3000, phase="idle"),
        _entry(start + timedelta(hours=5)), _entry(start + timedelta(hours=11), top=3000),
    ]
    ranges, covered, active = dl.limits_on_day(entries, day, timezone.utc, NOW)
    assert ranges == {"charge": [(start, start + timedelta(hours=5)), (start + timedelta(hours=11), NOW)], "discharge": []}
    assert covered and active
    assert dl.limits_on_day(entries[1:], day, timezone.utc, NOW)[1] is False
    assert dl.limits_on_day([_entry(start, phase="off")], day, timezone.utc, NOW) == ({"charge": [], "discharge": []}, True, False)
    assert dl.limits_on_day([], day, timezone.utc, NOW)[1:] == (False, False)


def test_lookback_reaches_past_the_short_history():
    entries = [_entry(NOW - timedelta(days=5), phase="idle"), _entry(NOW - timedelta(hours=1))]
    live = [dl.history_item(entries[1])]
    merged = dl.merged_history(live, entries)
    assert [m["phase"] for m in merged] == ["corridor", "idle"]
    snap = find_history_snapshot(merged, (NOW - timedelta(days=4)).isoformat())
    assert snap["phase"] == "idle" and snap["warum_snapshot"]["winning_gate"] == "corridor.main"


class _Coord(cdl.CoordinatorDecisionLogMixin):
    def __init__(self, monkeypatch, store, options) -> None:
        monkeypatch.setattr(cdl, "Store", lambda *_a, **_k: store)
        monkeypatch.setattr(cdl, "dt_util", SimpleNamespace(now=lambda: NOW))
        self.entry = SimpleNamespace(options=options)
        self._action_history: deque = deque(maxlen=40)
        self._params = SimpleNamespace(max_charge_power=3000)
        self._discharge_ceiling_w = lambda: 3000.0
        self._last_sent_charge_limit = 1500
        self._last_sent_discharge_limit = None
        self._init_decision_log(None, "e1")


@pytest.mark.asyncio
async def test_log_survives_a_restart_and_notes_changed_settings(monkeypatch):
    store = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock(), async_delay_save=Mock())
    coord = _Coord(monkeypatch, store, {"charge_target": 90})
    await coord._async_tick_decision_log(NOW, _decision(), STATE, None)
    assert not coord._decision_log, "Vor dem Laden wird nichts gesammelt"
    await coord._async_load_decision_log()
    await coord._async_tick_decision_log(NOW, _decision(), STATE, 0.3)
    await coord._async_tick_decision_log(NOW, _decision(reason="anders"), STATE, 0.3)
    assert len(coord._decision_log) == 1 and not coord._setting_log
    await coord._async_tick_decision_log(NOW + timedelta(minutes=1), _decision(phase="idle"), STATE, 0.3)
    # Nur ein Auftrag, und er schreibt den Stand beim Schreiben, auch wenn HA vorher herunterfährt.
    store.async_delay_save.assert_called_once()
    store.async_load = AsyncMock(return_value=store.async_delay_save.call_args.args[0]())
    await coord._async_tick_decision_log(NOW + timedelta(minutes=2), _decision(phase="idle"), STATE, 0.3)
    store.async_delay_save.assert_called_once()
    await coord._async_tick_decision_log(NOW + timedelta(minutes=3), _decision(), STATE, 0.3)
    assert store.async_delay_save.call_count == 2
    again = _Coord(monkeypatch, store, {"charge_target": 80})
    await again._async_load_decision_log()
    assert [h["phase"] for h in again._action_history] == ["idle", "corridor"]
    await again._async_tick_decision_log(NOW, _decision(phase="idle"), STATE, 0.3)
    assert [(s["key"], s["old"], s["new"]) for s in again._setting_log] == [("charge_target", 90.0, 80.0)]


@pytest.mark.asyncio
async def test_failed_load_never_overwrites_the_stored_log(monkeypatch):
    store = SimpleNamespace(async_load=AsyncMock(side_effect=OSError("disk")), async_save=AsyncMock(), async_delay_save=Mock())
    coord = _Coord(monkeypatch, store, {})
    await coord._async_load_decision_log()
    await coord._async_tick_decision_log(NOW, _decision(), STATE, None)
    await coord._async_save_decision_log()
    store.async_save.assert_not_awaited()
    store.async_delay_save.assert_not_called()


@pytest.mark.asyncio
async def test_broken_entry_does_not_stop_the_control(monkeypatch):
    store = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock(), async_delay_save=Mock())
    coord = _Coord(monkeypatch, store, {})
    await coord._async_load_decision_log()
    await coord._async_tick_decision_log(NOW, SimpleNamespace(), STATE, None)
    assert not coord._decision_log
