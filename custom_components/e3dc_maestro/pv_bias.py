"""PV forecast bias correction – pure logic (no Home Assistant imports)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass
class HourAccumulator:
    hour_start: datetime
    actual_wh: float = 0.0
    forecast_wh: float = 0.0
    covered_s: float = 0.0
    excluded: bool = False


def _utc_hour_start(when: datetime) -> datetime:
    utc = when.astimezone(timezone.utc)
    return utc.replace(minute=0, second=0, microsecond=0)


def add_sample(
    acc: HourAccumulator | None,
    *,
    now_utc: datetime,
    dt_s: float,
    pv_w: float,
    forecast_w: float,
    excluded: bool,
) -> tuple[HourAccumulator | None, HourAccumulator | None]:
    """Accumulate a control-tick sample. Returns (finished_acc or None, current_acc)."""
    if dt_s <= 0 or dt_s > 600:
        return (None, acc)
    now_utc = now_utc.astimezone(timezone.utc)
    hour_start = _utc_hour_start(now_utc)
    finished: HourAccumulator | None = None

    if acc is None:
        acc = HourAccumulator(hour_start=hour_start)
    elif acc.hour_start != hour_start:
        finished = acc
        acc = HourAccumulator(hour_start=hour_start)

    acc.actual_wh += float(pv_w) * dt_s / 3600.0
    acc.forecast_wh += float(forecast_w) * dt_s / 3600.0
    acc.covered_s += dt_s
    acc.excluded = acc.excluded or excluded
    return (finished, acc)


def hour_sample_from_accumulator(acc: HourAccumulator) -> dict[str, Any] | None:
    """Turn a finished hour into a stored sample, or drop it."""
    if acc.covered_s < 0.9 * 3600:
        return None
    if acc.excluded:
        return None
    if acc.forecast_wh < 200:
        return None
    return {
        "start": acc.hour_start.isoformat(),
        "hour": acc.hour_start.hour,
        "actual_wh": acc.actual_wh,
        "forecast_wh": acc.forecast_wh,
    }


def prune(samples: list[dict[str, Any]], now_utc: datetime, keep_days: int = 30) -> list[dict[str, Any]]:
    cutoff = now_utc.astimezone(timezone.utc) - timedelta(days=keep_days)
    out: list[dict[str, Any]] = []
    for s in samples:
        start = _parse_start(s.get("start"))
        if start is None or start < cutoff:
            continue
        out.append(s)
    return out


def _parse_start(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _in_window(start: datetime, now_utc: datetime, window_days: int) -> bool:
    cutoff = now_utc.astimezone(timezone.utc) - timedelta(days=window_days)
    return start >= cutoff


def _clamp_factor(ratio: float, lo: float, hi: float) -> float:
    if ratio <= 0:
        return 1.0
    return max(lo, min(hi, ratio))


def hourly_factors(
    samples: list[dict[str, Any]],
    now_utc: datetime,
    *,
    window_days: int = 21,
    min_samples: int = 7,
    lo: float = 0.6,
    hi: float = 1.4,
) -> list[float]:
    """Per-UTC-hour correction factors (24 values)."""
    now_utc = now_utc.astimezone(timezone.utc)
    by_hour: list[list[dict[str, Any]]] = [[] for _ in range(24)]
    pool: list[dict[str, Any]] = []
    for s in samples:
        start = _parse_start(s.get("start"))
        if start is None or not _in_window(start, now_utc, window_days):
            continue
        pool.append(s)
        h = int(s.get("hour", start.hour)) % 24
        by_hour[h].append(s)

    def _ratio(rows: list[dict[str, Any]]) -> float:
        fa = sum(float(r["forecast_wh"]) for r in rows)
        if fa <= 0:
            return 1.0
        aa = sum(float(r["actual_wh"]) for r in rows)
        return _clamp_factor(aa / fa, lo, hi)

    fallback = _ratio(pool) if len(pool) >= 20 else 1.0
    return [
        _ratio(by_hour[h]) if len(by_hour[h]) >= min_samples else fallback
        for h in range(24)
    ]


def scale_profile(profile: list[float] | None, factors: list[float]) -> list[float] | None:
    if profile is None:
        return None
    n = len(profile)
    if n == 0:
        return profile
    return [float(w) * factors[(i * 24) // n] for i, w in enumerate(profile)]


def weighted_factor(
    profile: list[float] | None,
    factors: list[float],
    *,
    from_utc: datetime | None = None,
) -> float:
    if not profile:
        return 1.0
    n = len(profile)
    minutes_per_slot = 1440.0 / n
    day_start: datetime | None = None
    from_hour: datetime | None = None
    if from_utc is not None:
        from_utc = from_utc.astimezone(timezone.utc)
        day_start = from_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        from_hour = _utc_hour_start(from_utc)
    num = 0.0
    den = 0.0
    for i, w in enumerate(profile):
        w = float(w)
        if w <= 0:
            continue
        if from_hour is not None and day_start is not None:
            slot_start = day_start + timedelta(minutes=i * minutes_per_slot)
            if slot_start < from_hour:
                continue
        f = factors[(i * 24) // n]
        num += w * f
        den += w
    if den <= 0:
        return 1.0
    return num / den


def accuracy(
    samples: list[dict[str, Any]],
    now_utc: datetime,
    *,
    eval_days: int = 14,
    window_days: int = 21,
    min_samples: int = 7,
) -> dict[str, Any]:
    """WAPE over recent samples; corrected path uses no future leakage."""
    now_utc = now_utc.astimezone(timezone.utc)
    eval_cutoff = now_utc - timedelta(days=eval_days)
    eval_rows: list[dict[str, Any]] = []
    for s in samples:
        start = _parse_start(s.get("start"))
        if start is None or start < eval_cutoff:
            continue
        eval_rows.append({**s, "_start": start})

    if not eval_rows:
        return {"wape_raw": None, "wape_corrected": None, "samples": 0}

    sum_a_raw = 0.0
    err_raw = 0.0
    sum_a_corr = 0.0
    err_corr = 0.0

    factors_by_day: dict[datetime, list[float]] = {}
    for row in eval_rows:
        a = float(row["actual_wh"])
        f = float(row["forecast_wh"])
        start: datetime = row["_start"]
        sum_a_raw += a
        err_raw += abs(a - f)
        day0 = start.replace(hour=0, minute=0, second=0, microsecond=0)
        factors = factors_by_day.get(day0)
        if factors is None:
            train = [
                s
                for s in samples
                if (st := _parse_start(s.get("start"))) is not None and st < day0
            ]
            factors = hourly_factors(
                train, day0, window_days=window_days, min_samples=min_samples
            )
            factors_by_day[day0] = factors
        h = int(row.get("hour", start.hour)) % 24
        f_corr = f * factors[h]
        sum_a_corr += a
        err_corr += abs(a - f_corr)

    wape_raw = round(err_raw / sum_a_raw * 100.0, 1) if sum_a_raw > 0 else None
    wape_corr = round(err_corr / sum_a_corr * 100.0, 1) if sum_a_corr > 0 else None
    return {
        "wape_raw": wape_raw,
        "wape_corrected": wape_corr,
        "samples": len(eval_rows),
    }


def pooled_display_factor(
    samples: list[dict[str, Any]],
    now_utc: datetime,
    *,
    window_days: int = 21,
    min_pool: int = 20,
    lo: float = 0.6,
    hi: float = 1.4,
) -> float | None:
    """Pooled factor for the diagnostic sensor (None if not enough data)."""
    now_utc = now_utc.astimezone(timezone.utc)
    pool: list[dict[str, Any]] = []
    for s in samples:
        start = _parse_start(s.get("start"))
        if start is None or not _in_window(start, now_utc, window_days):
            continue
        pool.append(s)
    if len(pool) < min_pool:
        return None
    fa = sum(float(r["forecast_wh"]) for r in pool)
    if fa <= 0:
        return None
    aa = sum(float(r["actual_wh"]) for r in pool)
    return round(_clamp_factor(aa / fa, lo, hi), 2)


def distinct_days(samples: list[dict[str, Any]]) -> int:
    days: set[str] = set()
    for s in samples:
        start = _parse_start(s.get("start"))
        if start is not None:
            days.add(start.date().isoformat())
    return len(days)