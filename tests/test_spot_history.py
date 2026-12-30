"""Tests for Energy-Charts spot history and price-sensor fallback."""
from __future__ import annotations

import json
import os
import sys
import types
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

if "aiohttp" not in sys.modules:
    _aiohttp = types.ModuleType("aiohttp")
    _aiohttp.ClientError = OSError

    class _ClientTimeout:
        def __init__(self, total=None) -> None:
            self.total = total

    _aiohttp.ClientTimeout = _ClientTimeout
    sys.modules["aiohttp"] = _aiohttp

import pytest

_repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

from custom_components.e3dc_maestro import spot_history as sh  # noqa: E402

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")


def _ts(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=UTC)


JUNE_PAYLOAD = {
    "license_info": "CC BY 4.0",
    "unix_seconds": [1748728800 + i * 3600 for i in range(24)],
    "price": [100.0] * 24,
    "unit": "EUR / MWh",
    "deprecated": False,
}


def _payload_for_range(start_d: date, end_d: date, eur_per_kwh: float) -> dict:
    unix: list[int] = []
    prices: list[float] = []
    d = start_d
    while d <= end_d:
        dt0 = datetime(d.year, d.month, d.day, tzinfo=UTC)
        unix.extend(int((dt0 + timedelta(hours=h)).timestamp()) for h in range(24))
        prices.extend([eur_per_kwh * 1000.0] * 24)
        d += timedelta(days=1)
    return {"unix_seconds": unix, "price": prices, "unit": "EUR / MWh"}


def test_parse_energy_charts_hourly_to_kwh():
    parsed = sh.parse_energy_charts(JUNE_PAYLOAD)
    assert len(parsed) == 24
    hour = _ts(2025, 6, 1, 0)
    assert hour in parsed
    assert parsed[hour] == pytest.approx(0.1)


def test_parse_energy_charts_quarters_averaged_to_hour():
    base = 1760479200  # 2025-10-15, 15-min series start in sample API data
    payload = {
        "unix_seconds": [base + i * 900 for i in range(8)],
        "price": [100.0, 200.0, 300.0, 400.0, 10.0, 20.0, 30.0, 40.0],
        "unit": "EUR / MWh",
    }
    parsed = sh.parse_energy_charts(payload)
    assert len(parsed) == 2
    first_hour = datetime.fromtimestamp(base, tz=UTC).replace(
        minute=0, second=0, microsecond=0
    )
    assert parsed[first_hour] == pytest.approx((0.1 + 0.2 + 0.3 + 0.4) / 4)
    second_hour = first_hour + timedelta(hours=1)
    assert parsed[second_hour] == pytest.approx((0.01 + 0.02 + 0.03 + 0.04) / 4)


def test_parse_energy_charts_skips_nulls():
    payload = {
        "unix_seconds": [1748728800, 1748732400, 1748736000],
        "price": [100.0, None, 300.0],
        "unit": "EUR / MWh",
    }
    parsed = sh.parse_energy_charts(payload)
    assert len(parsed) == 2
    assert _ts(2025, 6, 1, 1) not in parsed


def test_parse_energy_charts_unknown_unit_returns_empty():
    payload = dict(JUNE_PAYLOAD)
    payload["unit"] = "USD / MWh"
    assert sh.parse_energy_charts(payload) == {}


@pytest.mark.parametrize(
    ("country", "expected"),
    [(None, "DE-LU"), ("", "DE-LU"), ("de", "DE-LU"), ("AT", "AT"), ("at", "AT")],
)
def test_bidding_zone_for_country(country, expected):
    assert sh.bidding_zone_for_country(country) == expected


@pytest.mark.parametrize(
    ("unit", "factor"),
    [
        ("€/kWh", 1.0),
        ("EUR/kWh", 1.0),
        ("ct/kWh", 0.01),
        ("Cent/kWh", 0.01),
        ("€/MWh", 0.001),
        ("EUR / MWh", 0.001),
        ("USD / MWh", None),
        ("bogus", None),
    ],
)
def test_price_unit_factor(unit, factor):
    assert sh.price_unit_factor(unit) == factor


def test_missing_days_flags_sparse_coverage():
    cached = {_ts(2025, 6, 1, h): 0.1 for h in range(19)}
    missing = sh.missing_days(
        cached, date(2025, 6, 1), date(2025, 6, 3), UTC
    )
    assert missing == [date(2025, 6, 1), date(2025, 6, 2), date(2025, 6, 3)]


def test_missing_days_spring_forward_not_flagged_with_23_local_hours():
    cached: dict[datetime, float] = {}
    day_start = datetime(2025, 3, 29, 23, tzinfo=UTC)
    for i in range(23):
        cached[day_start + timedelta(hours=i)] = 0.1
    missing = sh.missing_days(
        cached, date(2025, 3, 30), date(2025, 3, 30), BERLIN
    )
    assert missing == []


def test_missing_days_dst_fall_has_enough_hours():
    cached = {_ts(2024, 10, 27, h): 0.1 for h in range(24)}
    missing = sh.missing_days(
        cached, date(2024, 10, 27), date(2024, 10, 27), BERLIN
    )
    assert missing == []


def test_month_chunk_ranges_splits_year_boundary():
    chunks = sh._month_chunk_ranges(date(2024, 11, 15), date(2025, 2, 10))
    assert chunks == [
        (date(2024, 11, 15), date(2024, 11, 30)),
        (date(2024, 12, 1), date(2024, 12, 31)),
        (date(2025, 1, 1), date(2025, 1, 31)),
        (date(2025, 2, 1), date(2025, 2, 10)),
    ]


class _FakeResponse:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self._body = body

    async def text(self) -> str:
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _FakeSession:
    def __init__(self, responses: list[tuple[int, str]]) -> None:
        self._responses = list(responses)
        self.calls: list[str] = []

    def get(self, url: str, **kwargs):
        self.calls.append(url)
        status, body = self._responses.pop(0)
        return _FakeResponse(status, body)


class _FakeStore:
    instances: list[_FakeStore] = []
    disk: dict | None = None

    def __init__(self, hass, version: int, key: str) -> None:
        self.hass = hass
        self.version = version
        self.key = key
        _FakeStore.instances.append(self)

    async def async_load(self):
        return _FakeStore.disk

    async def async_save(self, data):
        _FakeStore.disk = data


async def _async_noop(*_args, **_kwargs):
    return None


@pytest.fixture
def ha_env(monkeypatch):
    _FakeStore.instances = []
    _FakeStore.disk = None
    session_holder: dict[str, _FakeSession] = {}

    def _session(_hass):
        return session_holder["session"]

    monkeypatch.setattr(
        sys.modules["homeassistant.helpers.storage"],
        "Store",
        _FakeStore,
        raising=False,
    )
    monkeypatch.setattr(
        sys.modules["homeassistant.helpers.aiohttp_client"],
        "async_get_clientsession",
        _session,
        raising=False,
    )

    class _Recorder:
        async def async_add_executor_job(self, fn, *args):
            return fn(*args)

    rec = sys.modules["homeassistant.components.recorder"]
    monkeypatch.setattr(rec, "get_instance", lambda _h: _Recorder(), raising=False)

    hass = SimpleNamespace(states=SimpleNamespace(get=lambda _e: None))
    return SimpleNamespace(hass=hass, session_holder=session_holder)


@pytest.mark.asyncio
async def test_async_fetch_range_chunks_and_merges(ha_env, monkeypatch):
    body_a = json.dumps(_payload_for_range(date(2025, 5, 30), date(2025, 5, 31), 0.1))
    body_b = json.dumps(_payload_for_range(date(2025, 6, 1), date(2025, 6, 2), 0.05))
    sess = _FakeSession([(200, body_a), (200, body_b)])
    ha_env.session_holder["session"] = sess
    monkeypatch.setattr(sh.asyncio, "sleep", _async_noop)

    out = await sh.async_fetch_range(
        ha_env.hass,
        "DE-LU",
        date(2025, 5, 30),
        date(2025, 6, 2),
    )
    assert len(sess.calls) == 2
    assert "start=2025-05-30" in sess.calls[0]
    assert "start=2025-06-01" in sess.calls[1]
    assert len(out) == 96
    assert out[_ts(2025, 5, 30, 0)] == pytest.approx(0.1)
    assert out[_ts(2025, 6, 1, 0)] == pytest.approx(0.05)


@pytest.mark.asyncio
async def test_async_fetch_range_http_error(ha_env, monkeypatch):
    ha_env.session_holder["session"] = _FakeSession([(503, "busy")] * sh.MAX_FETCH_ATTEMPTS)
    monkeypatch.setattr(sh.asyncio, "sleep", _async_noop)
    with pytest.raises(sh.SpotHistoryError, match="HTTP 503"):
        await sh.async_fetch_range(
            ha_env.hass, "DE-LU", date(2025, 6, 1), date(2025, 6, 1)
        )


@pytest.mark.asyncio
async def test_async_fetch_range_retries_429(ha_env, monkeypatch):
    body = json.dumps(JUNE_PAYLOAD)
    sess = _FakeSession([(429, "slow down"), (200, body)])
    ha_env.session_holder["session"] = sess
    monkeypatch.setattr(sh.asyncio, "sleep", _async_noop)
    out = await sh.async_fetch_range(
        ha_env.hass, "DE-LU", date(2025, 6, 1), date(2025, 6, 1)
    )
    assert len(sess.calls) == 2
    assert len(out) == 24


@pytest.mark.asyncio
async def test_async_ensure_range_keeps_finished_months(ha_env, monkeypatch):
    june = json.dumps(_payload_for_range(date(2025, 6, 1), date(2025, 6, 1), 0.1))
    ha_env.session_holder["session"] = _FakeSession(
        [(200, june), *([(429, "slow")] * sh.MAX_FETCH_ATTEMPTS)]
    )
    monkeypatch.setattr(sh.asyncio, "sleep", _async_noop)
    with pytest.raises(sh.SpotHistoryError, match="HTTP 429"):
        await sh.async_ensure_range(
            ha_env.hass,
            "DE-LU",
            date(2025, 6, 1),
            date(2025, 7, 1),
        )
    assert _FakeStore.disk is not None
    assert len(_FakeStore.disk["DE-LU"]) == 24


@pytest.mark.asyncio
async def test_async_ensure_range_fetches_missing_and_persists(ha_env, monkeypatch):
    fetched_body = json.dumps(JUNE_PAYLOAD)
    ha_env.session_holder["session"] = _FakeSession([(200, fetched_body)])
    monkeypatch.setattr(sh.asyncio, "sleep", _async_noop)

    progress: list[tuple[int, int]] = []

    def _progress(done: int, total: int) -> None:
        progress.append((done, total))

    out = await sh.async_ensure_range(
        ha_env.hass,
        "DE-LU",
        date(2025, 6, 1),
        date(2025, 6, 1),
        progress_cb=_progress,
    )
    assert len(out) == 24
    assert progress == [(1, 1)]
    assert _FakeStore.disk is not None
    assert "DE-LU" in _FakeStore.disk
    assert len(_FakeStore.disk["DE-LU"]) == 24

    # Second call uses cache only (no extra HTTP)
    ha_env.session_holder["session"] = _FakeSession([])
    out2 = await sh.async_ensure_range(
        ha_env.hass,
        "DE-LU",
        date(2025, 6, 1),
        date(2025, 6, 1),
    )
    assert len(out2) == 24
    assert ha_env.session_holder["session"].calls == []


def test_trim_zone_hours_keeps_recent_window():
    hours: dict[str, float] = {}
    start = datetime(2024, 1, 1, tzinfo=UTC)
    for i in range(500):
        dt = start + timedelta(days=i)
        hours[dt.isoformat()] = 0.2
    trimmed = sh._trim_zone_hours(hours)
    oldest = min(datetime.fromisoformat(k) for k in trimmed)
    newest = max(datetime.fromisoformat(k) for k in trimmed)
    assert (newest - oldest).days + 1 <= sh.MAX_CACHED_DAYS


@pytest.mark.parametrize("as_start", [datetime.timestamp, lambda ts: ts], ids=["unix", "datetime"])
@pytest.mark.asyncio
async def test_async_price_sensor_history_converts_mean_to_eur_kwh(ha_env, monkeypatch, as_start):
    """Home Assistant liefert ``start`` als Unix-Sekunden (float)."""
    stat = sys.modules["homeassistant.components.recorder.statistics"]

    def during_period(_hass, start, end, statistic_ids, period, units, types):
        assert statistic_ids == {"sensor.price"}
        assert types == {"mean"}
        return {
            "sensor.price": [
                {"start": as_start(_ts(2025, 6, 1, 10)), "mean": 29.5},
                {"start": as_start(_ts(2025, 6, 1, 11)), "mean": None},
            ]
        }

    monkeypatch.setattr(stat, "statistics_during_period", during_period, raising=False)

    state = SimpleNamespace(attributes={"unit_of_measurement": "ct/kWh"})
    ha_env.hass.states = SimpleNamespace(get=lambda eid: state)

    out = await sh.async_price_sensor_history(
        ha_env.hass,
        "sensor.price",
        _ts(2025, 6, 1, 0),
        _ts(2025, 6, 2, 0),
    )
    assert out[_ts(2025, 6, 1, 10)] == pytest.approx(0.295)
    assert _ts(2025, 6, 1, 11) not in out


@pytest.mark.asyncio
async def test_async_load_cached_roundtrip(ha_env):
    _FakeStore.disk = {
        "DE-LU": {_ts(2025, 6, 1, 5).isoformat(): 0.07},
    }
    loaded = await sh.async_load_cached(ha_env.hass, "DE-LU")
    assert loaded[_ts(2025, 6, 1, 5)] == pytest.approx(0.07)