"""DWD Unwetterwarnungen: parse sensor attributes and pick an active storm warning."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

_NAME_KEYWORDS = (
    "GEWITTER",
    "STURM",
    "ORKAN",
    "SCHNEE",
    "GLATTEIS",
    "EISREGEN",
    "LEITERSEIL",
)


def _parse_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_dt(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


@dataclass(frozen=True)
class ParsedWarning:
    name: str
    event_code: int | None
    level: int
    start: datetime | None
    end: datetime | None
    headline: str | None


def parse_dwd_warnings(attrs: dict[str, Any] | None) -> list[ParsedWarning]:
    """Read flat ``warning_N_*`` keys from one DWD sensor's attributes."""
    if not attrs:
        return []
    count = _parse_int(attrs.get("warning_count"))
    if count is None or count <= 0:
        return []
    out: list[ParsedWarning] = []
    for i in range(1, count + 1):
        prefix = f"warning_{i}_"
        level = _parse_int(attrs.get(f"{prefix}level"))
        if level is None:
            continue
        name_raw = attrs.get(f"{prefix}name")
        name = name_raw.strip() if isinstance(name_raw, str) else ""
        code = _parse_int(attrs.get(f"{prefix}type"))
        headline_raw = attrs.get(f"{prefix}headline")
        headline = headline_raw.strip() if isinstance(headline_raw, str) and headline_raw.strip() else None
        out.append(
            ParsedWarning(
                name=name,
                event_code=code,
                level=level,
                start=_parse_dt(attrs.get(f"{prefix}start")),
                end=_parse_dt(attrs.get(f"{prefix}end")),
                headline=headline,
            )
        )
    return out


def _code_relevant(code: int) -> bool:
    if 31 <= code <= 49:
        return True
    if 90 <= code <= 96:
        return True
    if 51 <= code <= 58:
        return True
    if 70 <= code <= 79:
        return True
    if 85 <= code <= 87:
        return True
    return False


def _name_relevant(name: str) -> bool:
    upper = name.upper()
    return any(key in upper for key in _NAME_KEYWORDS)


def is_relevant_event(code: int | None, name: str) -> bool:
    """True for outage-risk events (thunderstorm, storm, heavy snow, black ice)."""
    if code is not None:
        return _code_relevant(code)
    return _name_relevant(name)


def warning_label(warning: ParsedWarning) -> str:
    if warning.name:
        return warning.name
    if warning.headline:
        return warning.headline
    return "Warnung"


def active_storm_warning(
    warnings: list[ParsedWarning],
    now: datetime,
    *,
    min_level: int,
    lead_hours: float,
) -> ParsedWarning | None:
    """Highest-level relevant warning in the lead window; ties → earliest start."""
    if now.tzinfo is None:
        return None
    lead_end = now + timedelta(hours=float(lead_hours))
    candidates: list[ParsedWarning] = []
    for w in warnings:
        if not is_relevant_event(w.event_code, w.name):
            continue
        if w.level < min_level:
            continue
        if w.start is not None and w.start > lead_end:
            continue
        if w.end is not None and now >= w.end + timedelta(hours=1):
            continue
        candidates.append(w)
    if not candidates:
        return None

    def sort_key(w: ParsedWarning) -> tuple[int, float]:
        start_ts = w.start.timestamp() if w.start is not None else float("inf")
        return (-w.level, start_ts)

    return min(candidates, key=sort_key)