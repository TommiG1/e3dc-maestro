"""Batteriegesundheit: Entladungen erkennen, Rückblick und Einordnung."""
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.e3dc_maestro import battery_health as bh

T0 = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
GAP = timedelta(seconds=90)
STEP = timedelta(seconds=30)


class Plant:
    """Akku mit fester Kapazität, der ganze Prozent meldet."""

    def __init__(self, capacity=16.0, soc=100.0, counter_factor=1.0):
        self.det = bh.DischargeDetector()
        self.capacity, self.energy = capacity, capacity * soc / 100
        self.now, self.counter, self.factor = T0, 0.0, counter_factor
        self.found = []

    def run(self, watts, minutes, soc=None):
        for _ in range(int(minutes * 2)):
            self.now += STEP
            kwh = watts / 1000 * STEP.total_seconds() / 3600
            self.energy = min(self.capacity, max(0.0, self.energy + kwh))
            self.counter += max(0.0, -kwh) * self.factor
            shown = round(self.energy / self.capacity * 100) if soc is None else soc
            done = self.det.update(self.now, shown, watts, max_gap=GAP,
                                   capacity_kwh=self.capacity, counter_kwh=self.counter)
            if done:
                self.found.append(done)
        return self


def test_full_discharge_is_measured_without_extrapolation():
    plant = Plant().run(0, 5).run(-2000, 480).run(0, 15)
    (m,) = plant.found
    assert (m["kind"], m["source"], m["uncertain"]) == (bh.FULL, bh.LIVE, False)
    assert m["capacity_kwh"] == pytest.approx(16.0, rel=0.005)
    assert m["counter_kwh"] == pytest.approx(16.0, rel=0.005)


def test_partial_from_ninety_and_stop_at_reserve():
    (m,) = Plant(soc=90).run(0, 5).run(-2000, 432).run(0, 15).found
    assert m["kind"] == bh.PARTIAL
    assert m["capacity_kwh"] == pytest.approx(16.0, rel=0.015)
    # Bei 25 % hält eine Reserve, danach lädt die PV.
    (m,) = Plant().run(-2000, 360).run(0, 60).run(3000, 10).found
    assert m["kind"] == bh.PARTIAL
    assert m["capacity_kwh"] == pytest.approx(16.0, rel=0.015)


def test_charging_never_counts_and_shallow_swings_are_ignored():
    assert Plant(soc=0).run(3000, 330).found == []
    assert Plant().run(-2000, 240).run(3000, 30).found == []


def test_interim_charge_ends_the_run():
    plant = Plant().run(-2000, 120).run(3000, 5).run(-2000, 367.5).run(0, 15)
    assert [m["kind"] for m in plant.found] == [bh.PARTIAL]
    assert all(m["capacity_kwh"] == pytest.approx(16.0, rel=0.02) for m in plant.found)


def test_small_interim_charge_keeps_a_full_measurement():
    # 100 Wh bei 16 kWh: unter 1 %, und die Zwischenladung wird abgezogen.
    (m,) = Plant().run(-2000, 420).run(2000, 3).run(-2000, 63).run(0, 15).found
    assert (m["kind"], m["charged_kwh"]) == (bh.FULL, 0.1)
    assert m["capacity_kwh"] == pytest.approx(16.0, rel=0.005)
    # Auch früh in der Entladung, wenn erst 2 kWh entnommen sind.
    (m,) = Plant().run(-2000, 60).run(2000, 3).run(-2000, 423).run(0, 15).found
    assert m["kind"] == bh.FULL
    # 200 Wh sind mehr als 1 %.
    found = Plant().run(-2000, 420).run(2000, 6).run(-2000, 66).run(0, 15).found
    assert [m["kind"] for m in found] == [bh.PARTIAL]


def test_gap_dropout_and_missing_values_invalidate():
    plant = Plant().run(-2000, 300)
    plant.now += timedelta(minutes=10)
    assert plant.run(-2000, 180).run(0, 15).found == []
    assert Plant().run(-2000, 120).run(0, 15, soc=0).found == []
    det = bh.DischargeDetector()
    det.update(T0, 100, -2000, max_gap=GAP)
    det.update(T0 + STEP, None, -2000, max_gap=GAP)
    assert det.depth == 0


def test_counter_survives_midnight_and_marks_mismatch():
    plant = Plant().run(-2000, 200)
    plant.counter = 0.0
    (m,) = plant.run(-2000, 280).run(0, 15).found
    assert m["uncertain"] is False
    (m,) = Plant(counter_factor=1.05).run(-2000, 480).run(0, 15).found
    assert m["uncertain"] is True


def _hours(rows):
    return [
        bh.HourRow(T0 + timedelta(hours=n), low, high, charged, discharged)
        for n, (low, high, charged, discharged) in enumerate(rows)
    ]


# Stundenwerte einer echten Anlage, 8. Dezember 2026 ab 12 Uhr.
REAL = [
    (89, 90, 0.050, 0.041), (86, 90, 0.056, 0.042), (68, 86, 0, 2.690), (53, 68, 0, 2.290),
    (41, 53, 0, 1.897), (21, 41, 0, 2.480), (2, 21, 0, 2.862), (0, 2, 0, 1.062),
    (0, 0, 0, 0.005), (0, 0, 0, 0.005), (0, 42, 4.461, 0.002), (42, 70, 6.230, 0.009),
]


def test_history_finds_the_real_discharge():
    (m,) = bh.measurements_from_hours(_hours(REAL), 17.0)
    assert (m["kind"], m["source"], m["start_soc"], m["end_soc"]) == (bh.PARTIAL, bh.STATISTICS, 90, 0)
    assert m["capacity_kwh"] == pytest.approx(14.7, abs=0.1)


def test_history_rejects_dropouts_and_gaps():
    dropout = [(77, 77, 0, 0.1), (0, 77, 0, 0.5), (69, 77, 0, 0.5)]
    assert bh.measurements_from_hours(_hours(dropout), 17.0) == []
    deep = [(70, 100, 0, 5.0), (40, 70, 0, 5.0), (0, 40, 0, 1.5), (30, 31, 0, 1.0)]
    assert bh.measurements_from_hours(_hours(deep), 17.0) == []
    rows = _hours(REAL)
    assert bh.measurements_from_hours(rows[:4] + rows[5:], 17.0) == []


# Ausreißer einer echten Anlage aus dem Frühjahr 2024.
LATE_COUNTER = [
    (70, 81, 0.656, 0.222), (46, 70, 0.022, 5.486), (40, 46, 0, 0.739), (34, 40, 0, 0.873),
    (28, 34, 0, 0.847), (22, 28, 0, 0.725), (18, 22, 0, 0.703), (14, 18, 0, 0.668), (11, 14, 0, 0.428),
    (8, 11, 0, 0.516), (5, 8, 0, 0.525), (2, 5, 0, 0.58), (0, 2, 0, 0.534), (0, 0, 0, 0.005),
]
DROPOUT_BEFORE_GAP = [
    (93, 97, 0, 0.74), (87, 93, 0, 0.93), (80, 87, 0, 1.25), (74, 80, 0, 0.97), (68, 74, 0, 0.9),
    (62, 68, 0, 0.76), (58, 62, 0, 0.67), (55, 58, 0, 0.42), (52, 55, 0, 0.53), (49, 52, 0, 0.5),
    (46, 49, 0, 0.49), (42, 46, 0, 0.53), (38, 42, 0, 0.58), (0, 38, 0, 0.59),
]


@pytest.mark.parametrize("rows", [LATE_COUNTER, DROPOUT_BEFORE_GAP])
def test_history_rejects_hours_that_do_not_match_the_soc(rows):
    assert bh.measurements_from_hours(_hours(rows), 17.0) == []


def test_new_scan_replaces_old_history_only():
    def old(kwh, n, **extra):
        return _m(kwh, n, source=bh.STATISTICS, **extra)

    known = [old(15, -9), old(18, 1), old(15, 2, excluded=True), _m(15, 3)]
    result = bh.replace_history(known, [old(15.1, 0), old(15.2, 2), old(14, 3)])
    assert [(m["id"], m["capacity_kwh"], m.get("excluded", False)) for m in result] == [
        ("-9", 15, False), ("0", 15.1, False), ("2", 15.2, True), ("3", 15, False),
    ]
    assert bh.replace_history(known, []) == known


def test_hour_rows_need_all_three_series():
    rows = bh.hour_rows(
        [{"start": T0, "min": 1, "max": 2}, {"start": T0 + bh._HOUR, "min": 1, "max": 2}],
        [{"start": T0, "change": -0.1}], [{"start": T0, "change": 2}], lambda v: v,
    )
    assert rows == [bh.HourRow(T0, 1.0, 2.0, 0.0, 2.0)]


def _m(kwh, n=0, **extra):
    start = T0 + timedelta(days=n)
    return {
        "id": str(n), "start": start.isoformat(), "end": (start + bh._HOUR).isoformat(),
        "capacity_kwh": kwh, "kind": bh.FULL, "source": bh.LIVE, **extra,
    }


@pytest.mark.parametrize(
    ("values", "state"),
    [
        ([16.51, 16.14, 16.26], "borderline"),
        ([18.0, 18.1, 18.0], "above"),
        ([14.0, 14.1, 14.0], "below"),
        ([14.0, 14.1], "collecting"),
        ([13.5, 15.0, 16.5], "borderline"),
    ],
)
def test_verdict(values, state):
    result = bh.assess([_m(v, n) for n, v in enumerate(values)], 20.6, 80)
    assert result["state"] == state
    assert result["limit_kwh"] == 16.48


def test_verdict_uses_only_trusted_full_measurements():
    weak = [
        _m(14, 0), _m(14, 1), _m(14, 2, excluded=True), _m(14, 3, uncertain=True),
        _m(14, 4, kind=bh.PARTIAL), _m(14, 5, source=bh.STATISTICS),
    ]
    result = bh.assess(weak, 20.6, 80)
    assert (result["state"], result["missing"]) == ("collecting", 1)
    assert bh.assess(weak, None, 80)["state"] == "no_rating"
    assert bh.assess([], 20.6, 80)["percent"] is None


def test_merge_keeps_known_and_validation_drops_garbage():
    known = [_m(15, 0)]
    merged = bh.merge_measurements(known, [_m(99, 0), _m(14, -2)])
    assert [m["capacity_kwh"] for m in merged] == [14, 15]
    # Ein Rückblick mitten in der Entladung darf die spätere Live-Messung nicht verdrängen.
    rough = [_m(13, 0, source=bh.STATISTICS)]
    assert bh.merge_measurements(rough, known) == known
    assert bh.merge_measurements(known, rough) == known
    assert bh.valid_measurements([_m(15), {"start": "x"}, None, {**_m(1), "capacity_kwh": "nan"}]) == [_m(15)]
    assert bh.valid_measurements("kaputt") == []


def test_settings_are_cleaned():
    assert bh.clean_settings({"rated_kwh": "17.5", "warranty_pct": 70, "warranty_until": "2033-03-29"}) == {
        "rated_kwh": 17.5, "warranty_pct": 70.0, "warranty_until": "2033-03-29",
    }
    assert bh.clean_settings({"rated_kwh": -1, "warranty_pct": 900, "warranty_until": "bald"}) == {
        "rated_kwh": None, "warranty_pct": 80.0, "warranty_until": None,
    }


# ------------------------------------------------------------------ Koordinator


class _Store:
    saved = None

    def __init__(self, data=None, error=None):
        self.data, self.error, self.delayed = data, error, None

    async def async_load(self):
        if self.error:
            raise self.error
        return self.data

    def async_delay_save(self, func, _delay):
        self.delayed = func

    async def async_save(self, data):
        self.saved = data


def _coordinator(store):
    from types import SimpleNamespace

    from custom_components.e3dc_maestro import coordinator_battery_health as cbh

    class Coordinator(cbh.CoordinatorBatteryHealthMixin):
        update_interval = STEP
        _params = SimpleNamespace(battery_capacity_kwh=16.0)
        tasks: list = []
        states = {"sensor.t_min": "14.2", "sensor.t_max": "19.8", "sensor.cycles": "948", "sensor.soh": "86.9"}

        def _create_background_task(self, coro, name):
            coro.close()
            self.tasks.append(name)

        def _log(self, _text):
            pass

        def _audit_plant(self):
            return {"packs": [{
                "entities": {"tempMin": "sensor.t_min", "tempMax": "sensor.t_max", "cycles": "sensor.cycles"},
                "modules": [{"entities": {"sohReported": "sensor.soh"}}],
            }]}

        def _audit_state(self, entity_id):
            return SimpleNamespace(state=self.states[entity_id]) if entity_id in self.states else None

    coord = Coordinator()
    coord.tasks = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cbh, "Store", lambda *_a, **_k: store)
        coord._init_battery_health(None, "x")
    return coord


def _discharge(coord):
    now, energy = T0, 16.0
    for _ in range(990):
        now += STEP
        watts = -2000 if energy > 0 else 0
        energy = max(0.0, energy + watts / 1000 / 120)
        coord._tick_battery_health(now, round(energy / 16 * 100), watts, None)


async def test_live_measurement_is_stored_and_survives_a_restart():
    coord = _coordinator(_Store())
    await coord._async_load_battery_health()
    assert coord.tasks == ["e3dc_maestro_battery_health"]
    _discharge(coord)
    (m,) = coord.battery_health_payload()["measurements"]
    assert (m["kind"], m["cycles"], m["soh"]) == (bh.FULL, 948, 86.9)
    assert (m["temp_min"], m["temp_max"]) == (14.2, 19.8)
    coord.set_battery_health_settings({"rated_kwh": 20, "warranty_pct": 80})
    assert coord.set_battery_health_excluded(m["id"], True) is True
    assert coord.set_battery_health_excluded("fehlt", True) is False

    again = _coordinator(_Store({**coord._health_store.delayed(), "scanned": "2027-01-02"}))
    await again._async_load_battery_health()
    assert again.tasks == []
    payload = again.battery_health_payload()
    assert payload["settings"]["rated_kwh"] == 20
    assert payload["measurements"][0]["excluded"] is True


async def test_failed_load_never_overwrites_the_file():
    store = _Store(error=OSError("kaputt"))
    coord = _coordinator(store)
    await coord._async_load_battery_health()
    _discharge(coord)
    coord.set_battery_health_settings({"rated_kwh": 20})
    await coord._async_save_battery_health()
    assert (store.saved, store.delayed) == (None, None)
    assert coord.battery_health_payload()["loaded"] is False


async def test_scan_adds_history_and_reports_errors():
    coord = _coordinator(_Store())
    await coord._async_load_battery_health()

    async def found():
        return [_m(15, 0)]

    async def broken():
        raise RuntimeError("keine Statistik")

    coord._async_health_history = found
    await coord._async_scan_battery_health()
    await coord._async_scan_battery_health()
    payload = coord.battery_health_payload()
    assert len(payload["measurements"]) == 1
    assert (payload["scanning"], payload["scan_failed"]) == (False, False)
    coord._health_scanned = None
    coord._async_health_history = broken
    await coord._async_scan_battery_health()
    assert coord.battery_health_payload()["scan_failed"] is True
    assert coord._health_scanned is None
