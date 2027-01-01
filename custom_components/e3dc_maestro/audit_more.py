"""Audit: Prüfungen der Bereiche 5 bis 11 (Prognose, Tarif, Verbraucher, Akku, Betrieb, Ausbau).

Reines Python. Was nicht in Einstellungen und Stundenwerten steht, sammelt
``coordinator_audit`` in ``AuditInput.facts``. Fehlt ein Wert, heißt das Ergebnis
„Nicht geprüft“ und nennt den Grund.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING, Any

from .audit_base import CHANGE, CHOOSE, HOT_CELL, INFO, OK, SKIPPED, TIDY, YEAR_DAYS, AuditInput
from .audit_base import make_check as _check
from .const import (
    ALL_PHASES,
    DEFAULT_SIZING_ELECTRICITY_PRICE,
    DEFAULT_SIZING_FEED_IN_PRICE,
    GRID_CHARGE_OFF,
    GRID_CHARGE_PLAN_AUTO,
    GRID_CHARGE_PLAN_EXPERT,
    PHASE_CURTAILMENT_GUARD,
    PHASE_FAST_FLOOR,
    PHASE_GRID_CHARGE,
    PHASE_HARD_SOC_LIMIT,
    PHASE_HT_PROTECTION,
    PHASE_IDLE,
    PHASE_MORNING_CAP,
    PHASE_OFF,
    PHASE_PV_DELAY,
    PHASE_SPREADING,
    TARIFF_MODE_DYNAMIC,
)
from .control_engine import hp_in_window, reference_pv_yield_kwh, wallbox_start_surplus_w
from .energy_analysis import tariff_difference
from .grid_charge_justify import JUSTIFIED_GRID_CHARGE_PHASES
from .grid_charge_strategy import current_strategy
from .modul3 import ZONE_ST, ZONES, parse_modul3_profile, zone_at

if TYPE_CHECKING:
    from .battery_sizing import HourlyRecord
    from .year_replay import ReplayDay, YearResult

_CAR_KWH = 0.3          # ab so viel in einer Stunde gilt: das Auto lädt
_MIN_USE_KWH = 50.0
_MIN_JOURNAL_DAYS = 14
FORECAST_KEYS = ("pv_forecast_sensor", "pv_forecast_today_sensor", "tomorrow_pv_sensor", "pv_forecast_sensor_day2")


@dataclass
class _Ctx:
    inp: AuditInput
    days: list[ReplayDay]
    capacity: float
    efficiency: float
    now_run: YearResult | None = None
    scale: float = 1.0
    binding: bool = False
    trusted: bool = False
    effects: Mapping[str, list[dict[str, Any]]] = field(default_factory=dict)
    picked: set[str] = field(default_factory=set)
    year: list[HourlyRecord] = field(default_factory=list)
    before: list[HourlyRecord] = field(default_factory=list)

    @property
    def buy(self) -> float:
        prices = self.inp.prices
        if self.inp.params.tariff_mode == TARIFF_MODE_DYNAMIC and prices:
            return sum(prices.values()) / len(prices)
        return float(self.inp.params.fixed_buy_price)

    @property
    def feed(self) -> float:
        return float(self.inp.params.feed_in_price)

    @property
    def wear(self) -> float:
        """Verschleiß je kWh, die einmal in den Akku und wieder heraus geht."""
        p = self.inp.params
        return max(0.0, p.battery_capex_eur) / (max(100.0, p.battery_total_cycles) * max(1.0, self.capacity))

    def on(self, key: str) -> bool:
        return bool(self.inp.options.get(key)) or getattr(self.inp.params, key, False) is True

    def link(self, key: str) -> bool | None:
        """Ist die eingetragene Entität erreichbar? ``None``, wenn nichts eingetragen ist."""
        return self.inp.facts.get("links", {}).get(key)

    def bad_links(self, *keys: str) -> list[str]:
        return [k for k in keys if self.link(k) is False]


# ---------------------------------------------------------- Bereich 5: Prognose


def _forecast_checks(c: _Ctx) -> list[dict[str, Any]]:
    p, facts, out = c.inp.params, c.inp.facts, []
    bad = c.bad_links(*FORECAST_KEYS, "pv_forecast_sensor_day3")
    missing = [k for k in FORECAST_KEYS if c.link(k) is None]
    # Für morgen nimmt Maestro einen der beiden Sensoren, einer genügt also.
    tomorrow = ("tomorrow_pv_sensor", "pv_forecast_sensor_day2")
    if any(c.link(k) for k in tomorrow):
        missing = [k for k in missing if k not in tomorrow]
    if bad:
        out.append(_check("5.1", CHANGE, "forecast_dead", tuple(bad), names_list=bad))
    elif len(missing) == len(FORECAST_KEYS):
        out.append(_check("5.1", INFO, "forecast_none", FORECAST_KEYS))
    elif missing:
        out.append(_check("5.1", TIDY, "forecast_gaps", tuple(missing), names_list=missing))
    elif not any(facts.get("curves", {}).values()):
        out.append(_check("5.1", INFO, "forecast_no_curve", FORECAST_KEYS))
    else:
        out.append(_check("5.1", OK, "forecast_ok", FORECAST_KEYS))

    keys = ("pv_bias_correction_enabled",)
    acc = facts.get("accuracy") or {}
    raw, corrected = acc.get("wape_raw"), acc.get("wape_corrected")
    if raw is None or corrected is None:
        out.append(_check("5.2", SKIPPED, "accuracy_unknown", keys))
    else:
        used = bool(c.inp.options.get(keys[0]))
        better = raw - corrected
        values = {"raw_pct": raw, "corrected_pct": corrected}
        if not used and better >= 2:
            out.append(_check("5.2", CHANGE, "correction_on", keys, {keys[0]: True}, **values))
        elif used and better <= -2:
            out.append(_check("5.2", CHANGE, "correction_off", keys, {keys[0]: False}, **values))
        else:
            out.append(_check("5.2", OK, "correction_fine" if used else "accuracy_ok", keys, **values))

    keys = ("pv_forecast_enabled", "delay_min_soc", "pv_forecast_safety_factor")
    if not p.pv_forecast_enabled:
        out.append(_check("5.3", OK, "delay_off_binding" if c.binding else "delay_off", keys))
    elif not c.link("pv_forecast_sensor"):
        out.append(_check("5.3", CHANGE, "delay_no_sensor", ("pv_forecast_sensor", "pv_forecast_enabled")))
    elif c.now_run is None:
        out.append(_check("5.3", SKIPPED, "need_history", keys))
    elif not c.binding:
        out.append(_check("5.3", TIDY, "delay_useless", keys, {"pv_forecast_enabled": False}))
    else:
        out.append(_check("5.3", INFO, "delay_on", keys, delay_h=_journal_hours(c, PHASE_PV_DELAY)))

    out += [_low_yield(c), _forward(c), _profile(c)]
    snow = facts.get("snow_days")
    keys = ("pv_snow_since",)
    if snow is None:
        out.append(_check("5.7", OK, "snow_off"))
    elif snow > 7:
        out.append(_check("5.7", CHANGE, "snow_old", keys, days_n=snow))
    else:
        out.append(_check("5.7", INFO, "snow_on", keys, days_n=snow))
    return out


def _low_yield(c: _Ctx) -> dict[str, Any]:
    """Erkannte schwache Tage gegen den echten Ertrag der letzten Wochen."""
    p = c.inp.params
    keys = ("low_yield_priority_enabled", "low_yield_threshold", "low_yield_reference_kwh_per_kwp")
    if not p.low_yield_priority_enabled:
        return _check("5.4", OK, "weak_off", keys)
    totals: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0])
    for sample in c.inp.facts.get("samples") or []:
        try:
            day = datetime.fromisoformat(str(sample["start"])).astimezone(c.inp.tz).date().isoformat()
            forecast, actual = float(sample["forecast_wh"]) / 1000, float(sample["actual_wh"]) / 1000
        except (KeyError, TypeError, ValueError):
            continue
        totals[day][0] += forecast
        totals[day][1] += actual
        totals[day][2] += 1
    today = c.inp.now.astimezone(c.inp.tz).date().isoformat()
    totals.pop(today, None)
    # Ein Tag mit Messlücken sähe wie ein schwacher Tag aus.
    usual = median(t[2] for t in totals.values()) if totals else 0
    totals = {day: t for day, t in totals.items() if t[2] >= 0.75 * usual}
    limit = p.low_yield_threshold * reference_pv_yield_kwh(p, dt=c.inp.now)
    if len(totals) < _MIN_JOURNAL_DAYS or limit <= 0:
        return _check("5.4", SKIPPED, "weak_unknown", keys)
    seen = [actual <= limit for forecast, actual, _ in totals.values() if forecast <= limit]
    missed = sum(actual <= limit < forecast for forecast, actual, _ in totals.values())
    values = {
        "days_n": len(totals), "weak_n": len(seen), "right_n": sum(seen), "missed_n": missed, "limit_kwh": limit,
    }
    if len(seen) >= 0.9 * len(totals):
        return _check("5.4", INFO, "weak_always", keys, **values)
    wrong = len(seen) - sum(seen) + missed
    return _check("5.4", OK if wrong <= 0.25 * len(totals) else INFO, "weak_days", keys, **values)


def _forward(c: _Ctx) -> dict[str, Any]:
    p = c.inp.params
    keys = ("forward_looking_enabled", "forward_looking_max_soc", "charge_target")
    sensor = c.link("tomorrow_pv_sensor") or c.link("pv_forecast_sensor_day2")
    if not p.forward_looking_enabled:
        if p.charge_target < 95 and sensor:
            return _check("5.5", INFO, "forward_possible", keys, target_pct=float(p.charge_target))
        return _check("5.5", OK, "forward_off", keys)
    if not sensor:
        return _check("5.5", CHANGE, "forward_no_sensor", ("tomorrow_pv_sensor",))
    if p.charge_target >= p.forward_looking_max_soc:
        return _check(
            "5.5", TIDY, "forward_useless", keys, {"forward_looking_enabled": False},
            target_pct=float(p.charge_target),
        )
    return _check("5.5", OK, "forward_on", keys, max_pct=float(p.forward_looking_max_soc))


def _profile(c: _Ctx) -> dict[str, Any]:
    """Wie weit der Tagesverbrauch neben dem Mittel der Tage davor liegt."""
    pairs = [
        (sum(d.house_w) / 24, d.house_avg_w) for d in c.days[-90:] if d.data_days >= 7 and d.house_avg_w > 0
    ]
    if len(pairs) < 30:
        return _check("5.6", SKIPPED, "need_history")
    off = sum(abs(real - mean) for real, mean in pairs) / sum(real for real, _ in pairs) * 100
    return _check("5.6", OK if off <= 25 else INFO, "profile_ok" if off <= 25 else "profile_wild", off_pct=off)


# ------------------------------------------------- Bereich 6: Tarif und Netzladung


def _tariff_checks(c: _Ctx) -> list[dict[str, Any]]:
    return [
        _prices(c), _tariff_choice(c), _price_source(c), _modul3(c), _grid_charge(c), _price_plan(c),
        _high_tariff(c), _unjustified(c),
    ]


def _prices(c: _Ctx) -> dict[str, Any]:
    p, opts = c.inp.params, c.inp.options
    keys = ("fixed_buy_price", "feed_in_price")
    dynamic = p.tariff_mode == TARIFF_MODE_DYNAMIC
    if c.buy <= 0:
        return _check("6.1", CHANGE, "price_zero", keys)
    if c.buy <= c.feed:
        return _check("6.1", CHANGE, "price_swapped", keys, buy_ct=c.buy, feed_ct=c.feed)
    if not dynamic and opts.get("price_sensor") and opts.get("dynamic_tariff_enabled"):
        return _check("6.1", INFO, "price_mode_mixed", ("tariff_mode", "price_sensor"))
    sizing = float(opts.get("sizing_electricity_price_eur_kwh") or DEFAULT_SIZING_ELECTRICITY_PRICE)
    sizing_feed = opts.get("sizing_feed_in_price_eur_kwh")
    sizing_feed = DEFAULT_SIZING_FEED_IN_PRICE if sizing_feed is None else float(sizing_feed)
    if not dynamic and (abs(sizing - c.buy) > 0.1 * c.buy or abs(sizing_feed - c.feed) > 0.02):
        return _check(
            "6.1", TIDY, "price_sizing", ("sizing_electricity_price_eur_kwh", "sizing_feed_in_price_eur_kwh"),
            {"sizing_electricity_price_eur_kwh": round(max(0.05, c.buy), 4),
             "sizing_feed_in_price_eur_kwh": round(c.feed, 4)},
            buy_ct=c.buy, feed_ct=c.feed, sizing_ct=sizing, sizing_feed_ct=sizing_feed,
        )
    return _check("6.1", OK, "price_ok", keys, buy_ct=c.buy, feed_ct=c.feed)


def _tariff_choice(c: _Ctx) -> dict[str, Any]:
    diff = tariff_difference(c.inp.facts.get("tariff"))
    if diff is None:
        return _check("6.2", SKIPPED, "tariff_unknown")
    if diff < -20:
        return _check("6.2", INFO, "tariff_cheaper", save_eur=-diff)
    return _check("6.2", OK, "tariff_good")


def _price_source(c: _Ctx) -> dict[str, Any]:
    p, keys = c.inp.params, ("price_sensor",)
    dynamic = p.tariff_mode == TARIFF_MODE_DYNAMIC
    needs = dynamic or (current_strategy(p) != GRID_CHARGE_OFF and p.dynamic_tariff_enabled)
    state = c.link("price_sensor")
    if state is None:
        if needs and not parse_modul3_profile(c.inp.options).enabled:
            return _check("6.3", CHANGE, "source_missing", keys)
        return _check("6.3", OK, "source_unneeded", keys)
    if state is False:
        return _check("6.3", CHANGE, "source_dead", keys)
    if not dynamic or not c.inp.prices:
        return _check("6.3", OK, "source_alive", keys)
    start = c.inp.now - timedelta(days=30)
    recent = [v for h, v in c.inp.prices.items() if h >= start]
    share = min(100.0, len(recent) / (30 * 24) * 100)
    mean = sum(recent) / len(recent) if recent else c.buy
    if recent and mean < 0.15:
        return _check("6.3", CHANGE, "source_net", keys, mean_ct=mean)
    return _check("6.3", OK if share >= 90 else INFO, "source_ok", keys, share_pct=share, mean_ct=mean)


def _modul3(c: _Ctx) -> dict[str, Any]:
    keys = ("modul3_enabled", "modul3_zones", "modul3_vat")
    profile = parse_modul3_profile(c.inp.options)
    if not profile.enabled:
        return _check("6.4", OK, "modul3_off", ("modul3_enabled",))
    empty = [
        z for z in ZONES
        if (zone := profile.zones.get(z)) is None or (zone.price_ct_kwh <= 0 and not zone.quarter_prices)
    ]
    if empty:
        return _check("6.4", CHANGE, "modul3_empty", ("modul3_zones",), zones=empty)
    if profile.vat_rate_percent() <= 0:
        return _check("6.4", INFO, "modul3_net", ("modul3_vat",))
    if not c.year:
        return _check("6.4", SKIPPED, "need_history", keys)
    saved = 0.0
    for r in c.year:
        local = r.timestamp.astimezone(c.inp.tz)
        saved += r.grid_in_kwh * (profile.fee_eur(ZONE_ST, local) - profile.fee_eur(zone_at(local, profile), local))
    code = "modul3_saves" if saved >= 0 else "modul3_costs"
    return _check("6.4", OK if saved >= 0 else INFO, code, keys, amount_yeur=abs(saved) * c.scale)


def _breakeven(c: _Ctx) -> float:
    """So viel billiger muss Netzstrom sein, damit sich Laden auf Vorrat lohnt."""
    return c.buy * (1 - c.efficiency) + c.wear


def _grid_charge(c: _Ctx) -> dict[str, Any]:
    p, strategy = c.inp.params, current_strategy(c.inp.params)
    keys = ("grid_charge_strategy", "low_slot_target_soc", "cheap_threshold", "max_grid_charge_kwh")
    varies = p.tariff_mode == TARIFF_MODE_DYNAMIC or parse_modul3_profile(c.inp.options).enabled
    if strategy == GRID_CHARGE_OFF:
        if varies:
            return _check("6.5", INFO, "grid_possible", keys, gap_ct=_breakeven(c))
        return _check("6.5", OK, "grid_off", keys)
    if strategy in (GRID_CHARGE_PLAN_AUTO, GRID_CHARGE_PLAN_EXPERT):
        return _check("6.5", OK, "grid_plan", keys)
    if p.low_slot_forecast_based:
        return _check("6.5", INFO, "grid_forecast", (*keys, "low_slot_forecast_based"), gap_ct=_breakeven(c),
                      booked_kwh=_journal_grid(c, PHASE_GRID_CHARGE))
    if c.effects.get("6.5") and c.trusted and c.now_run is not None:
        return _check(
            "6.5", CHANGE if "6.5" in c.picked else OK, "charge", keys, effects=c.effects["6.5"],
            intro="grid_slots", kwh=c.now_run.grid_charge_kwh.get(PHASE_GRID_CHARGE, 0.0) * c.scale,
        )
    return _check("6.5", INFO, "grid_unpriced", keys, gap_ct=_breakeven(c), booked_kwh=_journal_grid(c, PHASE_GRID_CHARGE))


def _price_plan(c: _Ctx) -> dict[str, Any]:
    p = c.inp.params
    keys = ("price_plan_active", "price_plan_max_soc", "price_plan_min_spread", "grid_charge_strategy")
    if not p.price_plan_enabled:
        return _check("6.6", OK, "plan_off", ("grid_charge_strategy",))
    result = c.inp.facts.get("tariff") or {}
    current = next((t for t in result.get("tariffs") or [] if t.get("key") == "current"), {})
    real, planned = current.get("cost_real_flows_eur"), current.get("cost_maestro_eur")
    if real is None or planned is None or result.get("status") != "ok":
        return _check("6.6", INFO, "plan_active" if p.price_plan_active else "plan_shadow", keys)
    values = {"save_eur": real - planned, "days_n": float(result.get("days_covered") or 0)}
    if real - planned <= 0:
        return _check("6.6", INFO, "plan_no_gain", keys, **values)
    if p.price_plan_active:
        return _check("6.6", OK, "plan_active_gain", keys, **values)
    return _check("6.6", CHOOSE, "plan_shadow_gain", keys, {"price_plan_active": True}, **values)


def _high_tariff(c: _Ctx) -> dict[str, Any]:
    p, keys = c.inp.params, ("ht_enabled", "ht_on", "ht_off", "ht_min", "ht_sockel")
    if not p.ht_enabled:
        return _check("6.7", OK, "ht_off", ("ht_enabled",))
    if c.effects.get("6.7") and c.trusted:
        return _check(
            "6.7", CHANGE if "6.7" in c.picked else OK, "charge", keys, effects=c.effects["6.7"], intro="", kwh=0.0
        )
    if c.now_run is None:
        return _check("6.7", SKIPPED, "need_history", keys)
    return _check(
        "6.7", INFO, "ht_unpriced", keys,
        held_h=c.now_run.phase_h.get(PHASE_HT_PROTECTION, 0.0) / max(1, c.now_run.days),
    )


def _unjustified(c: _Ctx) -> dict[str, Any]:
    journal = c.inp.journal
    if len(journal) < 7:
        return _check("6.8", SKIPPED, "journal_short", days_n=len(journal))
    grid = [day.get("grid_kwh", {}) for day in journal.values()]
    kwh = float(sum(v for day in grid for k, v in day.items() if k not in JUSTIFIED_GRID_CHARGE_PHASES))
    values = {"days_n": len(journal), "loose_kwh": kwh, "cost_eur": kwh * max(0.0, c.buy - c.feed)}
    return _check("6.8", OK if kwh <= 0.1 * len(journal) else INFO, "loose_ok" if kwh < 1 else "loose_kwh", **values)


# ------------------------------------------------------------- Bereich 7: Auto


@dataclass
class _Car:
    sun: float = 0.0
    battery: float = 0.0
    grid: float = 0.0
    shift: float = 0.0

    @property
    def total(self) -> float:
        return self.sun + self.battery + self.grid


def car_sources(records: list[HourlyRecord]) -> _Car:
    """Autostrom je Stunde: zuerst Sonne nach dem Haus, dann Akku, der Rest aus dem Netz."""
    car = _Car()
    by_day: dict[Any, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for r in records:
        day = by_day[r.timestamp.date()]
        day[1] += r.grid_out_kwh
        if r.wallbox_kwh <= 0:
            continue
        used = r.pv_kwh + r.grid_in_kwh + r.batt_discharge_kwh - r.grid_out_kwh - r.batt_charge_kwh
        rest = max(0.0, used - r.wallbox_kwh)
        sun = min(r.wallbox_kwh, max(0.0, r.pv_kwh - rest))
        battery = min(r.wallbox_kwh - sun, max(0.0, r.batt_discharge_kwh - max(0.0, rest - r.pv_kwh)))
        grid = r.wallbox_kwh - sun - battery
        car.sun, car.battery, car.grid = car.sun + sun, car.battery + battery, car.grid + grid
        day[0] += grid
    car.shift = sum(min(grid, export) for grid, export in by_day.values())
    return car


def _car_checks(c: _Ctx) -> list[dict[str, Any]]:
    p, out = c.inp.params, []
    link_keys = (
        "wallbox_power_sensor", "wallbox_energy_sensor", "wallbox_plug_entity", "wallbox_soc_sensor",
        "wallbox_current_entity", "wallbox_phases_entity",
    )
    car = car_sources(c.year)
    if not (p.wallbox_enabled or c.link("wallbox_power_sensor") is not None or car.total > 0):
        out = [_check(f"7.{n}", SKIPPED, "no_wallbox", ("wallbox_enabled",)) for n in range(1, 6)]
        return [*out, _evcc(c)]

    bad = c.bad_links(*link_keys)
    if bad:
        out.append(_check("7.1", CHANGE, "links_dead", tuple(bad), names_list=bad))
    elif c.link("wallbox_power_sensor") is None:
        out.append(_check("7.1", CHANGE, "wallbox_no_power", ("wallbox_power_sensor",)))
    elif p.wallbox_enabled and c.link("wallbox_plug_entity") is None:
        out.append(_check("7.1", INFO, "wallbox_no_plug", ("wallbox_plug_entity",)))
    else:
        out.append(_check("7.1", OK, "wallbox_ok", ("wallbox_power_sensor", "wallbox_included_in_house")))

    keys = ("wallbox_phases", "wallbox_min_current", "wallbox_min_surplus")
    if not p.wallbox_enabled:
        out.append(_check("7.2", SKIPPED, "wallbox_foreign", ("wallbox_enabled",)))
    elif not c.year:
        out.append(_check("7.2", SKIPPED, "need_history", keys))
    else:
        start = wallbox_start_surplus_w(p)
        single = max(float(p.wallbox_min_surplus), p.wallbox_min_current * 230.0)
        free = [r.grid_out_kwh * 1000 for r in c.year]
        hours, hours_single = sum(w >= start for w in free), sum(w >= single for w in free)
        more = int(p.wallbox_phases) == 3 and hours_single > hours * 1.5 + 50
        out.append(_check(
            "7.2", INFO if more else OK, "start_phases" if more else "start_ok", keys,
            start_w=start, hours_n=hours * c.scale, single_w=single, single_n=hours_single * c.scale,
        ))

    if car.total < _MIN_USE_KWH:
        return [*out, *(_check(f"7.{n}", SKIPPED, "car_no_energy", ("wallbox_energy_sensor",)) for n in (3, 4, 5)), _evcc(c)]
    shares = {
        "car_ykwh": car.total * c.scale, "sun_pct": car.sun / car.total * 100,
        "battery_pct": car.battery / car.total * 100, "grid_pct": car.grid / car.total * 100,
    }
    gain = car.shift * max(0.0, c.buy - c.feed) * c.scale
    out.append(_check(
        "7.3", INFO if gain >= 10 else OK, "car_shift" if gain >= 10 else "car_sources",
        ("wallbox_mode", "wallbox_max_price"), shift_yeur=gain, **shares,
    ))

    keys = ("wallbox_battery_to_car", "wallbox_discharge_guard_enabled")
    price = c.feed * (1 / c.efficiency - 1) + c.wear
    values = {"battery_ykwh": car.battery * c.scale, "loss_yeur": car.battery * price * c.scale}
    if car.battery < 0.05 * car.total:
        out.append(_check("7.4", OK, "car_battery_none", keys))
    else:
        out.append(_check("7.4", CHOOSE, "car_battery", keys, **values))

    keys = ("wallbox_priority_enabled", "wallbox_priority_min_soc")
    if not p.wallbox_enabled:
        out.append(_check("7.5", SKIPPED, "priority_foreign", ("wallbox_enabled",)))
    elif p.wallbox_priority_enabled:
        out.append(_check("7.5", CHOOSE, "car_first", keys, min_pct=float(p.wallbox_priority_min_soc),
                          sun_pct=shares["sun_pct"]))
    else:
        out.append(_check("7.5", CHOOSE, "battery_first", keys, sun_pct=shares["sun_pct"]))
    return [*out, _evcc(c)]


def _evcc(c: _Ctx) -> dict[str, Any]:
    p = c.inp.params
    keys = ("evcc_enabled", "evcc_mode_entity", "evcc_charging_entity", "evcc_now_value")
    if not p.evcc_enabled:
        return _check("7.6", OK, "evcc_off", ("evcc_enabled",))
    missing = [k for k in ("evcc_mode_entity", "evcc_charging_entity") if not c.link(k)]
    if missing:
        return _check("7.6", CHANGE, "links_dead", tuple(missing), names_list=missing)
    if p.wallbox_enabled and c.inp.options.get("wallbox_type") == "generic":
        return _check("7.6", CHANGE, "evcc_double", ("wallbox_enabled", "evcc_enabled"))
    if p.evcc_house_limit_enabled and not (p.evcc_grid_charge_enabled and p.tariff_mode == "dynamic"):
        return _check("7.6", OK, "evcc_house", (*keys, "evcc_house_limit_enabled"))
    return _check("7.6", OK, "evcc_ok", keys, limit_w=float(p.evcc_discharge_limit_w))


# ------------------------------------------------------ Bereich 8: Wärmepumpe


def _heat_checks(c: _Ctx) -> list[dict[str, Any]]:
    p, out = c.inp.params, []
    if not p.hp_enabled:
        return [_check(f"8.{n}", SKIPPED, "no_heat_pump", ("hp_enabled",)) for n in (1, 2, 3)]
    target = c.inp.options.get("hp_switch_entity") or c.inp.options.get("hp_service_on")
    bad = c.bad_links("hp_switch_entity")
    if bad:
        out.append(_check("8.1", CHANGE, "links_dead", tuple(bad), names_list=bad))
    elif not target:
        out.append(_check("8.1", CHANGE, "hp_no_target", ("hp_switch_entity", "hp_service_on")))
    elif p.hp_shadow:
        out.append(_check("8.1", INFO, "hp_shadow", ("hp_shadow",)))
    else:
        out.append(_check("8.1", OK, "hp_ok", ("hp_switch_entity",)))

    keys = ("hp_min_surplus", "hp_off_surplus", "hp_surplus_delay_minutes", "hp_time_start", "hp_time_end")
    used = sum(r.hp_kwh for r in c.year)
    if p.hp_off_surplus >= p.hp_min_surplus:
        out.append(_check("8.2", CHANGE, "hp_swapped", keys, on_w=float(p.hp_min_surplus), off_w=float(p.hp_off_surplus)))
    elif used < _MIN_USE_KWH:
        out.append(_check("8.2", SKIPPED, "hp_no_energy", ("sizing_heat_pump_energy_sensor",)))
    else:
        sun = sum(min(r.hp_kwh, max(0.0, r.pv_kwh - max(0.0, _house(r) - r.hp_kwh))) for r in c.year)
        # Freigabe nach den Einstellungen, aber die Pumpe lief in der Stunde nicht.
        idle = sum(
            r.hp_kwh < 0.1 and r.grid_out_kwh * 1000 >= p.hp_min_surplus
            and hp_in_window(p, r.timestamp.astimezone(c.inp.tz))
            for r in c.year
        )
        out.append(_check("8.2", INFO, "hp_use", keys, heat_ykwh=used * c.scale, sun_pct=sun / used * 100,
                          idle_n=idle * c.scale, on_w=float(p.hp_min_surplus)))

    keys = ("hp_max_price",)
    limit = float(p.hp_max_price)
    if p.tariff_mode != TARIFF_MODE_DYNAMIC or not c.inp.prices:
        always = p.dynamic_tariff_enabled and c.buy <= limit
        out.append(_check("8.3", CHANGE if always else OK, "hp_price_always" if always else "hp_price_fixed", keys,
                          limit_ct=limit, buy_ct=c.buy))
    else:
        share = sum(v <= limit for v in c.inp.prices.values()) / len(c.inp.prices) * 100
        code = "hp_price_never" if share < 1 else "hp_price_always" if share > 80 else "hp_price_ok"
        out.append(_check("8.3", OK if code == "hp_price_ok" else INFO, code, keys,
                          limit_ct=limit, buy_ct=c.buy, share_pct=share))
    return out


def _house(r: HourlyRecord) -> float:
    return max(0.0, r.pv_kwh + r.grid_in_kwh + r.batt_discharge_kwh - r.grid_out_kwh - r.batt_charge_kwh)


# --------------------------------------------------- Bereich 9: Akkugesundheit


def _battery_checks(c: _Ctx) -> list[dict[str, Any]]:
    p, facts, out = c.inp.params, c.inp.facts, []
    modules = facts.get("soh") or []
    if not modules:
        out.append(_check("9.1", SKIPPED, "soh_none"))
    else:
        worst, best = min(m["soh"] for m in modules), max(m["soh"] for m in modules)
        rates = [m["rate"] for m in modules if m.get("rate") is not None]
        etas = sorted(m["eta"] for m in modules if m.get("eta"))
        spread = best - worst > 5
        out.append(_check(
            "9.1", INFO if spread or worst < 80 else OK, "soh_spread" if spread else "soh_ok",
            worst_pct=worst, best_pct=best, modules_n=len(modules),
            loss_points=-min(rates) if rates and min(rates) < 0 else None, eta=etas[0][:4] if etas else None,
        ))

    soc = facts.get("soc") or {}
    temps = facts.get("temps") or []
    warmest, coldest = (max(temps), min(temps)) if temps else (None, None)
    if len(soc) < 24 * 30:
        out.append(_check("9.2", SKIPPED, "soc_unknown"))
    else:
        high = sum(v >= 95 for v in soc.values()) / len(soc) * 100
        low = sum(v <= 5 for v in soc.values()) / len(soc) * 100
        hot = warmest is not None and warmest >= HOT_CELL
        status = CHANGE if hot else INFO if high > 35 or low > 35 else OK
        out.append(_check("9.2", status, "soc_time", days_n=len(soc) / 24, high_pct=high, low_pct=low,
                          warm_temp=warmest, cold_temp=coldest))

    keys = ("hard_soc_limit_enabled", "hard_soc_limit", "gentle_charge_enabled", "gentle_charge_factor")
    if p.hard_soc_limit_enabled and c.effects.get("9.3") and c.trusted:
        lever = c.effects["9.3"][0]
        out.append(_check("9.3", CHOOSE, "care_limit", keys, cap_pct=float(p.hard_soc_limit),
                          gain=lever["gain"], gain_kwh=lever["gain_kwh"]))
    elif p.hard_soc_limit_enabled:
        out.append(_check("9.3", CHOOSE, "care_limit_unpriced", keys, cap_pct=float(p.hard_soc_limit)))
    elif p.gentle_charge_enabled:
        out.append(_check("9.3", CHOOSE, "care_gentle", keys, power_pct=float(p.gentle_charge_factor) * 100))
    else:
        out.append(_check("9.3", OK, "care_off", keys))

    keys = ("battery_capex_eur", "battery_total_cycles")
    if p.battery_capex_eur <= 0:
        out.append(_check("9.4", INFO, "wear_free", keys))
    else:
        gain = c.buy * c.efficiency - c.feed - c.wear
        out.append(_check("9.4", OK if gain > 0 else INFO, "wear_ok" if gain > 0 else "wear_high", keys,
                          wear_cent=c.wear, gap_ct=_breakeven(c), store_cent=abs(gain)))
    return out


# -------------------------------------------------- Bereich 10: Regelung und Betrieb


def _journal_hours(c: _Ctx, phase: str) -> float:
    return float(sum(day.get("phase_h", {}).get(phase, 0.0) for day in c.inp.journal.values()))


def _journal_grid(c: _Ctx, phase: str) -> float:
    return float(sum(day.get("grid_kwh", {}).get(phase, 0.0) for day in c.inp.journal.values()))


def _conflicts(c: _Ctx) -> tuple[list[str], dict[str, Any], list[str]]:
    """Schalter, die ein anderer Schalter außer Kraft setzt: Fälle, Behebung, Schlüssel."""
    p = c.inp.params
    ceiling = p.hard_soc_limit if p.hard_soc_limit_enabled else 100.0
    cases = {
        "spreading_enabled": p.spreading_enabled and p.charge_ramp_disabled and p.charge_target >= p.spreading_target_soc,
        "fast_charge_floor_enabled": p.fast_charge_floor_enabled and p.charge_ramp_disabled,
        "two_tier_enabled": p.two_tier_enabled and p.charge_ramp_disabled and p.charge_target_late <= p.charge_target,
        "morning_cap_enabled": p.morning_cap_enabled and p.morning_cap_soc >= ceiling,
    }
    found = [k for k, active in cases.items() if active]
    return found, {k: False for k in found}, found


def _operation_checks(c: _Ctx) -> list[dict[str, Any]]:
    p, facts, out = c.inp.params, c.inp.facts, []
    manual = facts.get("manual") or {}
    keys = ("regelung_aktiv", "force_discharge", "discharge_lock")
    if manual.get("force") or manual.get("lock"):
        name = "force_discharge" if manual.get("force") else "discharge_lock"
        out.append(_check("10.1", CHANGE, "manual_on", (name,), names_list=[name]))
    elif not c.inp.control_active:
        paused = bool(manual.get("paused"))
        out.append(_check("10.1", INFO if paused else CHANGE, "control_paused" if paused else "control_stopped", keys[:1]))
    else:
        out.append(_check("10.1", OK, "control_on", keys))

    sent = facts.get("sent") or {}
    wanted, device = sent.get("wanted_w"), sent.get("device_w")
    if not c.inp.control_active:
        out.append(_check("10.2", SKIPPED, "control_idle"))
    elif sent.get("failures"):
        out.append(_check("10.2", CHANGE, "sent_failed", failures_n=sent["failures"]))
    elif wanted is None or device is None:
        out.append(_check("10.2", OK, "sent_ok"))
    elif abs(wanted - device) > max(200.0, 0.1 * wanted):
        out.append(_check("10.2", INFO, "sent_differs", wanted_w=wanted, device_w=device))
    else:
        out.append(_check("10.2", OK, "sent_match", wanted_w=wanted))

    keys = ("soc_hysteresis_percent", "charge_ramp_w_per_cycle", "update_interval")
    phase = facts.get("phase_changes")
    if not phase or phase["days"] < 2:
        out.append(_check("10.3", SKIPPED, "swing_unknown", keys))
    else:
        rate = phase["count"] / phase["days"]
        out.append(_check("10.3", INFO if rate > 60 else OK, "swing_much" if rate > 60 else "swing_ok", keys, changes_n=rate))

    keys = ("watchdog_timeout",)
    hours = len(c.inp.power.get("battery", {}))
    if p.watchdog_timeout <= 0:
        out.append(_check("10.4", CHANGE, "watchdog_off", keys, {"watchdog_timeout": 10}))
    elif hours < 48:
        out.append(_check("10.4", SKIPPED, "no_statistics", keys))
    else:
        start = min(c.inp.power["battery"])
        span = max(1.0, (c.inp.now - start).total_seconds() / 3600)
        share = min(100.0, hours / span * 100)
        out.append(_check("10.4", OK if share >= 97 else INFO, "reach_ok" if share >= 97 else "reach_gaps", keys,
                          share_pct=share, lost_n=max(0.0, span - hours)))

    out += [_stages(c), _automation(c)]
    found, fix, keys_found = _conflicts(c)
    if found:
        out.append(_check("10.7", TIDY, "switch_idle", tuple(keys_found), fix, names_list=found))
    else:
        out.append(_check("10.7", OK, "switch_clean"))

    controls = facts.get("controls")
    if not controls:
        out.append(_check("10.8", SKIPPED, "device_controls_unknown"))
    else:
        active = [k for k in ("weather", "powersave") if controls.get(k)]
        code = "device_weather" if "weather" in active else "device_powersave" if active else "device_quiet"
        out.append(_check("10.8", CHANGE if code == "device_weather" else INFO if active else OK, code))
    return out


def _stages(c: _Ctx) -> dict[str, Any]:
    """Was die Regelung wirklich getan hat, und welche Funktion nie drankam."""
    p, days = c.inp.params, len(c.inp.journal)
    if days < 7:
        return _check("10.5", SKIPPED, "journal_short", days_n=days)
    hours = {ph: h for ph in ALL_PHASES if (h := _journal_hours(c, ph)) > 0}
    total = sum(hours.values()) or 1.0
    top = sorted((ph for ph in hours if ph != PHASE_OFF), key=lambda ph: -hours[ph])[:3]
    features = {
        "spreading_enabled": (p.spreading_enabled and not p.charge_ramp_disabled, PHASE_SPREADING),
        "curtailment_guard_enabled": (p.curtailment_guard_enabled, PHASE_CURTAILMENT_GUARD),
        "morning_cap_enabled": (p.morning_cap_enabled, PHASE_MORNING_CAP),
        "ht_enabled": (p.ht_enabled, PHASE_HT_PROTECTION),
        "pv_forecast_enabled": (p.pv_forecast_enabled, PHASE_PV_DELAY),
        "low_slot_grid_charge_enabled": (p.low_slot_grid_charge_enabled, PHASE_GRID_CHARGE),
        "hard_soc_limit_enabled": (p.hard_soc_limit_enabled, PHASE_HARD_SOC_LIMIT),
        "fast_charge_floor_enabled": (p.fast_charge_floor_enabled and not p.charge_ramp_disabled, PHASE_FAST_FLOOR),
    }
    never = [k for k, (active, ph) in features.items() if active and not hours.get(ph)] if days >= _MIN_JOURNAL_DAYS else []
    return _check(
        "10.5", INFO, "stages", tuple(never), days_n=days,
        top=[[ph, round(hours[ph] / total * 100, 1)] for ph in top or [PHASE_IDLE] if ph in hours], never=never,
    )


def _automation(c: _Ctx) -> dict[str, Any]:
    p, keys = c.inp.params, ("auto_mode_enabled", "auto_mode_objective")
    if not p.auto_mode_enabled:
        return _check("10.6", OK, "auto_off", keys)
    saved = (c.inp.facts.get("auto") or {}).get("savings")
    if saved is None:
        return _check("10.6", INFO, "auto_unknown", keys)
    if p.auto_mode_objective != "cost" and p.tariff_mode == TARIFF_MODE_DYNAMIC:
        return _check("10.6", CHOOSE, "auto_goal", keys, day_eur=saved)
    return _check("10.6", OK, "auto_on", keys, day_eur=saved)


# ------------------------------------------------ Bereich 11: Verbrauch und Ausbau


def _sums(records: list[HourlyRecord]) -> tuple[float, float]:
    """Verbrauch ohne Auto und PV-Ertrag je Tag."""
    days = max(1.0, len(records) / 24)
    return (
        sum(max(0.0, _house(r) - r.wallbox_kwh) for r in records) / days,
        sum(r.pv_kwh for r in records) / days,
    )


def _growth_checks(c: _Ctx) -> list[dict[str, Any]]:
    out = []
    compare = len(c.year) >= 330 * 24 and len(c.before) >= 330 * 24
    now, old = _sums(c.year), _sums(c.before)
    night = [
        max(0.0, _house(r) - r.wallbox_kwh) * 1000 for r in c.year
        if 1 <= r.timestamp.astimezone(c.inp.tz).hour < 5 and r.wallbox_kwh <= _CAR_KWH
    ]
    if len(night) < 4 * 30:
        out.append(_check("11.1", SKIPPED, "need_history"))
    else:
        imported = sum(r.grid_in_kwh for r in c.year) / max(1.0, sum(_house(r) for r in c.year))
        price = min(1.0, imported) * c.buy + (1 - min(1.0, imported)) * c.feed
        change = (now[0] / old[0] - 1) * 100 if compare and old[0] > 0 else None
        out.append(_check(
            "11.1", INFO if change is not None and change > 15 else OK,
            "base_load", base_w=median(night), per100_eur=876 * price, change_points=change,
        ))

    keys = ("sizing_battery_price_eur_kwh", "sizing_pv_price_eur_per_kwp", "sizing_inverter_upgrade_price_eur")
    best = c.inp.facts.get("sizing")
    if best is None:
        out.append(_check("11.2", SKIPPED, "sizing_missing", keys))
    elif not best.get("years") or best["years"] > 20 or not (best.get("battery") or best.get("pv")):
        out.append(_check("11.2", OK, "sizing_enough", keys))
    else:
        out.append(_check("11.2", INFO, "sizing_pays", keys, battery_n=best["battery"], pv_n=best["pv"],
                          cost_eur=best["cost"], save_eur=best["saving"], years_n=best["years"]))

    if not compare or old[1] <= 0:
        out.append(_check("11.3", SKIPPED, "pv_no_year"))
    else:
        change = (now[1] / old[1] - 1) * 100
        kwp = c.inp.params.installed_kwp
        code = "pv_dropped" if change < -12 else "pv_steady"
        out.append(_check("11.3", INFO if change < -12 else OK, code, change_points=change,
                          yield_kwh=now[1] * YEAR_DAYS / kwp if kwp > 0 else 0.0))
    return out


def more_checks(inp: AuditInput, days: list[ReplayDay], capacity: float, efficiency: float, **sim: Any) -> list[dict[str, Any]]:
    """Bereiche 5 bis 11. ``sim`` sind die Ergebnisse der Jahresrechnung, falls es eine gibt."""
    cutoff = inp.now - timedelta(days=YEAR_DAYS)
    c = _Ctx(
        inp, days, capacity, efficiency, **sim,
        year=[r for r in inp.records if r.timestamp >= cutoff],
        before=[r for r in inp.records if cutoff - timedelta(days=YEAR_DAYS) <= r.timestamp < cutoff],
    )
    return [
        *_forecast_checks(c), *_tariff_checks(c), *_car_checks(c), *_heat_checks(c),
        *_battery_checks(c), *_operation_checks(c), *_growth_checks(c),
    ]
