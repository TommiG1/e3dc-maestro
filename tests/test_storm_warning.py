"""DWD Unwetterwarnungen: Parser und Auswahl der aktiven Warnung."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from custom_components.e3dc_maestro.const import (
    CONF_BATTERY_POWER_SENSOR,
    CONF_GRID_POWER_SENSOR,
    CONF_HOUSE_POWER_SENSOR,
    CONF_PV_POWER_SENSOR,
    CONF_SOC_SENSOR,
    CONF_STORM_WARNING_SENSOR,
)
from custom_components.e3dc_maestro.coordinator import E3DCMaestroCoordinator
from custom_components.e3dc_maestro.coordinator_sensors import CoordinatorSensorsMixin
from custom_components.e3dc_maestro.storm_warning import (
    active_storm_warning,
    is_relevant_event,
    parse_dwd_warnings,
)

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=TZ)

SAMPLE_ATTRS = {
    "region_name": "Gemeinde Kümmersbruck",
    "warning_count": 2,
    "warning_1_name": "GLÄTTE",
    "warning_1_type": 84,
    "warning_1_level": 1,
    "warning_1_headline": "Amtliche WARNUNG vor GLÄTTE",
    "warning_1_start": "2026-12-03T17:00:00+00:00",
    "warning_1_end": "2026-12-04T09:00:00+00:00",
    "warning_2_name": "FROST",
    "warning_2_type": 22,
    "warning_2_level": 1,
    "warning_2_start": "2026-12-03T09:00:00+00:00",
    "warning_2_end": "2026-12-04T11:00:00+00:00",
}


def test_parser_sample_glätte_frost_not_active():
    warnings = parse_dwd_warnings(SAMPLE_ATTRS)
    assert len(warnings) == 2
    assert active_storm_warning(warnings, NOW, min_level=3, lead_hours=6) is None


def test_is_relevant_by_code():
    assert is_relevant_event(35, "FOO")
    assert not is_relevant_event(84, "GLÄTTE")
    assert not is_relevant_event(22, "FROST")


def test_is_relevant_name_fallback():
    assert is_relevant_event(None, "SCHWERES GEWITTER")
    assert not is_relevant_event(None, "NEBEL")


def test_level_filter():
    warnings = parse_dwd_warnings(
        {
            "warning_count": 1,
            "warning_1_name": "GEWITTER",
            "warning_1_type": 35,
            "warning_1_level": 2,
            "warning_1_start": "2026-12-03T11:00:00+00:00",
            "warning_1_end": "2026-12-03T20:00:00+00:00",
        }
    )
    assert active_storm_warning(warnings, NOW, min_level=3, lead_hours=6) is None
    assert active_storm_warning(warnings, NOW, min_level=2, lead_hours=6) is not None


def test_lead_time_window():
    warnings = parse_dwd_warnings(
        {
            "warning_count": 1,
            "warning_1_name": "STURM",
            "warning_1_type": 55,
            "warning_1_level": 3,
            "warning_1_start": "2026-12-03T20:00:00+00:00",
            "warning_1_end": "2026-12-04T08:00:00+00:00",
        }
    )
    assert active_storm_warning(warnings, NOW, min_level=3, lead_hours=6) is None
    assert active_storm_warning(warnings, NOW, min_level=3, lead_hours=9) is not None


def test_one_hour_tail_after_end():
    warnings = parse_dwd_warnings(
        {
            "warning_count": 1,
            "warning_1_name": "GEWITTER",
            "warning_1_type": 35,
            "warning_1_level": 3,
            "warning_1_start": "2026-12-03T08:00:00+00:00",
            "warning_1_end": "2026-12-03T11:30:00+00:00",
        }
    )
    inside_tail = datetime(2026, 12, 3, 12, 15, tzinfo=TZ)
    after_tail = datetime(2026, 12, 3, 14, 0, tzinfo=TZ)
    assert active_storm_warning(warnings, inside_tail, min_level=3, lead_hours=0) is not None
    assert active_storm_warning(warnings, after_tail, min_level=3, lead_hours=0) is None


def test_highest_level_earliest_start():
    warnings = parse_dwd_warnings(
        {
            "warning_count": 2,
            "warning_1_name": "GEWITTER",
            "warning_1_type": 35,
            "warning_1_level": 3,
            "warning_1_start": "2026-12-03T10:00:00+00:00",
            "warning_1_end": "2026-12-03T22:00:00+00:00",
            "warning_2_name": "STURM",
            "warning_2_type": 55,
            "warning_2_level": 4,
            "warning_2_start": "2026-12-03T12:00:00+00:00",
            "warning_2_end": "2026-12-03T22:00:00+00:00",
        }
    )
    pick = active_storm_warning(warnings, NOW, min_level=3, lead_hours=6)
    assert pick is not None
    assert pick.name == "STURM"
    assert pick.level == 4


def test_garbage_input_skipped():
    warnings = parse_dwd_warnings(
        {
            "warning_count": 3,
            "warning_1_level": "x",
            "warning_2_name": "GEWITTER",
            "warning_2_type": "bad",
            "warning_2_level": 3,
            "warning_2_start": "not-a-date",
            "warning_3_name": "ORKAN",
            "warning_3_type": 56,
            "warning_3_level": 3,
            "warning_3_start": "2026-12-03T08:00:00+00:00",
            "warning_3_end": "2026-12-03T22:00:00+00:00",
        }
    )
    assert len(warnings) == 2
    assert warnings[-1].name == "ORKAN"


def test_coordinator_read_sensors_sets_storm_warning():
    dwd_id = "sensor.gemeinde_test_aktuelle_warnstufe"

    class State:
        def __init__(self, state: str, attributes: dict):
            self.state = state
            self.attributes = attributes

    states = {
        CONF_SOC_SENSOR: State("50", {}),
        CONF_PV_POWER_SENSOR: State("0", {}),
        CONF_HOUSE_POWER_SENSOR: State("500", {}),
        CONF_GRID_POWER_SENSOR: State("0", {}),
        CONF_BATTERY_POWER_SENSOR: State("0", {}),
        dwd_id: State(
            "2",
            {
                "warning_count": 1,
                "warning_1_name": "SCHWERES GEWITTER",
                "warning_1_type": 35,
                "warning_1_level": 3,
                "warning_1_start": "2026-12-03T08:00:00+00:00",
                "warning_1_end": "2026-12-03T22:00:00+00:00",
            },
        ),
    }

    coordinator = E3DCMaestroCoordinator.__new__(E3DCMaestroCoordinator)
    coordinator.hass = type(
        "H",
        (),
        {"states": type("S", (), {"get": lambda _s, eid: states.get(eid)})()},
    )()
    coordinator._params = type(
        "P",
        (),
        {
            "storm_min_level": 3,
            "storm_lead_hours": 6,
            "low_yield_priority_enabled": False,
            "forward_looking_enabled": False,
            "low_slot_forecast_based": False,
        },
    )()
    coordinator._low_yield_latch_date = None
    coordinator._low_yield_stats_peak_kwh = None
    coordinator._low_yield_today_kwh = None
    coordinator._consumption_stats = None
    coordinator._pv_stats = None

    opts = {
        CONF_SOC_SENSOR: CONF_SOC_SENSOR,
        CONF_PV_POWER_SENSOR: CONF_PV_POWER_SENSOR,
        CONF_HOUSE_POWER_SENSOR: CONF_HOUSE_POWER_SENSOR,
        CONF_GRID_POWER_SENSOR: CONF_GRID_POWER_SENSOR,
        CONF_BATTERY_POWER_SENSOR: CONF_BATTERY_POWER_SENSOR,
        CONF_STORM_WARNING_SENSOR: dwd_id,
    }

    from unittest.mock import patch

    with (
        patch(
            "custom_components.e3dc_maestro.coordinator_sensors.dt_util.now",
            return_value=NOW,
        ),
        patch.object(coordinator, "_resolve_low_yield_inputs", return_value=(None, None)),
        patch.object(coordinator, "_read_pv_produced_today_kwh", return_value=None),
    ):
        state = CoordinatorSensorsMixin._read_sensors(coordinator, opts)

    assert state.storm_warning == "SCHWERES GEWITTER"
    assert coordinator.storm_warning_info is not None
    assert coordinator.storm_warning_info.level == 3