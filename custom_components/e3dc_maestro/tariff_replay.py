"""Tarif-Zeitmaschine: Was hätte ich mit Tarif X bezahlt, mit Maestro-Steuerung?

Reine Simulation ohne Home Assistant (und ohne ``battery_sizing``): Stundenwerte
aus ``HourlyRecord``-artigen Objekten (duck-typed: ``timestamp`` als tz-aware
UTC-Stundenbeginn, ``pv_kwh``, ``house_kwh``, ``grid_in_kwh``, ``grid_out_kwh``,
``batt_charge_kwh``, ``batt_discharge_kwh``) werden je Tarif doppelt abgerechnet:

* *nur anders abgerechnet*: die echten Flüsse mit den Tarifpreisen,
* *mit Maestro gesteuert*: der Akku wird mit ``plan_price_charging`` neu
  disponiert und stundenweise gegen Ist-PV und Ist-Verbrauch ausgeführt.

Neudisposition
--------------
Stündliche Neuplanung kostet für ein Jahr (10-kWh-Akku, dynamischer Tarif,
Entwicklungsrechner) rund 80 s je Tarif, zu viel für ein Vergleichsformular.
Deshalb wird nur um 00:00 und 13:00 Ortszeit neu geplant (rund 8,5 s je Tarif) und
der Plan dazwischen Slot für Slot befolgt (``replan_local_hours``; ``None`` =
stündlich). Um 00:00 ist nur der heutige Tag bekannt, ab 13:00 (Day-Ahead) auch
der folgende Tag; Festpreise gelten immer bis Ende des Folgetags. Ist der
Preishorizont flach, entfällt der Planer ganz (kein Spread, kein Eingriff).
Verluste: ``efficiency`` ist der Round-Trip-Wirkungsgrad; je Richtung gilt
``sqrt(efficiency)``. Alle Leistungen sind AC-seitig.
"""
from __future__ import annotations

import datetime as _dt
import math
from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from .control_price_plan import PricePlan, plan_price_charging
from .modul3 import ZONE_ST, Modul3Profile, zone_at

KIND_FIXED = "fixed"
KIND_DYNAMIC = "dynamic"

MIN_DAYS = 60
YEAR_DAYS = 365
DAY_AHEAD_HOUR = 13
DEFAULT_REPLAN_HOURS: tuple[int, ...] = (0, DAY_AHEAD_HOUR)
STATUS_OK = "ok"
STATUS_TOO_LITTLE = "too_little_data"

_HOUR = _dt.timedelta(hours=1)
_QUARTER_OFFSETS = tuple(_dt.timedelta(minutes=m) for m in (7.5, 22.5, 37.5, 52.5))
_MONTHS_PER_HOUR = 12.0 / (365.25 * 24.0)
_EPS = 1e-9


@dataclass(frozen=True)
class TariffSpec:
    """Ein Stromtarif. Alle Preise brutto in €/kWh bzw. €/Monat."""

    key: str
    name: str
    kind: str = KIND_FIXED
    energy_price_eur_kwh: float = 0.0   # fest: Arbeitspreis (= Standardzeit ST)
    markup_eur_kwh: float = 0.0         # dynamisch: Aufschlag brutto auf den Börsenpreis
    vat_percent: float = 19.0           # dynamisch: Umsatzsteuer auf den Börsenpreis
    base_fee_eur_month: float = 0.0
    feed_in_price_eur_kwh: float = 0.0
    modul3: bool = False
    # dynamisch: Preiseingang ist schon der Endpreis (z. B. eigener Preissensor)
    use_actual_prices: bool = False


@dataclass(frozen=True)
class BatterySpec:
    capacity_kwh: float
    floor_pct: float = 10.0
    ceiling_pct: float = 100.0
    max_charge_kw: float = 5.0
    max_discharge_kw: float = 5.0
    efficiency: float = 0.9
    wear_eur_per_kwh: float = 0.0
    min_spread: float = 0.08
    consumption_safety_factor: float = 1.0
    pv_factor: float = 1.0


@dataclass
class SimResult:
    grid_in: list[float]
    grid_out: list[float]
    grid_charge_kwh: float = 0.0
    cycles: float = 0.0          # Äquivalente Vollzyklen (Durchsatz / 2 / Kapazität)


@dataclass
class TariffResult:
    key: str
    name: str
    kind: str
    cost_real_flows_eur: float
    cost_maestro_eur: float
    monthly_real_flows_eur: list[float]
    monthly_maestro_eur: list[float]
    grid_charge_kwh: float
    extra_cycles: float
    missing_price_hours: int
    feed_in_price_eur_kwh: float = 0.0
    import_real_eur: float = 0.0
    feed_in_real_eur: float = 0.0
    base_fee_eur: float = 0.0
    import_maestro_eur: float = 0.0
    feed_in_maestro_eur: float = 0.0
    monthly_import_real_eur: list[float] = field(default_factory=list)
    monthly_feed_in_real_eur: list[float] = field(default_factory=list)
    monthly_import_maestro_eur: list[float] = field(default_factory=list)
    monthly_feed_in_maestro_eur: list[float] = field(default_factory=list)
    # Ersparnis gegenüber den echten Flüssen im ersten (aktuellen) Tarif
    savings_real_flows_vs_current_eur: float = 0.0
    savings_maestro_vs_current_eur: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "kind": self.kind,
            "cost_real_flows_eur": round(self.cost_real_flows_eur, 2),
            "cost_maestro_eur": round(self.cost_maestro_eur, 2),
            "monthly_real_flows_eur": [round(v, 2) for v in self.monthly_real_flows_eur],
            "monthly_maestro_eur": [round(v, 2) for v in self.monthly_maestro_eur],
            "grid_charge_kwh": round(self.grid_charge_kwh, 1),
            "extra_cycles": round(self.extra_cycles, 1),
            "missing_price_hours": self.missing_price_hours,
            "feed_in_price_eur_kwh": round(self.feed_in_price_eur_kwh, 4),
            "import_real_eur": round(self.import_real_eur, 2),
            "feed_in_real_eur": round(self.feed_in_real_eur, 2),
            "base_fee_eur": round(self.base_fee_eur, 2),
            "import_maestro_eur": round(self.import_maestro_eur, 2),
            "feed_in_maestro_eur": round(self.feed_in_maestro_eur, 2),
            "monthly_import_real_eur": [round(v, 2) for v in self.monthly_import_real_eur],
            "monthly_feed_in_real_eur": [round(v, 2) for v in self.monthly_feed_in_real_eur],
            "monthly_import_maestro_eur": [round(v, 2) for v in self.monthly_import_maestro_eur],
            "monthly_feed_in_maestro_eur": [round(v, 2) for v in self.monthly_feed_in_maestro_eur],
            "savings_real_flows_vs_current_eur": round(self.savings_real_flows_vs_current_eur, 2),
            "savings_maestro_vs_current_eur": round(self.savings_maestro_vs_current_eur, 2),
        }


@dataclass
class ComparisonResult:
    status: str = STATUS_OK
    days_covered: float = 0.0
    scaled_to_year: bool = False
    calibration_pct: float | None = None
    resolution: str = "hourly"
    tariffs: list[TariffResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "days_covered": round(self.days_covered, 1),
            "scaled_to_year": self.scaled_to_year,
            "calibration_pct": (
                None if self.calibration_pct is None else round(self.calibration_pct, 1)
            ),
            "resolution": self.resolution,
            "tariffs": [t.to_dict() for t in self.tariffs],
        }


# ---------------------------------------------------------------- Preise


def _as_utc(ts: _dt.datetime) -> _dt.datetime:
    return ts.astimezone(_dt.timezone.utc)


def _fill_missing(
    raw: list[float | None], hours: Sequence[_dt.datetime], tz: _dt.tzinfo
) -> tuple[list[float], int]:
    """Lücken mit dem Mittel desselben Ortstags füllen, sonst dem Gesamtmittel."""
    missing = sum(1 for v in raw if v is None)
    if missing == 0:
        return [float(v) for v in raw if v is not None], 0
    per_day: dict[_dt.date, list[float]] = {}
    for v, h in zip(raw, hours):
        if v is not None:
            per_day.setdefault(h.astimezone(tz).date(), []).append(v)
    present = [v for v in raw if v is not None]
    overall = sum(present) / len(present) if present else 0.0
    out: list[float] = []
    for v, h in zip(raw, hours):
        if v is not None:
            out.append(float(v))
            continue
        day = per_day.get(h.astimezone(tz).date())
        out.append(sum(day) / len(day) if day else overall)
    return out, missing


def _zone_fee(profile: Modul3Profile, when_utc: _dt.datetime, tz: _dt.tzinfo, fixed: bool) -> float:
    """Mittleres Modul-3-Aufschlagsmaß der Stunde über vier Viertelstunden.

    Fest: ``fee(zone) - fee(ST)`` (Festpreis = ST). Dynamisch: ``fee(zone)``.
    """
    total = 0.0
    for off in _QUARTER_OFFSETS:
        mid = (when_utc + off).astimezone(tz)
        fee = profile.fee_eur(zone_at(mid, profile), mid)
        if fixed:
            fee -= profile.fee_eur(ZONE_ST, mid)
        total += fee
    return total / len(_QUARTER_OFFSETS)


def hourly_prices(
    spec: TariffSpec,
    hours: Sequence[_dt.datetime],
    spot_eur_kwh: Mapping[_dt.datetime, float],
    modul3: Modul3Profile | None,
    tz: _dt.tzinfo,
) -> tuple[list[float], int]:
    """Brutto-Arbeitspreis je Stunde (€/kWh) und Zahl der gefüllten Börsenpreislücken.

    ``hours`` sind tz-aware Stundenanfänge. Bei ``use_actual_prices`` ist
    ``spot_eur_kwh`` bereits der Endpreis (kein USt/Aufschlag). Modul 3 folgt
    ``fixed_price_horizon`` (fest) bzw. ``add_modul3_to_horizon`` (dynamisch,
    nur mit ``add_to_curve``).
    """
    utc = [_as_utc(h) for h in hours]
    profile = modul3 if (spec.modul3 and modul3 is not None and modul3.enabled) else None
    if spec.kind == KIND_FIXED:
        base = [float(spec.energy_price_eur_kwh)] * len(utc)
        if profile is not None:
            base = [
                max(0.0, b + _zone_fee(profile, h, tz, fixed=True)) for b, h in zip(base, utc)
            ]
        return base, 0

    raw = [spot_eur_kwh.get(h) for h in utc]
    spot, missing = _fill_missing(raw, utc, tz)
    if spec.use_actual_prices:
        prices = spot
    else:
        factor = 1.0 + max(0.0, spec.vat_percent) / 100.0
        prices = [s * factor + spec.markup_eur_kwh for s in spot]
    if profile is not None and profile.add_to_curve:
        prices = [p + _zone_fee(profile, h, tz, fixed=False) for p, h in zip(prices, utc)]
    return prices, missing


# ---------------------------------------------------------------- Abrechnung


def bill_parts(
    grid_in: Sequence[float],
    grid_out: Sequence[float],
    prices: Sequence[float],
    spec: TariffSpec,
    months_covered: float,
) -> tuple[float, float, float]:
    """Strombezug, Einspeisevergütung und Grundgebühr in €. Die Vergütung ist positiv."""
    imported = sum(i * p for i, p in zip(grid_in, prices))
    credited = sum(grid_out) * spec.feed_in_price_eur_kwh
    return imported, credited, spec.base_fee_eur_month * months_covered


def bill(
    grid_in: Sequence[float],
    grid_out: Sequence[float],
    prices: Sequence[float],
    spec: TariffSpec,
    months_covered: float,
) -> float:
    """Netto in €: Bezug − Einspeisevergütung + Grundgebühr."""
    imported, credited, base = bill_parts(grid_in, grid_out, prices, spec, months_covered)
    return imported - credited + base


def _monthly(
    grid_in: Sequence[float],
    grid_out: Sequence[float],
    prices: Sequence[float],
    spec: TariffSpec,
    months: Sequence[int],
) -> list[float]:
    net, _, _ = _monthly_parts(grid_in, grid_out, prices, spec, months)
    return net


def _monthly_parts(
    grid_in: Sequence[float],
    grid_out: Sequence[float],
    prices: Sequence[float],
    spec: TariffSpec,
    months: Sequence[int],
) -> tuple[list[float], list[float], list[float]]:
    """Monatswerte unskaliert: Netto, Strombezug, Einspeisevergütung."""
    net = [0.0] * 12
    imported = [0.0] * 12
    credited = [0.0] * 12
    fee = spec.base_fee_eur_month * _MONTHS_PER_HOUR
    rate = spec.feed_in_price_eur_kwh
    for i, o, p, m in zip(grid_in, grid_out, prices, months):
        bought = i * p
        paid = o * rate
        imported[m] += bought
        credited[m] += paid
        net[m] += bought - paid + fee
    return net, imported, credited


# ---------------------------------------------------------------- Akku-Simulation


class _Battery:
    """Akku mit Round-Trip-Wirkungsgrad je Richtung sqrt(η), AC-seitige Leistungen."""

    def __init__(self, b: BatterySpec) -> None:
        self.cap = max(0.0, b.capacity_kwh)
        self.floor = self.cap * max(0.0, b.floor_pct) / 100.0
        self.ceil = max(self.floor, self.cap * min(100.0, b.ceiling_pct) / 100.0)
        eff = b.efficiency if 0.0 < b.efficiency <= 1.0 else 0.9
        self.eta = math.sqrt(eff)
        self.max_charge = max(0.0, b.max_charge_kw)
        self.max_discharge = max(0.0, b.max_discharge_kw)
        self.stored = self.floor
        self.throughput = 0.0   # gespeicherte kWh rein + raus

    def charge(self, ac_kwh: float) -> float:
        """Lädt bis zu ``ac_kwh`` (AC); gibt die tatsächlich aufgenommene AC-Energie zurück."""
        ac = max(0.0, min(ac_kwh, (self.ceil - self.stored) / self.eta))
        self.stored += ac * self.eta
        self.throughput += ac * self.eta
        return ac

    def discharge(self, need_kwh: float) -> float:
        """Entlädt für ``need_kwh`` AC-Bedarf; gibt die gelieferte AC-Energie zurück."""
        out = max(0.0, min(need_kwh, (self.stored - self.floor) * self.eta))
        self.stored -= out / self.eta
        self.throughput += out / self.eta
        return out


def _step(
    batt: _Battery, net: float, grid_charge: float, release: bool
) -> tuple[float, float, float]:
    """Eine Stunde → (Bezug, Einspeisung, aus dem Netz geladen)."""
    rate_left = batt.max_charge
    a = batt.charge(min(grid_charge, rate_left)) if grid_charge > 0.0 else 0.0
    rate_left -= a
    if net >= 0.0:
        used = batt.charge(min(net, rate_left))
        return 0.0, net - used, a
    need = -net
    delivered = batt.discharge(min(need, batt.max_discharge)) if release else 0.0
    return need - delivered + a, 0.0, a


def simulate_self_consumption(
    records: Sequence[Any], battery: BatterySpec
) -> SimResult:
    """E3DC-Standard: Überschuss lädt, Defizit entlädt bis zum Boden. Start auf Boden."""
    batt = _Battery(battery)
    grid_in: list[float] = []
    grid_out: list[float] = []
    for r in records:
        imp, exp, _ = _step(batt, r.pv_kwh - r.house_kwh, 0.0, True)
        grid_in.append(imp)
        grid_out.append(exp)
    cycles = batt.throughput / (2.0 * batt.cap) if batt.cap > 0 else 0.0
    return SimResult(grid_in=grid_in, grid_out=grid_out, cycles=cycles)


def _horizon_end(local_ordinals: list[int], i: int, days_ahead_known: int) -> int:
    """Index nach dem letzten bekannten Slot (Tagesende heute bzw. morgen)."""
    return bisect_right(local_ordinals, local_ordinals[i] + days_ahead_known - 1)


def simulate_maestro(
    records: Sequence[Any],
    prices: Sequence[float],
    battery: BatterySpec,
    feed_in_price_eur_kwh: float,
    tz: _dt.tzinfo,
    *,
    day_ahead_known: bool = False,
    replan_local_hours: tuple[int, ...] | None = DEFAULT_REPLAN_HOURS,
) -> SimResult:
    """Preisgesteuerter Akku mit ``plan_price_charging``.

    Zum Planzeitpunkt sind Preise bis Ende des heutigen Ortstags bekannt, ab
    13:00 Ortszeit bis Ende morgen (``day_ahead_known=True``: immer, für
    Festpreise). Die Prognose ist Ist-PV/Ist-Verbrauch des Horizonts (Faktoren
    ``pv_factor``/``consumption_safety_factor`` wie live). Ausgeführt wird gegen
    die Ist-Stunde: Netzladung ``a`` (Leistung/Kapazität begrenzt), PV-Überschuss
    lädt, Defizit entlädt nur bei ``release``, sonst Netzbezug.

    ``replan_local_hours``: Ortsstunden, zu denen neu geplant wird; ``None`` =
    jede Stunde. Dazwischen wird der letzte Plan Slot für Slot befolgt.
    """
    n = len(records)
    batt = _Battery(battery)
    local = [r.timestamp.astimezone(tz) for r in records]
    ordinals = [t.toordinal() for t in local]
    pv = [max(0.0, r.pv_kwh) for r in records]
    house = [max(0.0, r.house_kwh) for r in records]
    grid_in: list[float] = []
    grid_out: list[float] = []
    grid_charge = 0.0
    plan: PricePlan | None = None
    plan_start = 0
    plan_len = 0
    for i in range(n):
        offset = i - plan_start
        need_plan = plan_len == 0 or offset >= plan_len
        if not need_plan and (replan_local_hours is None or local[i].hour in replan_local_hours):
            # Pro Ortsstunde nur einmal neu planen (Herbst-DST wiederholt eine Stunde).
            need_plan = i == 0 or local[i - 1].hour != local[i].hour
        if need_plan:
            known_days = 2 if (day_ahead_known or local[i].hour >= DAY_AHEAD_HOUR) else 1
            end = _horizon_end(ordinals, i, known_days)
            plan_start, plan_len = i, end - i
            window = prices[i:end]
            if max(window) - min(window) < _EPS:
                plan = None
            else:
                plan = plan_price_charging(
                    slot_hours=[1.0] * plan_len,
                    prices=list(window),
                    consumption_kwh=house[i:end],
                    pv_kwh=pv[i:end],
                    soc_pct=batt.stored / batt.cap * 100.0 if batt.cap > 0 else 0.0,
                    capacity_kwh=battery.capacity_kwh,
                    floor_pct=battery.floor_pct,
                    ceiling_pct=battery.ceiling_pct,
                    max_charge_kw=battery.max_charge_kw,
                    budget_kwh=battery.max_charge_kw * plan_len,
                    max_discharge_kw=battery.max_discharge_kw,
                    efficiency=battery.efficiency,
                    min_spread=battery.min_spread,
                    wear_eur_per_kwh=battery.wear_eur_per_kwh,
                    feed_in_price=feed_in_price_eur_kwh,
                    consumption_safety_factor=battery.consumption_safety_factor,
                    pv_factor=battery.pv_factor,
                )
            offset = 0
        if plan is None:
            a, release = 0.0, True
        else:
            a, release = plan.grid_charge_kwh[offset], plan.release[offset]
        imp, exp, charged = _step(batt, pv[i] - house[i], a, release)
        grid_in.append(imp)
        grid_out.append(exp)
        grid_charge += charged
    cycles = batt.throughput / (2.0 * batt.cap) if batt.cap > 0 else 0.0
    return SimResult(grid_in, grid_out, grid_charge_kwh=grid_charge, cycles=cycles)


def calibration_pct(records: Sequence[Any], self_consumption_sim: SimResult) -> float:
    """Abweichung des simulierten vom echten Netzbezug in % (positiv = Sim zu hoch)."""
    real = sum(r.grid_in_kwh for r in records)
    sim = sum(self_consumption_sim.grid_in)
    if real <= _EPS:
        return 0.0 if sim <= _EPS else 100.0
    return (sim - real) / real * 100.0


# ---------------------------------------------------------------- Vergleich


def run_comparison(
    records: Sequence[Any],
    tariffs: Sequence[TariffSpec],
    battery: BatterySpec,
    spot_eur_kwh: Mapping[_dt.datetime, float],
    modul3: Modul3Profile | None,
    tz: _dt.tzinfo,
    actual_prices: Mapping[_dt.datetime, float] | None = None,
    *,
    replan_local_hours: tuple[int, ...] | None = DEFAULT_REPLAN_HOURS,
) -> ComparisonResult:
    """Alle Tarife doppelt abrechnen. Der erste Tarif ist der aktuelle.

    Gesamtwerte (Kosten, Netzladung, Zusatzzyklen) werden bei weniger als 365
    Tagen auf ein Jahr hochgerechnet; die Monatswerte bleiben unskaliert.
    Unter ``MIN_DAYS`` Tagen kommt nur ``status="too_little_data"``.
    """
    records = sorted(records, key=lambda r: r.timestamp)
    days = len(records) / 24.0
    if days < MIN_DAYS:
        return ComparisonResult(status=STATUS_TOO_LITTLE, days_covered=days)
    scaled = days < YEAR_DAYS
    scale = YEAR_DAYS / days if scaled else 1.0
    months_covered = len(records) * _MONTHS_PER_HOUR

    hours = [r.timestamp for r in records]
    months = [h.astimezone(tz).month - 1 for h in hours]
    real_in = [r.grid_in_kwh for r in records]
    real_out = [r.grid_out_kwh for r in records]

    selfcons = simulate_self_consumption(records, battery)
    result = ComparisonResult(
        days_covered=days,
        scaled_to_year=scaled,
        calibration_pct=calibration_pct(records, selfcons),
    )
    for spec in tariffs:
        if spec.kind == KIND_DYNAMIC and spec.use_actual_prices:
            source: Mapping[_dt.datetime, float] = actual_prices or {}
        else:
            source = spot_eur_kwh
        prices, missing = hourly_prices(spec, hours, source, modul3, tz)
        maestro = simulate_maestro(
            records,
            prices,
            battery,
            spec.feed_in_price_eur_kwh,
            tz,
            day_ahead_known=spec.kind == KIND_FIXED,
            replan_local_hours=replan_local_hours,
        )
        real_import, real_credit, base_fee = bill_parts(
            real_in, real_out, prices, spec, months_covered
        )
        sim_import, sim_credit, _ = bill_parts(
            maestro.grid_in, maestro.grid_out, prices, spec, months_covered
        )
        monthly_real, monthly_import_real, monthly_credit_real = _monthly_parts(
            real_in, real_out, prices, spec, months
        )
        monthly_sim, monthly_import_sim, monthly_credit_sim = _monthly_parts(
            maestro.grid_in, maestro.grid_out, prices, spec, months
        )
        result.tariffs.append(
            TariffResult(
                key=spec.key,
                name=spec.name,
                kind=spec.kind,
                cost_real_flows_eur=(real_import - real_credit + base_fee) * scale,
                cost_maestro_eur=(sim_import - sim_credit + base_fee) * scale,
                monthly_real_flows_eur=monthly_real,
                monthly_maestro_eur=monthly_sim,
                grid_charge_kwh=maestro.grid_charge_kwh * scale,
                extra_cycles=(maestro.cycles - selfcons.cycles) * scale,
                missing_price_hours=missing,
                feed_in_price_eur_kwh=spec.feed_in_price_eur_kwh,
                import_real_eur=real_import * scale,
                feed_in_real_eur=real_credit * scale,
                base_fee_eur=base_fee * scale,
                import_maestro_eur=sim_import * scale,
                feed_in_maestro_eur=sim_credit * scale,
                monthly_import_real_eur=monthly_import_real,
                monthly_feed_in_real_eur=monthly_credit_real,
                monthly_import_maestro_eur=monthly_import_sim,
                monthly_feed_in_maestro_eur=monthly_credit_sim,
            )
        )
    if result.tariffs:
        current = result.tariffs[0].cost_real_flows_eur
        for t in result.tariffs:
            t.savings_real_flows_vs_current_eur = current - t.cost_real_flows_eur
            t.savings_maestro_vs_current_eur = current - t.cost_maestro_eur
    return result
