"""Jahressimulation: gemessene Stundenwerte Tag für Tag durch die echte Regellogik spielen.

Grundlage ist ``simulate_next_24h`` und damit ``decide()``. Je Stunde bleibt der
gemessene Überschuss oder Bedarf gleich, nur der Akku verhält sich nach den
übergebenen Einstellungen. Alle Leistungen sind AC-seitig.

Nicht enthalten: Prognosen von damals, Preisplan, Wallbox- und
Wärmepumpensteuerung. Deren Verbrauch steckt unverändert in den Messwerten.

Reines Python ohne Home-Assistant-Aufrufe, läuft im Executor.
"""
from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import TYPE_CHECKING

from .control_engine import MaestroParams, MaestroState, effective_reserve
from .forecast import simulate_next_24h

if TYPE_CHECKING:
    from .battery_sizing import HourlyRecord

_MIN_HOURS_PER_DAY = 23
_STEP_H = 0.25


class ReplayCancelled(Exception):
    """Lauf abgebrochen, weil die Integration entladen wird."""


@dataclass(frozen=True)
class ReplayDay:
    """Ein UTC-Tag mit gemessenen Stundenwerten."""

    start: datetime
    pv_w: list[float]
    house_w: list[float]
    house_avg_w: float      # Mittel der Tage davor, Grundlage der adaptiven Reserve
    data_days: int
    import_kwh: float
    export_kwh: float
    price_q: list[float] | None = None

    @property
    def month(self) -> str:
        return self.start.strftime("%Y-%m")


@dataclass
class YearResult:
    """Summen eines Laufs. ``net_eur`` je Monat enthält Bezug minus Einspeisung."""

    days: int = 0
    import_kwh: float = 0.0
    export_kwh: float = 0.0
    house_kwh: float = 0.0
    curtailed_kwh: float = 0.0
    throughput_kwh: float = 0.0
    net_eur: float = 0.0
    end_soc: float = 0.0
    full_days: int = 0
    month_net: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    month_import: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    phase_h: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    grid_charge_kwh: dict[str, float] = field(default_factory=lambda: defaultdict(float))

    @property
    def autarky_pct(self) -> float:
        return max(0.0, 1.0 - self.import_kwh / self.house_kwh) * 100.0 if self.house_kwh else 0.0


def build_days(
    records: Iterable[HourlyRecord],
    *,
    lookback_days: int,
    tz: tzinfo,
    prices: Mapping[datetime, float] | None = None,
) -> list[ReplayDay]:
    """Vollständige UTC-Tage aus Stundenwerten. Lückenhafte Tage entfallen."""
    by_day: dict[date, dict[int, HourlyRecord]] = defaultdict(dict)
    for rec in records:
        ts = rec.timestamp.astimezone(timezone.utc)
        by_day[ts.date()][ts.hour] = rec
    whole = {d: h for d, h in sorted(by_day.items()) if len(h) >= _MIN_HOURS_PER_DAY}
    means = {d: sum(r.house_kwh for r in h.values()) / len(h) * 1000.0 for d, h in whole.items()}
    ordered = list(whole)
    lookback = max(1, int(lookback_days))
    first = [means[d] for d in ordered[:lookback]]

    days: list[ReplayDay] = []
    for index, day in enumerate(ordered):
        start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        hours = whole[day]
        pv_w, house_w = [], []
        for hour in range(24):
            rec = hours.get(hour)
            if rec is None:
                pv_w.append(0.0)
                house_w.append(0.0)
                continue
            net = (
                rec.grid_out_kwh + rec.batt_charge_kwh - rec.grid_in_kwh - rec.batt_discharge_kwh
            )
            # Verbrauch aus der Bilanz: so bleibt der Saldo auch bei schiefem PV-Zähler echt.
            house = max(0.0, rec.pv_kwh - net)
            house_w.append(house * 1000.0)
            pv_w.append(max(0.0, net + house) * 1000.0)
        before = [means[d] for d in ordered[max(0, index - lookback):index]]
        window = before if len(before) == lookback else first
        days.append(
            ReplayDay(
                start=start,
                pv_w=pv_w,
                house_w=house_w,
                house_avg_w=sum(window) / len(window),
                data_days=len(window),
                import_kwh=sum(r.grid_in_kwh for r in hours.values()),
                export_kwh=sum(r.grid_out_kwh for r in hours.values()),
                price_q=_price_quarters(start, prices, tz) if prices else None,
            )
        )
    return days


def _price_quarters(
    start: datetime, prices: Mapping[datetime, float], tz: tzinfo
) -> list[float] | None:
    """96 Preise nach Ortszeit-Viertelstunde, ``None`` bei fehlenden Stunden."""
    out: list[float | None] = [None] * 96
    for q in range(96):
        moment = start + timedelta(minutes=15 * q)
        price = prices.get(moment.replace(minute=0))
        local = moment.astimezone(tz)
        out[local.hour * 4 + local.minute // 15] = price
    # Am Umstelltag fehlt im Frühjahr eine Ortszeitstunde.
    known = [p for p in out if p is not None]
    if len(known) < 92:
        return None
    mean = sum(known) / len(known)
    return [mean if p is None else p for p in out]


def _state_of(day: ReplayDay, soc: float) -> MaestroState:
    state = MaestroState(soc=soc, pv_power=0.0, house_power=0.0, grid_power=0.0, battery_power=0.0)
    state.consumption_avg_w_24h = day.house_avg_w
    state.consumption_data_days = day.data_days
    return state


def reserve_on(day: ReplayDay, params: MaestroParams, tz: tzinfo) -> float:
    """Reserve (%) am Mittag dieses Tages, 0 ohne Reserve."""
    noon = (day.start + timedelta(hours=12)).astimezone(tz)
    return effective_reserve(_state_of(day, 50.0), params, noon)[0] or 0.0


def run_year(
    days: list[ReplayDay],
    params: MaestroParams,
    *,
    tz: tzinfo,
    capacity_kwh: float,
    max_discharge_w: float,
    efficiency: float,
    stop: Callable[[], bool] | None = None,
) -> YearResult:
    """Alle Tage nacheinander rechnen. Der Akkustand läuft von Tag zu Tag weiter."""
    result = YearResult()
    if not days:
        return result
    # 0 % heißt in der Simulation „keine Grenze“, in der Regelung „nichts einspeisen“.
    params = replace(params, feed_in_limit_percent=max(0.001, params.feed_in_limit_percent))
    soc = start_soc = max(50.0, reserve_on(days[0], params, tz))
    for day in days:
        if stop is not None and stop():
            raise ReplayCancelled
        sim = simulate_next_24h(
            soc=soc,
            consumption_h=day.house_w,
            pv_h=day.pv_w,
            params=params,
            now=(day.start - timedelta(minutes=15)).astimezone(tz),
            battery_capacity_kwh=capacity_kwh,
            max_discharge_power=max_discharge_w,
            price_q=day.price_q,
            price_fn=_price_fn(day.price_q),
            live_state=_state_of(day, soc),
            round_trip_efficiency=efficiency,
            live_guards=True,
        )
        soc = sim.trajectory_soc[-1]
        month = day.month
        result.days += 1
        result.import_kwh += sim.grid_draw_kwh
        result.export_kwh += sim.grid_feed_in_kwh
        result.house_kwh += sum(day.house_w) / 1000.0
        result.curtailed_kwh += sim.pv_curtailed_kwh
        result.throughput_kwh += sim.battery_throughput_kwh
        result.month_net[month] += sim.cost_eur - sim.revenue_eur
        result.month_import[month] += sim.grid_draw_kwh
        result.full_days += sim.max_soc >= 98.0
        for phase, grid_w, battery_w in zip(
            sim.trajectory_phases, sim.trajectory_grid_w, sim.trajectory_battery_w, strict=True
        ):
            result.phase_h[phase] += _STEP_H
            if battery_w > 0 > grid_w:
                result.grid_charge_kwh[phase] += min(battery_w, -grid_w) * _STEP_H / 1000.0
        # Der Lauf rechnet in einem Thread. Kurz abgeben, damit Home Assistant flüssig bleibt.
        time.sleep(0.001)
    # Was am Ende mehr oder weniger im Akku liegt, zählt zum Bezugspreis.
    stored_kwh = (soc - start_soc) / 100.0 * capacity_kwh * efficiency**0.5
    result.month_net[days[-1].month] -= stored_kwh * params.fixed_buy_price
    result.net_eur = sum(result.month_net.values())
    result.end_soc = soc
    return result


def _price_fn(price_q: list[float] | None) -> Callable[[datetime], float | None] | None:
    if price_q is None:
        return None
    return lambda moment: price_q[moment.hour * 4 + moment.minute // 15]
