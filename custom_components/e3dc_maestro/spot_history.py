"""Day-ahead spot price history (Energy-Charts) and price-sensor fallback."""
from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

ENERGY_CHARTS_PRICE_URL = "https://api.energy-charts.info/price"
STORAGE_KEY = "e3dc_maestro.spot_history"
STORAGE_VERSION = 1
MAX_CACHED_DAYS = 400
FETCH_TIMEOUT_S = 30
CHUNK_PAUSE_S = 0.35
MIN_HOURS_PER_DAY = 20
UTC = timezone.utc


class SpotHistoryError(Exception):
    """Energy-Charts fetch or parse failure."""


def bidding_zone_for_country(country: str | None) -> str:
    """Map a country code to an Energy-Charts bidding zone."""
    if country and country.strip().upper() == "AT":
        return "AT"
    return "DE-LU"


def price_unit_factor(unit: str) -> float | None:
    """Return multiplier to convert a sensor reading into EUR/kWh."""
    if not unit:
        return None
    raw = unit.strip()
    lower = raw.lower().replace(" ", "")
    per_kwh = "/kwh" in lower or "kwh" in lower and "mwh" not in lower
    per_mwh = "/mwh" in lower or "mwh" in lower

    is_cent = lower.startswith("ct") or lower.startswith("cent") or "/ct" in lower
    is_eur = (
        "€" in raw
        or lower.startswith("eur")
        or "/eur" in lower
        or lower.endswith("eur")
    )

    if not is_eur and not is_cent:
        return None
    if per_mwh:
        return 0.001 if not is_cent else 0.00001
    if per_kwh or (is_eur or is_cent):
        return 0.01 if is_cent else 1.0
    return None


def _energy_charts_price_factor(unit: str) -> float | None:
    """Convert Energy-Charts ``unit`` field to EUR/kWh multiplier."""
    if not unit:
        return 0.001
    compact = unit.strip().upper().replace(" ", "")
    if "MWH" in compact and ("EUR" in compact or "€" in unit):
        return 0.001
    if "KWH" in compact and ("EUR" in compact or "€" in unit):
        return 1.0
    return price_unit_factor(unit)


def parse_energy_charts(payload: Mapping[str, Any] | Any) -> dict[datetime, float]:
    """Parse Energy-Charts ``/price`` JSON into UTC hour starts (EUR/kWh net spot)."""
    if not isinstance(payload, Mapping):
        return {}
    unix_list = payload.get("unix_seconds")
    price_list = payload.get("price")
    if not isinstance(unix_list, list) or not isinstance(price_list, list):
        return {}
    unit = str(payload.get("unit") or "EUR / MWh")
    factor = _energy_charts_price_factor(unit)
    if factor is None:
        return {}

    buckets: dict[datetime, list[float]] = defaultdict(list)
    for ts, price in zip(unix_list, price_list, strict=False):
        if price is None:
            continue
        try:
            value = float(price) * factor
        except (TypeError, ValueError):
            continue
        try:
            ts_i = int(ts)
        except (TypeError, ValueError):
            continue
        hour = datetime.fromtimestamp(ts_i, tz=UTC).replace(
            minute=0, second=0, microsecond=0
        )
        buckets[hour].append(value)

    return {hour: sum(vals) / len(vals) for hour, vals in buckets.items()}


def missing_days(
    cached: Mapping[datetime, float],
    start: date,
    end: date,
    tz: timezone | Any,
) -> list[date]:
    """Return calendar days in ``[start, end]`` with fewer than 20 hourly values."""
    if start > end:
        return []
    counts: dict[date, int] = {}
    d = start
    while d <= end:
        counts[d] = 0
        d += timedelta(days=1)

    for hour_start in cached:
        if hour_start.tzinfo is None:
            hour_start = hour_start.replace(tzinfo=UTC)
        local_day = hour_start.astimezone(tz).date()
        if local_day in counts:
            counts[local_day] += 1

    return [day for day, n in counts.items() if n < MIN_HOURS_PER_DAY]


def _month_chunk_ranges(start: date, end: date) -> list[tuple[date, date]]:
    if start > end:
        return []
    chunks: list[tuple[date, date]] = []
    cur = start
    while cur <= end:
        if cur.month == 12:
            month_last = date(cur.year, 12, 31)
        else:
            month_last = date(cur.year, cur.month + 1, 1) - timedelta(days=1)
        chunk_end = min(end, month_last)
        chunks.append((cur, chunk_end))
        cur = chunk_end + timedelta(days=1)
    return chunks


def _hours_to_storage(hours: Mapping[datetime, float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for dt, price in hours.items():
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        else:
            dt = dt.astimezone(UTC)
        key = dt.replace(minute=0, second=0, microsecond=0).isoformat()
        out[key] = float(price)
    return out


def _storage_to_hours(blob: Mapping[str, float] | None) -> dict[datetime, float]:
    if not blob:
        return {}
    out: dict[datetime, float] = {}
    for key, price in blob.items():
        try:
            dt = datetime.fromisoformat(key)
        except (TypeError, ValueError):
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        out[dt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)] = float(
            price
        )
    return out


def _trim_zone_hours(hours: dict[str, float]) -> dict[str, float]:
    if not hours:
        return hours
    parsed = sorted(
        (datetime.fromisoformat(k), v)
        for k, v in hours.items()
        if isinstance(k, str)
    )
    if not parsed:
        return hours
    newest = parsed[-1][0]
    if newest.tzinfo is None:
        newest = newest.replace(tzinfo=UTC)
    cutoff_date = (newest - timedelta(days=MAX_CACHED_DAYS - 1)).date()
    return {dt.isoformat(): val for dt, val in parsed if dt.date() >= cutoff_date}


def _filter_hours(
    hours: Mapping[datetime, float],
    start: date,
    end: date,
    tz: timezone | Any,
) -> dict[datetime, float]:
    out: dict[datetime, float] = {}
    for dt, price in hours.items():
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        local_day = dt.astimezone(tz).date()
        if start <= local_day <= end:
            out[dt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)] = price
    return out


def _missing_contiguous_ranges(days: list[date]) -> list[tuple[date, date]]:
    if not days:
        return []
    ordered = sorted(days)
    ranges: list[tuple[date, date]] = []
    range_start = ordered[0]
    prev = ordered[0]
    for day in ordered[1:]:
        if day == prev + timedelta(days=1):
            prev = day
            continue
        ranges.append((range_start, prev))
        range_start = day
        prev = day
    ranges.append((range_start, prev))
    return ranges


async def async_fetch_range(
    hass: HomeAssistant,
    bzn: str,
    start: date,
    end: date,
) -> dict[datetime, float]:
    """Fetch day-ahead prices for an inclusive date range (chunked by month)."""
    from aiohttp import ClientError, ClientTimeout
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    if start > end:
        return {}

    session = async_get_clientsession(hass)
    timeout = ClientTimeout(total=FETCH_TIMEOUT_S)
    merged: dict[datetime, float] = {}

    chunks = _month_chunk_ranges(start, end)
    for idx, (chunk_start, chunk_end) in enumerate(chunks):
        if idx > 0:
            await asyncio.sleep(CHUNK_PAUSE_S)
        url = (
            f"{ENERGY_CHARTS_PRICE_URL}?bzn={quote(bzn)}"
            f"&start={chunk_start.isoformat()}&end={chunk_end.isoformat()}"
        )
        try:
            async with session.get(url, timeout=timeout) as response:
                body = await response.text()
                if response.status != 200:
                    raise SpotHistoryError(
                        f"Energy-Charts HTTP {response.status} for {chunk_start}..{chunk_end}"
                    )
        except (ClientError, TimeoutError, OSError) as err:
            raise SpotHistoryError(f"Energy-Charts request failed: {err}") from err

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as err:
            raise SpotHistoryError("Energy-Charts response is not JSON") from err

        parsed = parse_energy_charts(payload)
        if not parsed:
            raise SpotHistoryError(
                f"Energy-Charts returned no usable prices for {chunk_start}..{chunk_end}"
            )
        merged.update(parsed)

    return merged


def _spot_store(hass: HomeAssistant) -> Any:
    from homeassistant.helpers.storage import Store

    return Store(hass, STORAGE_VERSION, STORAGE_KEY)


async def async_load_cached(
    hass: HomeAssistant,
    bzn: str,
) -> dict[datetime, float]:
    """Load cached hourly net spot prices for a bidding zone."""
    store = _spot_store(hass)
    data = await store.async_load() or {}
    zone = data.get(bzn) if isinstance(data, dict) else None
    return _storage_to_hours(zone if isinstance(zone, dict) else None)


async def async_ensure_range(
    hass: HomeAssistant,
    bzn: str,
    start: date,
    end: date,
    progress_cb: Callable[[int, int], None] | None = None,
) -> dict[datetime, float]:
    """Return cached prices for ``start..end``, fetching and storing missing days."""
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Berlin")

    cached = await async_load_cached(hass, bzn)
    missing = missing_days(cached, start, end, tz)
    total = len(missing)
    done = 0

    for range_start, range_end in _missing_contiguous_ranges(missing):
        fetched = await async_fetch_range(hass, bzn, range_start, range_end)
        cached.update(fetched)
        span_days = (range_end - range_start).days + 1
        done += span_days
        if progress_cb is not None:
            progress_cb(min(done, total), total)

    if missing:
        store = _spot_store(hass)
        data = await store.async_load() or {}
        if not isinstance(data, dict):
            data = {}
        data[bzn] = _trim_zone_hours(_hours_to_storage(cached))
        await store.async_save(data)

    return _filter_hours(cached, start, end, tz)


async def async_price_sensor_history(
    hass: HomeAssistant,
    entity_id: str,
    start: datetime,
    end: datetime,
) -> dict[datetime, float]:
    """Hourly mean prices from recorder long-term statistics.

    Values reflect the configured price sensor as stored in HA (typically gross
    end-customer prices including taxes and surcharges), converted to EUR/kWh.
    """
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    state = hass.states.get(entity_id)
    unit = ""
    if state is not None:
        unit = str(state.attributes.get("unit_of_measurement") or "")
    factor = price_unit_factor(unit)
    if factor is None:
        _LOGGER.warning(
            "Spot history: unknown price unit %r on %s", unit, entity_id
        )
        return {}

    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)

    try:
        raw = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            start,
            end,
            {entity_id},
            "hour",
            None,
            {"mean"},
        )
    except Exception as err:
        _LOGGER.warning(
            "Spot history: recorder query failed for %s: %s", entity_id, err
        )
        return {}

    rows = (raw or {}).get(entity_id) or []
    out: dict[datetime, float] = {}
    for row in rows:
        mean = row.get("mean")
        if mean is None:
            continue
        try:
            value = float(mean) * factor
        except (TypeError, ValueError):
            continue
        ts = row.get("start")
        if not isinstance(ts, datetime):
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        hour = ts.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        out[hour] = value
    return out