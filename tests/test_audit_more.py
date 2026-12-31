"""Audit: Bereiche 5 bis 11, Übernehmen und Rückgängig (erfundene Anlage)."""
from __future__ import annotations

import ast
import re
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.e3dc_maestro import audit, audit_more, audit_text, audit_text_more, panel_options
from custom_components.e3dc_maestro import coordinator_audit as ca
from custom_components.e3dc_maestro.battery_sizing import HourlyRecord
from custom_components.e3dc_maestro.year_replay import build_days

from test_audit import BERLIN, NOW, PARAMS, UTC, _Coord, _input, _records

SENSORS = (*audit_more.FORECAST_KEYS, "pv_forecast_sensor_day3")
SAMPLES = [
    {"start": (NOW - timedelta(days=d)).isoformat(), "forecast_wh": 30000 if d % 4 else 2000, "actual_wh": 1000}
    for d in range(1, 30)
]
JOURNAL = {
    f"d{i}": {"phase_h": {"idle": 20.0, "corridor": 4.0}, "grid_kwh": {"idle": 0.4, "grid_charge": 1.0}}
    for i in range(20)
}
FULL = {
    "links": dict.fromkeys((*SENSORS, "price_sensor", "wallbox_power_sensor", "evcc_mode_entity"), True),
    "curves": {"pv_forecast_sensor": True}, "samples": SAMPLES,
    "accuracy": {"wape_raw": 24.0, "wape_corrected": 15.0}, "snow_days": 12.0,
    "tariff": {"status": "ok", "days_covered": 365, "tariffs": [
        {"key": "current", "cost_real_flows_eur": 900.0, "cost_maestro_eur": 840.0},
    ]},
    "auto": {"savings": 0.4}, "sizing": {"battery": 5, "pv": 2, "cost": 5000, "saving": 500, "years": 10},
    "soh": [{"soh": 97.0, "rate": -1.5, "eta": "2036-01-01"}, {"soh": 90.0, "rate": -2.0, "eta": "2031-05-01"}],
    "soc": {NOW - timedelta(hours=h): 97.0 if h % 3 else 3.0 for h in range(24 * 40)}, "temps": [18.0, 42.0],
    "manual": {}, "sent": {"wanted_w": 3000, "device_w": 1000}, "phase_changes": {"count": 700, "days": 7.0},
    "controls": {"weather": True}, "storm": {"count": 2, "days": 20.0, "soc": 41.0},
}


def _car_records(days: int) -> list[HourlyRecord]:
    """Nachts 4 kWh Auto aus dem Netz, tagsüber 1 kWh Wärmepumpe."""
    out = []
    for r in _records(days):
        car = 4.0 if r.timestamp.hour in (22, 23) else 0.0
        heat = 1.0 if r.timestamp.hour in (11, 12) else 0.0
        out.append(replace(
            r, wallbox_kwh=car, hp_kwh=heat, grid_in_kwh=r.grid_in_kwh + car,
            grid_out_kwh=max(0.0, r.grid_out_kwh - heat),
        ))
    return out


def _run(records=(), **kw) -> dict[str, dict]:
    records = list(records)
    inp = _input(records, **kw)
    days = build_days(records, lookback_days=14, tz=BERLIN) if records else []
    return {c["id"]: c for c in audit_more.more_checks(inp, days, 10.0, 0.85)}


SCENES = {
    "nothing": {},
    "facts": {"facts": FULL, "journal": JOURNAL},
    "conflicts": {
        "facts": {**FULL, "links": dict.fromkeys(FULL["links"], False), "manual": {"force": True}, "auto": None},
        "params": replace(
            PARAMS, spreading_enabled=True, morning_cap_enabled=True, morning_cap_soc=100, evcc_enabled=True,
            forward_looking_enabled=True, pv_forecast_enabled=True, wallbox_enabled=True, hp_enabled=True,
            hp_shadow=True, auto_mode_enabled=True, watchdog_timeout=0, battery_capex_eur=20000,
            battery_total_cycles=1000, low_yield_priority_enabled=True,
        ),
        "options": {"hp_switch_entity": "switch.x"}, "control_active": False,
    },
    "dynamic": {
        "facts": FULL, "journal": JOURNAL,
        "params": replace(
            PARAMS, tariff_mode="dynamic", dynamic_tariff_enabled=True, low_slot_grid_charge_enabled=True,
            ht_enabled=True, hp_enabled=True, wallbox_enabled=True, wallbox_phases=3, evcc_enabled=True,
            hard_soc_limit_enabled=True, auto_mode_enabled=True, price_plan_enabled=True,
            forward_looking_enabled=True, low_yield_priority_enabled=True, wallbox_priority_enabled=True,
        ),
        "prices": {NOW - timedelta(hours=h): 0.2 + 0.1 * (h % 3) for h in range(24 * 40)},
        "options": {"hp_switch_entity": "switch.x"},
    },
}


@pytest.mark.parametrize("scene", SCENES)
@pytest.mark.parametrize("days", [0, 60])
def test_every_area_answers_in_clean_sentences(scene, days):
    checks = _run(_car_records(days), **SCENES[scene])
    assert len(checks) == 39
    for lang in ("de", "en"):
        text = audit_text._Text(
            {"checks": [], "euro": True, "days": 365, "partial": False}, lang, lambda _k: None
        )
        for check in checks.values():
            line = text.check(check)
            assert line and not re.search(r"[{}–—]|None|\bnan\b", line), (check["id"], line)
            assert set(check["keys"]) | set(check["fix"]) <= audit_text._NAMES[lang].keys() | set(check["keys"])


def test_every_code_has_a_text_and_every_text_a_code():
    source = Path(audit_more.__file__).read_text()
    strings = {n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    used = strings | set(re.findall(r'"(\w+)"', Path(audit_text.__file__).read_text()))
    assert audit_text_more.T["de"].keys() - used == set()
    for table in (audit_text_more.T, audit_text_more.NAMES, audit_text_more.STEPS, audit_text_more.TITLES):
        assert table["de"].keys() == table["en"].keys()


def test_findings_and_fixes():
    facts = _run(**SCENES["facts"])
    assert facts["5.2"]["fix"] == {"pv_bias_correction_enabled": True}
    assert facts["5.7"]["code"] == "snow_old"
    assert facts["6.8"]["values"]["loose_kwh"] == pytest.approx(8.0)
    assert facts["9.1"]["code"] == "soh_spread"
    assert facts["10.8"]["code"] == "device_weather"
    clash = _run(**SCENES["conflicts"])
    assert clash["10.7"]["fix"] == {"spreading_enabled": False, "morning_cap_enabled": False}
    assert clash["10.4"]["fix"] == {"watchdog_timeout": 10}
    assert clash["10.1"]["code"] == "manual_on"


def test_forecast_based_grid_charge_gets_no_amount():
    p = replace(SCENES["dynamic"]["params"], price_plan_enabled=False, low_slot_forecast_based=True)
    assert _run(params=p)["6.5"]["code"] == "grid_forecast"
    assert not [lv for lv in audit._levers(p, 30.0, False, priced=True) if lv.check == "6.5"]


def test_findings_from_a_real_winter_run():
    """Falsche Befunde aus dem ersten Lauf auf einer echten Anlage."""
    links = {k: True for k in FULL["links"] if k != "pv_forecast_sensor_day2"}
    dull = [{**s, "forecast_wh": 1500} for s in SAMPLES]
    found = _run(_car_records(60), facts={**FULL, "links": links, "samples": dull},
                 params=replace(PARAMS, wallbox_enabled=False, low_yield_priority_enabled=True))
    assert found["5.1"]["code"] == "forecast_ok"
    assert found["5.4"]["code"] == "weak_always"
    assert found["7.5"]["code"] == "priority_foreign"


def test_empty_modul3_prices_are_no_price_signal(monkeypatch):
    coord = _Coord(monkeypatch, SimpleNamespace())
    zones = {z: {"price_ct_kwh": 0, "windows": []} for z in ("nt", "st", "ht")}
    coord.entry.options = {"tariff_mode": "fixed", "modul3_enabled": True, "modul3_zones": zones}
    assert coord._audit_fixed_prices(_records(2)) is None
    zones["nt"] = {"price_ct_kwh": 1, "windows": [{"start_h": 0, "end_h": 5}]}
    zones["st"] = zones["ht"] = {"price_ct_kwh": 9, "windows": []}
    prices = coord._audit_fixed_prices(_records(2))
    assert max(prices.values()) - min(prices.values()) == pytest.approx(0.08)


def test_car_energy_is_split_by_source():
    hour = NOW.replace(tzinfo=UTC)
    # 5 PV, 1 Haus, 6 Auto, 1 aus dem Akku, 1 aus dem Netz
    car = audit_more.car_sources([HourlyRecord(hour, 5.0, 7.0, 1.0, 0.0, 0.0, 1.0, 6.0, 0.0)])
    assert (car.sun, car.battery, car.grid) == pytest.approx((4.0, 1.0, 1.0))


# --------------------------------------------------- Übernehmen und Rückgängig


def _apply_coord(monkeypatch, written: list) -> _Coord:
    coord = _Coord(monkeypatch, SimpleNamespace(async_save=AsyncMock()))
    coord._params = SimpleNamespace(seasonal_reserve_enabled=True, charge_target=70)
    coord.update_param = lambda k, v: setattr(coord._params, k, v)
    coord.async_update_listeners = lambda: None
    coord.async_request_refresh = lambda: None
    monkeypatch.setattr(ca, "dt_util", SimpleNamespace(now=lambda: NOW))
    monkeypatch.setattr(panel_options, "option_errors", lambda _h, _v: {})
    monkeypatch.setattr(panel_options, "apply_panel_options", lambda _h, v: written.append(v) or {"reloaded": True})
    coord.audit_result = {
        "steps": [{"id": "a", "changes": {"charge_target": 100, "pv_bias_correction_enabled": True}}],
        "checks": [{"id": "3.7", "fix": {"seasonal_reserve_enabled": False}}],
    }
    return coord


@pytest.mark.asyncio
async def test_apply_and_undo_restore_the_old_values(monkeypatch):
    written: list = []
    coord = _apply_coord(monkeypatch, written)
    shown = {"charge_target": 70, "pv_bias_correction_enabled": None}
    assert await coord.async_apply_audit("step:a", shown) is True
    assert coord._params.charge_target == 100 and written == [{"pv_bias_correction_enabled": True}]
    coord.entry.options["pv_bias_correction_enabled"] = True
    with pytest.raises(ca.AuditApplyError, match="nothing"):
        await coord.async_apply_audit("step:a", shown)
    await coord.async_undo_audit(coord.audit_applied[0]["id"])
    assert coord._params.charge_target == 70 and written[-1] == {"pv_bias_correction_enabled": False}
    assert coord.audit_applied == []


@pytest.mark.asyncio
async def test_apply_refuses_what_the_dialog_did_not_show(monkeypatch):
    coord = _apply_coord(monkeypatch, [])
    for ref, expected, code in (
        ("check:3.7", {"seasonal_reserve_enabled": False}, "changed"),
        ("check:3.7", {}, "changed"),
        ("step:unknown", {"charge_target": 70}, "nothing"),
        ("other:3.7", {}, "nothing"),
    ):
        with pytest.raises(ca.AuditApplyError, match=code):
            await coord.async_apply_audit(ref, expected)
    monkeypatch.setattr(panel_options, "option_errors", lambda _h, v: v)
    with pytest.raises(ca.AuditApplyError, match="invalid"):
        await coord.async_apply_audit("check:3.7", {"seasonal_reserve_enabled": True})
    assert coord._params.seasonal_reserve_enabled is True and coord.audit_applied == []


@pytest.mark.asyncio
async def test_undo_refuses_after_a_later_manual_change(monkeypatch):
    coord = _apply_coord(monkeypatch, [])
    await coord.async_apply_audit("check:3.7", {"seasonal_reserve_enabled": True})
    coord._params.seasonal_reserve_enabled = True
    with pytest.raises(ca.AuditApplyError, match="changed"):
        await coord.async_undo_audit(coord.audit_applied[0]["id"])
    assert len(coord.audit_applied) == 1


@pytest.mark.asyncio
async def test_failed_write_leaves_no_record(monkeypatch):
    coord = _apply_coord(monkeypatch, [])

    def broken(*_a):
        raise OSError("disk")

    coord.update_param = broken
    with pytest.raises(OSError, match="disk"):
        await coord.async_apply_audit("check:3.7", {"seasonal_reserve_enabled": True})
    assert coord.audit_applied == []


def test_price_tags_are_never_offered_as_steps():
    p = replace(PARAMS, charge_ramp_disabled=False, morning_cap_enabled=True, hard_soc_limit_enabled=True)
    levers = audit._levers(p, 30.0, True, priced=True)
    assert {"cap_50", "end_early", "hard_off"} <= {lv.id for lv in levers}
    assert not next(lv for lv in levers if lv.id == "hard_off").offer


@pytest.mark.asyncio
async def test_facts_come_from_options_registry_and_recorder(monkeypatch):
    coord = _Coord(monkeypatch, SimpleNamespace())
    coord.entry.options = {
        "pv_forecast_sensor": "sensor.f", "wallbox_plug_entity": "sensor.gone", "storm_warning_sensor": "sensor.dwd",
        "energyforecast_token": "geheim", "pv_snow_since": (NOW - timedelta(days=3)).isoformat(),
    }
    states = {
        "sensor.f": SimpleNamespace(state="5", attributes={"detailed": list(range(24))}),
        "switch.weather": SimpleNamespace(state="on", attributes={}),
        "sensor.t": SimpleNamespace(state="31.5", attributes={"unit_of_measurement": "°C"}),
        "switch.limits": SimpleNamespace(state="on", attributes={}),
        "sensor.limit": SimpleNamespace(state="2.5", attributes={"unit_of_measurement": "kW"}),
    }
    coord.hass.states.get = states.get
    coord.discharge_lock = True
    coord._last_sent_charge_limit = 2500
    monkeypatch.setattr(ca, "dt_util", SimpleNamespace(now=lambda: NOW, as_utc=lambda d: d.astimezone(UTC)))
    monkeypatch.setattr(coord, "_audit_own_entity", lambda key: f"sensor.{key}")
    monkeypatch.setattr(coord, "_async_audit_stats", AsyncMock(return_value={"sensor.current_soc": {
        NOW - timedelta(hours=4): 63.0}}))

    def rows(*values):
        return [SimpleNamespace(state=v, last_changed=NOW - timedelta(hours=6 - i * 2)) for i, v in enumerate(values)]

    history = {"sensor.phase": rows("idle", "corridor", "idle"), "sensor.dwd": rows("0", "3", "0")}
    monkeypatch.setattr(coord, "_async_audit_history", AsyncMock(side_effect=lambda e, _s: history[e]))
    facts = await coord._async_audit_facts(NOW, {
        "entities": {"limitsOn": "switch.limits", "limitCharge": "sensor.limit"},
        "packs": [{"entities": {"tempMax": "sensor.t"}}],
        "controls": {"general": {"weather": "switch.weather"}},
    })
    assert facts["links"] == {"pv_forecast_sensor": True, "wallbox_plug_entity": False, "storm_warning_sensor": False}
    assert facts["curves"] == {"pv_forecast_sensor": True}
    assert facts["snow_days"] == pytest.approx(3.0)
    assert facts["controls"] == {"weather": True} and facts["temps"] == [31.5]
    assert facts["manual"] == {"force": False, "lock": True, "paused": False}
    assert facts["sent"] == {"failures": 0, "wanted_w": 2500, "device_w": 2500.0}
    assert facts["phase_changes"] == {"count": 2, "days": 0.25}
    assert facts["storm"] == {"count": 1, "days": 0.25, "soc": 63.0}
    assert "geheim" not in str(facts)


@pytest.mark.parametrize(("lang", "even", "span"), [
    ("de", "gerade bei 25 °C.", "zwischen 25 °C und 26 °C."),
    ("en", "currently at 25 °C.", "between 25 °C and 26 °C."),
])
def test_equal_cell_temperatures_read_as_one_value(lang, even, span):
    text = audit_text._Text({"euro": True}, lang, lambda key: None)
    values = {"days_n": 40, "high_pct": 9.0, "low_pct": 11.0, "cold_temp": 24.8, "warm_temp": 25.2}
    assert text._more("soc_time", values).endswith(even)
    assert text._more("soc_time", {**values, "warm_temp": 26.0}).endswith(span)
