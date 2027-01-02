"""Pure rule engine for E3DC Maestro – no I/O, fully unit-testable.

Seasonal calculations use daylight-length-based interpolation derived from
the Spencer/Cooper astronomical sunrise/sunset formulas (location-aware,
latitude-dependent). No fixed day-of-year constants.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field, replace
from datetime import datetime, time
from typing import Any

from .const import MIN_RESERVE_RELEASE_MARGIN
from .control_tariff import (  # noqa: F401
    TARIFF_HIGH,
    TARIFF_LOW,
    TARIFF_NORMAL,
    TariffSchedule,
    TariffSlot,
    active_tariff_slot,
    current_tariff_class,
    tariff_schedule_from_params,
)
from .gate_trace import (
    GateTrace,
    eq,
    eval_gate,
    ge,
    gt,
    is_false,
    is_true,
    le,
    lt,
    not_ge,
    not_gt,
    not_le,
    not_lt,
    term,
)
from .grid_charge_need import (
    grid_charge_even_power_w,
    grid_charge_jit_due,
    low_slot_hours_left,
)

_LOGGER = logging.getLogger(__name__)


# E3DC corrects the SoC by up to 2 % after a charge ends, without any battery
# current (Issue #69). A held reserve therefore releases discharge only from
# this many % above the hold level.
RESERVE_RELEASE_MARGIN = 3.0


# ──────────────────────────────────────────────────────────────────────────────
# Data structures
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class MaestroState:
    """Current measured values, read from HA sensor entities."""
    soc: float               # % 0-100
    pv_power: float          # W, positive = generating (Haupt-PV + Zusatz)
    house_power: float       # W, positive = consuming (PURE Haushalt OHNE Wallbox)
    grid_power: float        # W, positive = feed-in to grid
    battery_power: float     # W, positive = charging
    # Fremd-WR / Additional Production (W). 0 wenn nicht konfiguriert.
    # pv_power enthält diesen Anteil bereits — Panel zeigt ihn als eigenen Knoten.
    additional_pv_power: float = 0.0
    pv_forecast_remaining_kwh: float | None = None  # remaining PV today (kWh, P50)
    # Konservative P10-Restprognose (kWh) für das Spreading-Gate. None → Fallback
    # auf pv_forecast_remaining_kwh (P50).
    pv_forecast_remaining_p10_kwh: float | None = None
    # Wallbox-Verbrauch separat (W). 0 wenn nicht konfiguriert. Wird NICHT in
    # die Optimierungs-/Korridor-Logik einbezogen, damit EV-Spitzen nicht den
    # Hausverbrauch verfälschen. Reine Telemetrie + getrennter kWh-Zähler.
    wallbox_power: float = 0.0
    # Auto angesteckt und wartet auf Solarstrom (vom Coordinator gesetzt, siehe
    # ``wallbox_waiting_state``). Nur dann greift der Wallbox-Vorrang.
    wallbox_waiting: bool = False
    # Preis in EUR/kWh aus dem Preis-Sensor, auch wenn „Dynamischer Tarif“ aus
    # ist. Nur die Wallbox liest ihn (siehe ``wallbox_target``).
    wallbox_price: float | None = None
    # EVCC state (D1)
    evcc_charging: bool = False          # True when EV is actively charging
    evcc_mode: str | None = None         # EVCC charging mode: "now", "pv", "minpv", …
    # Phase D: rolling consumption statistics from HA Recorder
    consumption_avg_w_24h: float | None = None        # rolling 24h average house power (W)
    consumption_avg_w_ht_window: float | None = None  # rolling average house power (W) in HT-slot hours
    consumption_data_days: int = 0                    # how many days of stats are available
    # F1+: Forward-Looking (vorausschauende Ladung)
    tomorrow_pv_kwh: float | None = None              # morgen erwarteter PV-Ertrag (kWh)
    tomorrow_consumption_kwh: float | None = None     # morgen erwarteter Verbrauch (kWh, wochentagspezifisch)
    # Energie, die nach dem laufenden günstigen Fenster bis zum nächsten im
    # Akku sein muss (kWh, siehe grid_charge_need). None = keine Profile.
    low_slot_need_kwh: float | None = None
    # Schwacher-PV-Tag: Tagesprognose + Referenz-Peak aus PV-Statistik
    pv_forecast_today_kwh: float | None = None        # heute erwarteter Tagesertrag (kWh, Solcast prognose_heute)
    pv_stats_peak_kwh: float | None = None            # historischer Tages-Peak (kWh) aus PV-Statistik
    # Bereits erzeugte PV heute (Haupt + Zusatz, kWh). Zusammen mit
    # pv_forecast_remaining_kwh → erwarteter Tagesertrag für die Quote.
    pv_produced_today_kwh: float | None = None
    # Rohwerte vor EWMA (Coordinator); für Schwacher-PV-Tag-Surplus ohne Glättungs-Lag
    pv_power_instant: float | None = None
    house_power_instant: float | None = None
    # Relevante DWD-Unwetterwarnung (Ereignisname), vom Coordinator gesetzt;
    # None = keine. Wirkt nur mit ``storm_reserve_enabled``.
    storm_warning: str | None = None


@dataclass
class MaestroParams:
    """Configuration parameters (from config entry options)."""
    # System
    inverter_power: float = 12000
    max_charge_power: float = 3000
    # Entlade-Obergrenze (RSCP system-battery-discharge-max); None → max_charge_power.
    max_discharge_power: float | None = None
    min_charge_power: float = 300
    installed_kwp: float = 10.0
    feed_in_limit_percent: float = 70.0
    advanced_corridor: bool = False
    lower_corridor: float = 500
    upper_corridor: float = 1500
    # Season
    charge_threshold: float = 0  # 0 = Notladung aus (kein Laden aus dem Netz)
    charge_target: float = 85
    winter_minimum_hour: float = 11
    summer_maximum_hour: float = 14
    summer_charge_end: float = 18.5
    # HT
    ht_enabled: bool = False
    ht_on: float = 5
    ht_off: float = 21
    ht_min: float = 50
    ht_sockel: float = 10
    ht_sat: bool = True
    ht_sun: bool = True
    # Dynamic tariff
    dynamic_tariff_enabled: bool = False
    cheap_threshold: float = 0.10
    # Sicherheitsgrenze pro Kalendertag (kWh), 0 = keine. Plant nicht mit,
    # stoppt nur die Netzladung, wenn sie erreicht ist.
    max_grid_charge_kwh: float = 0.0
    # Aktive Netzladung im low-Slot (NT-Fenster). Unabhängig vom tariff_mode:
    # lädt AKTIV aus dem Netz bis low_slot_target_soc.
    low_slot_grid_charge_enabled: bool = False
    low_slot_target_soc: float = 60.0
    # Prognosebasiert: nur so viel nachladen, wie bis zum nächsten günstigen
    # Fenster nötig (low_slot_target_soc wird dann zur Obergrenze).
    low_slot_forecast_based: bool = False
    # Im low-Slot die Entladung sperren, solange Just-in-Time auf den Start
    # wartet und sobald das Netzlade-Ziel erreicht ist (Haus läuft aus dem
    # günstigen Netz). Sonst entlädt der Akku und lädt kurz darauf wieder nach
    # (Lade-/Entlade-Schwingen, Issue #15).
    low_slot_hold_discharge: bool = True
    # Just-in-Time (#33): Netzladung erst starten, wenn die Restzeit im
    # günstigen Fenster knapp für Volllast bis zum Ziel reicht — PV zuerst.
    low_slot_grid_charge_jit: bool = True
    # Ohne Just-in-Time: Netzladung über das Fenster verteilen statt mit voller
    # Leistung; das Ziel ist kurz vor Fensterende erreicht.
    low_slot_grid_charge_even: bool = False
    # Preisplan (Schattenmodus): Plan aus der Preiskurve berechnen und anzeigen.
    price_plan_enabled: bool = False
    # Beta: Plan steuert den Akku (Netzladung + Entladung halten) statt nur anzuzeigen.
    price_plan_active: bool = False
    price_plan_max_soc: float = 90.0
    price_plan_min_spread: float = 0.03     # €/kWh Mindestgewinn (Verluste/Verschleiß separat)
    price_plan_efficiency: float = 0.90     # Laden × Entladen
    price_plan_safety_factor: float = 1.15  # Verbrauchs-Sicherheitsfaktor
    # "dynamic_auto" rechnet den Preisplan mit festen Werten, sonst gelten die drei oben.
    grid_charge_strategy: str = ""
    # Phase C: explicit tariff slot schedule (optional override).
    # If None, a schedule is derived from the legacy ht_*/cheap_threshold fields.
    tariff_schedule: TariffSchedule | None = None
    # Modul-3 live slots (runtime only, built from options; never stored).
    derived_tariff_slots: tuple[TariffSlot, ...] = ()
    # PV forecast (charge delay)
    pv_forecast_enabled: bool = False
    pv_forecast_threshold_kwh: float = 5.0
    battery_capacity_kwh: float = 10.0
    pv_forecast_safety_factor: float = 1.2
    # Schwacher-PV-Tag: Akku-Priorität an bewölkten Tagen
    # Verhältnis Tagesprognose / Referenz-Sommertag ≤ Schwelle → Spreading aus,
    # Korridor-Pause aus, voller PV-Überschuss in den Akku.
    low_yield_priority_enabled: bool = True
    low_yield_threshold: float = 0.5                # Anteil 0–1
    low_yield_reference_kwh: float = 0.0            # 0 = automatisch (kWp + Statistik)
    low_yield_reference_kwh_per_kwp: float = 5.5    # Faktor für kWp-Baseline
    # Phase 3: opt-in, skaliert die kWp-Baseline-Referenz saisonal über
    # daylight_factor() (kürzerer Wintertag → niedrigere Referenz), damit
    # binary_sensor.e3dc_maestro_schwacher_pv_tag im Winter nicht praktisch
    # jeden Tag als "schwach" markiert. Default False = Altverhalten
    # (fixe Referenz das ganze Jahr), damit bestehende Installationen sich
    # nicht ohne explizite Zustimmung ändern.
    low_yield_reference_seasonal: bool = False
    # Wallbox
    wallbox_enabled: bool = False
    wallbox_min_current: float = 6
    wallbox_max_current: float = 16
    wallbox_phases: int = 3
    wallbox_min_surplus: float = 1400
    # Wallbox-Netzschutz: hält die Akku-Entladung offen, solange eine Wallbox
    # aktiv lädt (wallbox_power > threshold). Oberstes Ziel: kein Netzbezug –
    # Defizite werden aus dem Hausakku gedeckt (auch wenn der Akku das Auto
    # mitversorgt). Provider-agnostisch, rein leistungsbasierter Trigger.
    wallbox_discharge_guard_enabled: bool = True
    wallbox_discharge_guard_threshold_w: float = 1000.0
    # Wallbox-Vorrang: wartet ein angestecktes Auto auf Solarstrom
    # (``state.wallbox_waiting``), begrenzt Maestro die PV-Akkuladung auf den
    # Überschuss oberhalb der maximalen Wallbox-Leistung. Unter
    # ``wallbox_priority_min_soc`` hat der Akku wieder Vorrang.
    wallbox_priority_enabled: bool = False
    wallbox_priority_min_soc: float = 20.0
    # Lademodus (Maestro-gesteuert): solar | solar_grid | now | off. Preisgrenze
    # (EUR/kWh) für "solar_grid"; None = keine Netzladung.
    # ``wallbox_battery_to_car``: Akku darf bei Netzladung des Autos mitversorgen.
    wallbox_mode: str = "solar"
    wallbox_max_price: float | None = None
    wallbox_battery_to_car: bool = False
    # Heat pump
    hp_enabled: bool = False
    hp_min_surplus: float = 2000
    hp_subtract_battery: bool = False
    hp_off_surplus: float = 0
    hp_surplus_delay_minutes: float = 5
    hp_shadow: bool = False
    hp_max_price: float = 0.15
    hp_min_run_minutes: int = 20
    hp_min_pause_minutes: int = 15
    hp_time_start: str = "06:00"
    hp_time_end: str = "22:00"
    # Failsafe
    watchdog_timeout: int = 10
    # A1: SoC hysteresis (applied in coordinator before calling decide)
    soc_hysteresis_percent: float = 2.0
    reserve_release_margin: float = RESERVE_RELEASE_MARGIN
    # A2: Charge-power ramp (applied in coordinator after calling decide)
    charge_ramp_w_per_cycle: int = 200
    # B1: Seasonal emergency reserve
    seasonal_reserve_enabled: bool = False
    reserve_winter_percent: float = 30
    reserve_equinox_percent: float = 15
    seasonal_grid_charge_enabled: bool = False
    # Phase D: consumption-adaptive reserves (override static seasonal/HT-min when
    # enough recorder history is available). Default off → legacy behaviour.
    adaptive_reserve_enabled: bool = False
    adaptive_reserve_lookback_days: int = 14   # how many days of stats to query
    adaptive_reserve_min_days: int = 7         # require ≥ N days of data, else fall back
    adaptive_reserve_safety_factor: float = 1.3  # multiplier on rolling average kWh need
    adaptive_reserve_min_soc: float = 5.0      # never recommend below this floor (%)
    adaptive_reserve_max_soc: float = 35.0     # cap recommendation at this ceiling (%)
    # D1: EVCC integration
    evcc_enabled: bool = False
    evcc_now_value: str = "now"  # State-Wert der den 'Sofortladen'-Modus signalisiert
    evcc_discharge_limit_w: float = 0  # max Entladeleistung bei EVCC Now-Modus (W, 0 = vollständig sperren)
    # Entladung bei Sofortladen laufend auf den Hausverbrauch begrenzen statt auf
    # den festen Wert. Braucht eine eigene Wallbox-Messung, sonst gilt der feste Wert.
    evcc_house_limit_enabled: bool = False
    # Sofortladen lädt den Akku zusätzlich aus dem Netz bis charge_target
    # (z. B. Arbeitgeber zahlt die Wallbox). Nur bei tariff_mode "dynamic".
    evcc_grid_charge_enabled: bool = False
    # E2: Prognosebasiertes Spreading (Ladeverteilung)
    spreading_enabled: bool = True
    spreading_target_soc: float = 100.0  # Ziel-SoC für die Ladeverteilung (Standard: 100 %)
    # E3/Phase 1: Curtailment Guard
    curtailment_guard_enabled: bool = True
    curtailment_activation_w: float = 1500  # W – Hysterese-Einschaltschwelle
    curtailment_release_w: float = 500      # W – Hysterese-Ausschaltschwelle
    # Phase 2: Untere-Korridor-Pause
    lower_corridor_pause_enabled: bool = True
    # Phase 4: Two-Tier Ladeende
    two_tier_enabled: bool = False
    charge_target_late: float = 95.0      # % SoC – spätes Ziel nach charge_end_h (z.B. 95 %)
    late_charge_end_h: float = 20.0       # Stunde bis zu der Nachladung möglich (z.B. 20:00)
    # Phase 6: Morning Pre-Discharge
    morning_discharge_mode: str = "off"   # off | passive | active_house | active_grid
    morning_unload_soc: float = 40.0      # % SoC Entlade-Ziel
    morning_unload_start_soc: float = 60.0  # % SoC Einschalt-Schwelle
    pre_discharge_offset_h: float = 4.0  # h vor Ladeende-Start
    pre_discharge_max_power_w: float = 2000  # W max. Entladeleistung
    pre_discharge_safety_factor: float = 1.3  # Prognose-Sicherheitsfaktor
    pre_discharge_tibber_auto: bool = False   # Tibber-gesteuerte Auto-Hochstufung
    morning_grid_export_threshold: float = 0.15  # €/kWh – Preis für active_grid-Hochstufung
    # Phase 7: Astro-Modus
    astro_enabled: bool = False
    astro_latitude: float = 48.0         # Breitengrad (Dezimalgrad)
    astro_longitude: float = 11.0        # Längengrad (Dezimalgrad)
    charge_end_sunset_offset_h: float = -2.0   # h relativ zu Sonnenuntergang (negativ = vorher)
    charge_start_sunrise_offset_h: float = 2.0  # h nach Sonnenaufgang
    # F0: Flat-Curve / Morning-Cap + Gentle-Charge
    morning_cap_enabled: bool = False
    morning_cap_soc: float = 30.0       # % SoC ceiling until morning_cap_until_h
    morning_cap_until_h: float = 9.0    # h local time: cap is active before this hour
    # Mindest-SoC, der vor pv_delay/astro_wait erreicht werden muss
    # (0 = Floor deaktiviert, Standardverhalten).
    delay_min_soc: float = 0.0
    gentle_charge_enabled: bool = False
    gentle_charge_factor: float = 0.35  # scale charge power (not during guard/emergency)
    # G0: Hard SoC Limit (Akku-Schonung) – aktiver Lade-Stop oberhalb des Deckels.
    # Curtailment Guard bleibt funktional (überschreibt den Deckel, damit
    # sonst abgeregelte PV-Leistung weiter in den Akku gepuffert werden kann).
    hard_soc_limit_enabled: bool = False
    hard_soc_limit: float = 80.0        # % SoC – harter Maximalwert
    # Schnelllade-Boden: bis floor_soc mit vollem PV-Überschuss laden,
    # danach startet die Tagesrampe vom Floor aus statt von 20 %.
    fast_charge_floor_enabled: bool = False
    fast_charge_floor_soc: float = 40.0  # % SoC – Schnelllade-Boden
    # Tagesrampe aus: keine Tagesrampe, kein Spreading-Cap. Der Akku nimmt bis zum
    # Ladeende-Ziel den vollen PV-Überschuss auf (wie ein Boden auf charge_target).
    charge_ramp_disabled: bool = False
    # F1+: Forward-Looking (vorausschauende Ladung)
    forward_looking_enabled: bool = False
    forward_looking_max_soc: float = 100.0
    # F3: Auto-Optimierungs-Modus
    auto_mode_enabled: bool = False
    auto_mode_objective: str = "self_consumption"  # self_consumption | cost | co2
    # v0.2.0: Tariff mode + cost tracking
    # "fixed"   → Netzladung außer Notfall/Feed-in-Schutz/Curtailment kategorisch verboten
    # "dynamic" → Netzladung bei TARIFF_LOW erlaubt (bisheriges Verhalten)
    tariff_mode: str = "fixed"
    fixed_buy_price: float = 0.30   # €/kWh Bezug (fester Tarif)
    feed_in_price: float = 0.08     # €/kWh Einspeisevergütung
    battery_capex_eur: float = 8000.0      # € Anschaffung (für Wear-Cost im Optimizer)
    battery_total_cycles: float = 5000.0   # Vollzyklen Lebensdauer
    # Manuelle Erzwingung der Akku-Entladung (Dashboard-Schalter)
    force_discharge_power_w: float = 3000.0
    # Manuelle Entladesperre: max. erlaubte Entladeleistung (0 = voll sperren)
    discharge_lock_power_w: float = 0.0
    # Feste Notstromreserve aus dem Cockpit. Wenn aktiv, ersetzt sie die
    # saisonale und die verbrauchsadaptive Reserve.
    fixed_reserve_enabled: bool = False
    fixed_reserve_soc: float = 20.0
    # DWD-Unwetterreserve: hebt die Reserve während einer relevanten Warnung
    # (ab ``storm_min_level``, ``storm_lead_hours`` vor Beginn) auf
    # ``storm_reserve_soc``. Netzladung dorthin nur mit eigenem Schalter.
    storm_reserve_enabled: bool = False
    storm_reserve_soc: float = 50.0
    storm_grid_charge_enabled: bool = False
    storm_min_level: int = 3
    storm_lead_hours: float = 6.0
    # Im Notstrom hält Maestro Wallbox und Wärmepumpe an. Mit dem Schalter
    # dürfen sie wieder, aber erst ``outage_loads_delay_min`` nach Ausfallbeginn.
    outage_loads_enabled: bool = False
    outage_loads_delay_min: float = 15.0


@dataclass(frozen=True)
class PricePlanAction:
    """Aktuelle Handlungsempfehlung des Preisplans für diesen Regeltakt."""

    charge_now: bool = False
    hold_now: bool = False
    target_soc: float | None = None
    message: str = ""


@dataclass
class MaestroDecision:
    """What the rule engine decided to do this tick."""
    phase: str                              # see const.ALL_PHASES
    reason: str                             # human-readable explanation
    # Battery / power limits
    charge_power_limit: float | None = None  # W  (None = clear limits)
    discharge_power_limit: float | None = None
    power_mode: str | None = None           # see POWER_MODE_* constants
    manual_charge_kwh: float | None = None  # only set if manual charge needed
    # Wallbox
    wallbox_current: float | None = None
    wallbox_off: bool = False
    # Heat pump
    hp_on: bool | None = None               # None = no change
    # Monitoring helpers
    target_soc: float | None = None         # calculated target SoC for this time
    target_charge_power: float | None = None
    feed_in_excess_w: float | None = None   # W above feed-in limit when PHASE_FEED_IN_LIMIT
    # Schwacher-PV-Tag / Prognose-Gate: True wenn Abschnitt 6.96 (Akku-Priorität)
    # diesen Tick tatsächlich gegriffen hat. Für den Ramp-Bypass (A2) statt des
    # Ganztags-Flags ``low_yield_day_active``, damit der Anlauf-Bypass nur im
    # tatsächlich aktiven Prioritäts-Zweig gilt.
    battery_priority: bool = False
    # Gate-Protokoll (Warum-Feature): welche Gates geprüft wurden und welches
    # gewonnen hat. None, solange der Abschnitt noch nicht verdrahtet ist.
    trace: GateTrace | None = None


# ──────────────────────────────────────────────────────────────────────────────
# Seasonal math (daylight-length-based, location-aware)
# ──────────────────────────────────────────────────────────────────────────────

def _day_of_year(dt: datetime) -> int:
    return dt.timetuple().tm_yday


def daylight_factor(dt: datetime, params: MaestroParams) -> float:
    """Return a seasonal factor in [0.0, 1.0] based on actual daylight length.

    0.0 = winter solstice (shortest day), 1.0 = summer solstice (longest day).
    Uses the Spencer/Cooper astronomical model via astro_sunrise_sunset(), so
    the result is location-aware (depends on params.astro_latitude).
    Clamped to [0, 1] to handle edge cases near polar latitudes.
    """
    sunrise_h, sunset_h = astro_sunrise_sunset(dt, params)
    daylight = sunset_h - sunrise_h

    # Reference daytimes at solstices (same year and timezone as dt)
    dt_winter = dt.replace(month=12, day=21, hour=12, minute=0, second=0, microsecond=0)
    dt_summer = dt.replace(month=6, day=21, hour=12, minute=0, second=0, microsecond=0)

    sr_w, ss_w = astro_sunrise_sunset(dt_winter, params)
    l_min = ss_w - sr_w

    sr_s, ss_s = astro_sunrise_sunset(dt_summer, params)
    l_max = ss_s - sr_s

    if l_max <= l_min:
        return 0.5  # degenerate: equatorial or polar

    return max(0.0, min(1.0, (daylight - l_min) / (l_max - l_min)))


def seasonal_charge_end_hour(dt: datetime, params: MaestroParams) -> float:
    """Return the charge-end hour for today based on season.

    If astro_enabled: sunset + charge_end_sunset_offset_h (real astronomy).
    Otherwise: daylight-length-based linear interpolation between
    winter_minimum_hour (shortest day) and summer_charge_end (longest day).
    """
    if params.astro_enabled:
        _, sunset_h = astro_sunrise_sunset(dt, params)
        return sunset_h + params.charge_end_sunset_offset_h

    factor = daylight_factor(dt, params)
    return params.winter_minimum_hour + (params.summer_charge_end - params.winter_minimum_hour) * factor


def ht_min_dynamic(dt: datetime, params: MaestroParams) -> float:
    """Daylight-length-based HT minimum SoC reserve.

    At winter solstice (factor=0) → ht_min (e.g. 50 %)
    At summer solstice (factor=1) → ht_sockel (e.g. 10 %)
    """
    factor = daylight_factor(dt, params)
    return params.ht_min + (params.ht_sockel - params.ht_min) * factor


def target_soc_for_time(dt: datetime, params: MaestroParams) -> float:
    """Return the SoC target that should be reached by charge-end time today.

    Phase 4 – Two-Tier:
    - Before charge_end_h:  linear ramp from morning_anchor to charge_target
    - charge_end_h – late_charge_end_h: linear ramp charge_target → charge_target_late
    - After late_charge_end_h:  hold charge_target_late
    """
    charge_end_h = seasonal_charge_end_hour(dt, params)
    hour_now = dt.hour + dt.minute / 60

    # Two-Tier late window
    if params.two_tier_enabled and hour_now >= charge_end_h:
        late_end = params.late_charge_end_h
        if hour_now >= late_end:
            return params.charge_target_late
        window = max(late_end - charge_end_h, 0.001)
        fraction = (hour_now - charge_end_h) / window
        return params.charge_target + (params.charge_target_late - params.charge_target) * fraction

    # Before or at charge-end: standard linear ramp
    if hour_now >= charge_end_h or params.charge_ramp_disabled:
        return params.charge_target
    morning_anchor = max(20.0, params.charge_threshold)
    # Schnelllade-Boden: Rampe startet vom Floor-SoC statt von 20 %
    if params.fast_charge_floor_enabled:
        morning_anchor = max(morning_anchor, params.fast_charge_floor_soc)
    morning_hour = 6.0
    if hour_now <= morning_hour:
        return morning_anchor
    fraction = (hour_now - morning_hour) / max(charge_end_h - morning_hour, 1)
    return morning_anchor + (params.charge_target - morning_anchor) * fraction


def seasonal_reserve_soc(dt: datetime, params: MaestroParams) -> float:
    """Daylight-length-based seasonal emergency reserve SoC (%).

    At winter solstice (factor=0) → reserve_winter_percent (e.g. 30 %)
    At summer solstice (factor=1) → reserve_equinox_percent (e.g. 15 %)
    """
    factor = daylight_factor(dt, params)
    return params.reserve_winter_percent + (params.reserve_equinox_percent - params.reserve_winter_percent) * factor


def _slot_duration_hours(slot: TariffSlot) -> float:
    """Return slot length in hours, handling midnight wrap."""
    if slot.start_h <= slot.end_h:
        return max(0.0, slot.end_h - slot.start_h)
    return max(0.0, 24.0 - slot.start_h + slot.end_h)


def _adaptive_data_sufficient(state: MaestroState, params: MaestroParams) -> bool:
    """True when enough recorder history is available for adaptive reserves."""
    if not params.adaptive_reserve_enabled:
        return False
    return state.consumption_data_days >= params.adaptive_reserve_min_days


def adaptive_emergency_reserve_soc(
    state: MaestroState, params: MaestroParams
) -> float | None:
    """Consumption-adaptive emergency reserve (%) based on rolling 24h house load.

    Returns ``None`` if adaptive mode is off or not enough data. Otherwise
    computes:

        needed_kWh = avg_w_24h / 1000 * 24 * safety_factor
        reserve_%  = needed_kWh / battery_capacity_kWh * 100

    Clamped to ``[adaptive_reserve_min_soc, adaptive_reserve_max_soc]``.
    """
    if not _adaptive_data_sufficient(state, params):
        return None
    if state.consumption_avg_w_24h is None or state.consumption_avg_w_24h <= 0:
        return None
    if params.battery_capacity_kwh <= 0:
        return None
    needed_kwh = (
        state.consumption_avg_w_24h / 1000.0 * 24.0
        * params.adaptive_reserve_safety_factor
    )
    reserve_pct = needed_kwh / params.battery_capacity_kwh * 100.0
    return max(
        params.adaptive_reserve_min_soc,
        min(params.adaptive_reserve_max_soc, reserve_pct),
    )


def adaptive_ht_reserve_soc(
    state: MaestroState,
    params: MaestroParams,
    slot: TariffSlot | None,
) -> float | None:
    """Consumption-adaptive HT reserve (%) based on rolling load in HT window.

    Returns ``None`` when adaptive mode is off, no HT slot is active, or
    insufficient data. Otherwise:

        needed_kWh = avg_w_ht_window / 1000 * slot_duration_h * safety_factor
        reserve_%  = needed_kWh / battery_capacity_kWh * 100
    """
    if slot is None:
        return None
    if not _adaptive_data_sufficient(state, params):
        return None
    if state.consumption_avg_w_ht_window is None or state.consumption_avg_w_ht_window <= 0:
        return None
    if params.battery_capacity_kwh <= 0:
        return None
    duration_h = _slot_duration_hours(slot)
    if duration_h <= 0:
        return None
    needed_kwh = (
        state.consumption_avg_w_ht_window / 1000.0 * duration_h
        * params.adaptive_reserve_safety_factor
    )
    reserve_pct = needed_kwh / params.battery_capacity_kwh * 100.0
    return max(
        params.adaptive_reserve_min_soc,
        min(params.adaptive_reserve_max_soc, reserve_pct),
    )


def forward_looking_charge_target(
    state: MaestroState,
    params: MaestroParams,
    base_target: float,
) -> float:
    """Compute a forward-looking charge target (%).

    Idee: Wenn morgen wenig PV erwartet wird und der Verbrauch nicht aus PV
    gedeckt werden kann, wird das heutige Ladeziel angehoben, sodass
    PV-Überschuss heute in den Akku statt ins Netz fließt.

    Inputs:
      * state.tomorrow_pv_kwh           – morgen erwarteter PV-Ertrag (kWh)
      * state.tomorrow_consumption_kwh  – morgen erwarteter Verbrauch (kWh,
        wochentagspezifisch wenn vorhanden, sonst 24h-Mittel)
      * params.battery_capacity_kwh

    Rückgabe:
      * base_target wenn Feature aus oder Daten fehlen
      * sonst clamped(base_target + extra%, [base_target, cap])
        cap = min(forward_looking_max_soc, hard_soc_limit?)

    Hard-SoC-Limit hat Vorrang (Akku-Schonung > Smart-Charge).
    """
    if not params.forward_looking_enabled:
        return base_target
    if state.tomorrow_pv_kwh is None or state.tomorrow_consumption_kwh is None:
        return base_target
    if params.battery_capacity_kwh <= 0:
        return base_target

    deficit_kwh = max(0.0, state.tomorrow_consumption_kwh - state.tomorrow_pv_kwh)
    if deficit_kwh <= 0:
        return base_target

    extra_pct = deficit_kwh / params.battery_capacity_kwh * 100.0

    cap = params.forward_looking_max_soc
    if params.hard_soc_limit_enabled:
        cap = min(cap, params.hard_soc_limit)
    cap = min(cap, 100.0)

    return max(base_target, min(base_target + extra_pct, cap))


def low_slot_grid_charge_target(
    state: MaestroState,
    params: MaestroParams,
    now: datetime,
) -> float:
    """Ziel-SoC (%) für die aktive Netzladung im low-Slot.

    Zwei Modi:
      * Fest (Standard): ``params.low_slot_target_soc``.
      * Prognosebasiert (``low_slot_forecast_based``): Boden plus der Bedarf
        bis zum nächsten günstigen Fenster (``state.low_slot_need_kwh``).
        Ohne Bedarf 0 (weder laden noch halten). Fehlen die Profile, gilt
        der feste Ziel-SoC.

    Beide Modi sind durch ``low_slot_target_soc`` und den harten SoC-Deckel
    begrenzt. Ein Ziel über dem Deckel wäre nie erreicht, das Halten griffe
    nie und der Deckel gäbe die Entladung frei (Schwingen wie in Issue #15).
    """
    cap = params.low_slot_target_soc
    if params.hard_soc_limit_enabled:
        cap = min(cap, params.hard_soc_limit)
    need = state.low_slot_need_kwh
    if not params.low_slot_forecast_based or need is None or params.battery_capacity_kwh <= 0:
        return cap
    if need <= 0:
        return 0.0
    floor = reserve_floor_soc(state, params, now)
    return min(cap, floor + need / params.battery_capacity_kwh * 100.0)


# ──────────────────────────────────────────────────────────────────────────────
# Schwacher-PV-Tag: Erkennung + Überschuss-Priorität
# ──────────────────────────────────────────────────────────────────────────────

# Phase 3: Untergrenze der saisonalen Skalierung der kWp-Baseline-Referenz.
# Bei Wintersonnenwende (daylight_factor=0) sinkt die Referenz auf diesen
# Anteil des Sommerwerts, nicht auf 0 – ein echter Wintertag hat trotz
# kurzer Sonnenscheindauer noch messbaren Ertrag, eine Referenz von 0 würde
# jede Erkennung unmöglich machen (reference <= 0 → is_low_yield_day() False).
_SEASONAL_REFERENCE_MIN_FACTOR = 0.3


def reference_pv_yield_kwh(
    params: MaestroParams,
    *,
    stats_peak_kwh: float | None = None,
    dt: datetime | None = None,
) -> float:
    """Referenz-Tagesertrag (kWh) für einen sehr sonnigen Tag.

    Ermittelt aus dem Maximum dreier Quellen:
      1. ``params.low_yield_reference_kwh`` (manueller Override, > 0)
      2. ``params.installed_kwp * params.low_yield_reference_kwh_per_kwp``
      3. ``stats_peak_kwh`` (historischer Peak aus PV-Statistik, optional)

    Wird ``0.0`` zurückgegeben, wenn keine Quelle eine sinnvolle Referenz
    liefert (z. B. kWp ≤ 0 und keine Statistik) – ``is_low_yield_day`` deutet
    das als „nicht erkennbar“ und gibt ``False`` zurück.

    Phase 3 (opt-in via ``params.low_yield_reference_seasonal``): ist ``dt``
    gesetzt, wird die kWp-Baseline (Quelle 2) mit einem saisonalen Faktor aus
    ``daylight_factor(dt, params)`` skaliert – volle Referenz zur
    Sommersonnenwende, ``_SEASONAL_REFERENCE_MIN_FACTOR`` zur
    Wintersonnenwende. Der manuelle Override und der historische Peak bleiben
    unskaliert: der Override ist ein bewusster Nutzerwert, der Peak spiegelt
    bereits einen real gemessenen (saisonal ohnehin extremen) Tag.
    """
    candidates: list[float] = []
    if params.low_yield_reference_kwh > 0:
        candidates.append(params.low_yield_reference_kwh)
    if params.installed_kwp > 0 and params.low_yield_reference_kwh_per_kwp > 0:
        kwp_baseline = params.installed_kwp * params.low_yield_reference_kwh_per_kwp
        if params.low_yield_reference_seasonal and dt is not None:
            seasonal_factor = _SEASONAL_REFERENCE_MIN_FACTOR + (
                1.0 - _SEASONAL_REFERENCE_MIN_FACTOR
            ) * daylight_factor(dt, params)
            kwp_baseline *= seasonal_factor
        candidates.append(kwp_baseline)
    if stats_peak_kwh is not None and stats_peak_kwh > 0:
        candidates.append(stats_peak_kwh)
    return max(candidates) if candidates else 0.0


def expected_day_yield_kwh(state: MaestroState) -> float | None:
    """Erwarteter Tagesertrag (kWh) für die Schwacher-PV-Tag-Quote.

    Bevorzugt ``erzeugt_heute + Rest-P50`` (Realität + Restprognose). Fehlt
    einer der beiden Werte, Fallback auf die (ggf. gelatchte) Tagesprognose.
    Liegen beide Quellen vor, gilt das Minimum – damit eine Solcast-Abwertung
    der Tagesprognose und ein Restabsturz gleichermaßen greifen, ohne dass ein
    Wiederanstieg der Restprognose die Quote nach oben flackern lässt.
    """
    produced = state.pv_produced_today_kwh
    remaining = state.pv_forecast_remaining_kwh
    combined: float | None = None
    if (
        produced is not None
        and remaining is not None
        and produced >= 0
        and remaining >= 0
    ):
        combined = produced + remaining

    forecast = state.pv_forecast_today_kwh
    if combined is not None and forecast is not None and forecast >= 0:
        return min(combined, forecast)
    if combined is not None:
        return combined
    if forecast is not None and forecast >= 0:
        return forecast
    return None


def is_low_yield_day(
    state: MaestroState,
    params: MaestroParams,
    *,
    stats_peak_kwh: float | None = None,
    dt: datetime | None = None,
) -> bool:
    """True wenn erwarteter Tagesertrag / Referenz ≤ ``low_yield_threshold``.

    Der erwartete Tagesertrag kommt aus :func:`expected_day_yield_kwh`
    (erzeugt + Rest-P50, sonst gelatchte Tagesprognose).

    Voraussetzungen:
      * Feature aktiv (``params.low_yield_priority_enabled``)
      * Erwarteter Tagesertrag vorhanden
      * Referenz > 0 (sonst keine Aussage möglich)

    ``dt`` wird an :func:`reference_pv_yield_kwh` durchgereicht (Phase 3,
    saisonale Referenz, nur wirksam mit ``low_yield_reference_seasonal``).
    """
    if not params.low_yield_priority_enabled:
        return False
    expected = expected_day_yield_kwh(state)
    if expected is None:
        return False
    peak = stats_peak_kwh if stats_peak_kwh is not None else state.pv_stats_peak_kwh
    reference = reference_pv_yield_kwh(params, stats_peak_kwh=peak, dt=dt)
    if reference <= 0:
        return False
    ratio = expected / reference
    return ratio <= params.low_yield_threshold


def latch_day_forecast_kwh(
    latched_kwh: float | None,
    live_kwh: float,
) -> float:
    """Pessimistischer Tagesprognose-Latch innerhalb eines lokalen Tags.

    Erster Wert setzt den Latch. Spätere Solcast-Updates dürfen nur nach unten
    ziehen (Tag kann schwach werden), nie wieder nach oben (kein Flackern zurück
    auf „guter Tag“).
    """
    if latched_kwh is None:
        return live_kwh
    return min(latched_kwh, live_kwh)


def _pv_surplus_w(state: MaestroState, *, instant: bool = False) -> float:
    """PV-Überschuss (W). Bei ``instant=True`` Rohsensorwerte, sonst EWMA-State."""
    if instant and state.pv_power_instant is not None and state.house_power_instant is not None:
        pv = state.pv_power_instant
        house = state.house_power_instant
    else:
        pv = state.pv_power
        house = state.house_power
    return max(0.0, pv - house)


def spreading_active(
    params: MaestroParams,
    state: MaestroState,
    *,
    stats_peak_kwh: float | None = None,
    dt: datetime | None = None,
) -> bool:
    """True wenn Spreading aktiv sein soll (Switch an UND kein Schwacher-PV-Tag)."""
    if not params.spreading_enabled:
        return False
    return not is_low_yield_day(state, params, stats_peak_kwh=stats_peak_kwh, dt=dt)


# Schwacher-PV-Tag-Gate (low_yield_coverage_ratio): Hysterese-Schwellen gegen
# Phasen-Pendeln um den Deckungsgrad 1.0. Freigabe (Priorität endet) erst ab
# vollständiger Deckung; Wiedereinstieg (Priorität greift erneut) erst wenn
# die Deckung merklich unter 1.0 fällt.
LOW_YIELD_RELEASE_COVERAGE = 1.0
LOW_YIELD_REENGAGE_COVERAGE = 0.85

# Abschlag auf die P50-Restprognose, wenn der Anbieter kein P10 liefert
# (z. B. Forecast.Solar). P50 ist der Erwartungswert und überschätzt an
# wechselhaften Tagen regelmäßig; ungedämpft gibt er die Akku-Priorität zu
# früh frei.
P50_FALLBACK_FACTOR = 0.7


def _conservative_remaining_kwh(state: MaestroState) -> float | None:
    """Pessimistische Restprognose (kWh): P10, sonst P50 × P50_FALLBACK_FACTOR."""
    if state.pv_forecast_remaining_p10_kwh is not None:
        return state.pv_forecast_remaining_p10_kwh
    if state.pv_forecast_remaining_kwh is not None:
        return state.pv_forecast_remaining_kwh * P50_FALLBACK_FACTOR
    return None


def low_yield_coverage_ratio(
    state: MaestroState, params: MaestroParams, target: float
) -> float | None:
    """Restprognose / (Restbedarf bis ``target`` × Sicherheitsfaktor).

    Verwendet dieselbe Restprognose-Quelle wie ``_is_forecast_insufficient``
    (P10, Fallback P50 mit Abschlag). ``target`` sollte das Ladeende-SoC
    (``params.charge_target``) sein, nicht das aktuelle Tages-Rampenziel –
    die Schwacher-PV-Tag-Priorität soll erst enden, wenn der Akku bis zum
    eigentlichen Endziel gedeckt ist.

    Rückgabe:
      * ``None`` wenn keine Restprognose vorliegt oder ``battery_capacity_kwh``
        ungültig ist → keine Aussage möglich, Aufrufer muss konservativ bleiben.
      * ``math.inf`` wenn der Restbedarf bereits ≤ 0 ist (SoC ≥ target).
      * sonst der Deckungsgrad als positive Zahl (≥ 1.0 = ausreichend gedeckt).
    """
    remaining = _conservative_remaining_kwh(state)
    if remaining is None or params.battery_capacity_kwh <= 0:
        return None
    needed_kwh = max(0.0, (target - state.soc) / 100.0 * params.battery_capacity_kwh)
    if needed_kwh <= 0:
        return math.inf
    min_required = needed_kwh * params.pv_forecast_safety_factor
    if min_required <= 0:
        return math.inf
    return remaining / min_required


def _is_forecast_insufficient(
    state: MaestroState, params: MaestroParams, target: float
) -> bool:
    """True wenn die konservative (P10) Restprognose den Akku-Restbedarf nicht deckt.

    Vergleicht die pessimistische Restprognose (P10, Fallback P50 mit Abschlag) mit dem
    verbleibenden Ladebedarf bis ``target`` inklusive Sicherheitsfaktor. Ist die
    Prognose kleiner, hat der Akku Vorrang (kein Spreading, voller PV-Überschuss
    in den Akku).

    Unabhängig von ``pv_forecast_enabled`` (nur PV-Verzögerung) und Spreading:
    sobald Restprognose-Daten vorliegen, kann das Gate greifen. Ohne Prognosedaten
    bleibt es inaktiv.
    """
    remaining = _conservative_remaining_kwh(state)
    if remaining is None:
        return False
    needed_kwh = max(
        0.0, (target - state.soc) / 100.0 * params.battery_capacity_kwh
    )
    if needed_kwh <= 0:
        return False
    min_required = needed_kwh * params.pv_forecast_safety_factor
    return remaining < min_required


def time_to_target_power(state: MaestroState, params: MaestroParams, now: datetime, target: float) -> float:
    """Calculate desired charge power (W) from remaining energy and remaining time.

    Physical formula::

        needed_kWh  = (target - soc) / 100 * battery_capacity_kwh
        hours_left  = max(0.1, charge_end_h - hour_now)
        P           = needed_kWh * 1000 / hours_left

    Clamped to [min_charge_power, max_charge_power].
    Returns 0.0 when target ≤ soc (nothing to charge).
    """
    needed_kwh = (target - state.soc) / 100.0 * params.battery_capacity_kwh
    if needed_kwh <= 0:
        return 0.0
    charge_end_h = seasonal_charge_end_hour(now, params)
    hour_now = now.hour + now.minute / 60.0
    hours_left = max(0.1, charge_end_h - hour_now)
    raw_w = needed_kwh * 1000.0 / hours_left
    return max(params.min_charge_power, min(params.max_charge_power, raw_w))


def desired_charge_power(soc: float, target: float, params: MaestroParams, now: datetime | None = None) -> float:
    """Calculate desired charge power (W) for the corridor phase.

    advanced_corridor mode: SoC-delta mapped linearly to [lower_corridor, upper_corridor].
    Default mode: time-to-target (physical energy / remaining hours).

    Bei winzigem soc_delta (Interim-Ziel ≈ aktueller SoC, z. B. 47 → 47 %)
    gibt der advanced_corridor 0 W zurück, damit der Korridor-Block in
    :func:`decide` übersprungen wird und Phase 8 Spreading mit der
    zeitbasierten Rate übernimmt. Andernfalls erzwingt der
    min_charge_power-Clamp einen Snapshot ≈ lower_corridor (z. B. 51 W),
    der die echte Spreading-Rate für mehrere Minuten verdeckt.
    """
    soc_delta = target - soc
    if params.advanced_corridor:
        if soc_delta <= 0:
            return 0.0
        # Spielraum oberhalb des lower_corridor-Ankers. Ist er kleiner als
        # min_charge_power, ist soc_delta zu winzig für eine sinnvolle
        # Ladung – 0 W zurückgeben statt einen Snapshot ≈ lower_corridor
        # zu erzwingen.
        raw_above_corridor = (soc_delta / 100) * (params.upper_corridor - params.lower_corridor)
        if raw_above_corridor < params.min_charge_power:
            return 0.0
        raw = params.lower_corridor + raw_above_corridor
        return min(params.max_charge_power, max(params.min_charge_power, raw))

    # Time-to-target strategy (default)
    if now is None or soc_delta <= 0:
        return 0.0
    # Reconstruct a minimal MaestroState for time_to_target_power
    _state = MaestroState(
        soc=soc, pv_power=0, house_power=0, grid_power=0, battery_power=0
    )
    return time_to_target_power(_state, params, now, target)


def _is_ht_window(dt: datetime, params: MaestroParams) -> bool:
    """Return True if now is within a tariff slot of class "high".

    Thin wrapper around :func:`current_tariff_class` for backward
    compatibility with code/tests that referenced the legacy helper.
    """
    schedule = tariff_schedule_from_params(params)
    return current_tariff_class(dt, schedule) == TARIFF_HIGH


def _feed_in_limit_w(params: MaestroParams) -> float:
    """Absolute feed-in limit in Watts."""
    return params.feed_in_limit_percent / 100 * params.installed_kwp * 1000


def _curtailment_floor_w(state: MaestroState, params: MaestroParams) -> float:
    """Minimum charge power to prevent curtailment this tick (Watts).

    Two floors, take the maximum:
    1. Feed-in floor: excess above the grid export limit
    2. Inverter-clipping floor: DC surplus exceeding AC inverter rating
    """
    feed_in_limit = _feed_in_limit_w(params)
    floor_feed_in = max(0.0, state.pv_power - state.house_power - feed_in_limit)
    floor_inverter = max(0.0, state.pv_power - params.inverter_power)
    return max(floor_feed_in, floor_inverter)


def _corridor_pause_decision(
    reason: str, *, block_charge: bool, params: MaestroParams, target: float,
    trace: GateTrace | None = None,
) -> MaestroDecision:
    """Korridor-Pause (§7b/§7e).

    ``block_charge`` (Spreading aktiv): max_charge=0, damit der E3DC die
    Glättung nicht mit voller Überschussleistung unterläuft; Entladung bleibt
    frei. Ohne Spreading gibt es nichts zu glätten: max_charge_power freigeben,
    der E3DC lädt nur aus PV-Überschuss und nimmt ihn sofort mit.
    """
    from .const import PHASE_IDLE, POWER_MODE_NORMAL
    if block_charge:
        return MaestroDecision(
            phase=PHASE_IDLE,
            reason=f"{reason} → Ladung blockiert",
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=0.0,
            target_soc=target,
            trace=trace,
        )
    return MaestroDecision(
        phase=PHASE_IDLE,
        reason=f"{reason} → Spreading aus, E3DC nutzt PV-Überschuss selbst",
        power_mode=POWER_MODE_NORMAL,
        charge_power_limit=params.max_charge_power,
        target_soc=target,
        trace=trace,
    )


# SoC ceiling above which any charge command is futile (battery saturated).
# Used to suppress charging in feed-in / curtailment / spreading branches when
# the battery cannot accept further energy.
BATTERY_FULL_SOC_CEILING = 98.0


def _apply_house_ceiling(
    charge_power: float,
    state: MaestroState,
    params: MaestroParams,
    phase: str,
    current_price: float | None,
    *,
    tariff_class: str | None = None,
    use_instant_surplus: bool = False,
    trace: GateTrace | None = None,
) -> float:
    """Cap charge power to available PV surplus to avoid drawing from grid.

    Bypassed for phases that intentionally use grid power:
    - EMERGENCY, FEED_IN_LIMIT, CURTAILMENT_GUARD
    - active tariff class is "low" (cheap dynamic tariff) AND tariff_mode == "dynamic"

    v0.2.0: Wenn ``params.tariff_mode == "fixed"`` (fester Strompreis) wird der
    TARIFF_LOW-Bypass kategorisch ignoriert → Netzladung ist außer in den drei
    Bypass-Phasen verboten.
    """
    from .const import PHASE_CURTAILMENT_GUARD, PHASE_EMERGENCY, PHASE_FEED_IN_LIMIT
    bypass_phases = {PHASE_EMERGENCY, PHASE_FEED_IN_LIMIT, PHASE_CURTAILMENT_GUARD}
    if phase in bypass_phases:
        return charge_power
    tariff_mode = getattr(params, "tariff_mode", "fixed")
    if tariff_class == TARIFF_LOW and tariff_mode == "dynamic":
        return charge_power
    surplus = _pv_surplus_w(state, instant=use_instant_surplus)
    capped = min(charge_power, surplus) if surplus > 0 else 0.0
    if trace is not None and capped != charge_power:
        # Modifier, not a phase winner: append without touching ``winning_gate``.
        trace.gates.append(eval_gate(
            "house_ceiling.cap",
            term("pv_surplus_w", surplus, op=lt, expected=charge_power),
        ))
    return capped


# ──────────────────────────────────────────────────────────────────────────────
# Phase 7: Astronomical sunrise/sunset calculation
# ──────────────────────────────────────────────────────────────────────────────

def astro_sunrise_sunset(dt: datetime, params: MaestroParams) -> tuple[float, float]:
    """Return (sunrise_h, sunset_h) in local time (same TZ as dt).

    Uses Spencer/Cooper solar geometry formulas with standard -0.833°
    horizon correction (refraction + solar disk). Accurate to ~2 min.

    Returns (0.0, 24.0) for polar day and (12.0, 12.0) for polar night.
    """
    doy = dt.timetuple().tm_yday
    lat_rad = math.radians(params.astro_latitude)

    # Day angle (radians)
    B = 2.0 * math.pi * (doy - 1) / 365.0

    # Solar declination (Spencer, radians)
    decl = (
        0.006918
        - 0.399912 * math.cos(B) + 0.070257 * math.sin(B)
        - 0.006758 * math.cos(2 * B) + 0.000907 * math.sin(2 * B)
        - 0.002697 * math.cos(3 * B) + 0.001480 * math.sin(3 * B)
    )

    # Equation of time (Spencer, minutes)
    EoT = 229.18 * (
        0.000075
        + 0.001868 * math.cos(B) - 0.032077 * math.sin(B)
        - 0.014615 * math.cos(2 * B) - 0.040890 * math.sin(2 * B)
    )

    # Standard atmosphere correction: -0.833° (refraction + solar disk)
    h_corr = math.radians(-0.833)
    cos_omega = (
        math.sin(h_corr) - math.sin(lat_rad) * math.sin(decl)
    ) / (math.cos(lat_rad) * math.cos(decl))

    if cos_omega <= -1.0:
        return 0.0, 24.0   # polar day
    if cos_omega >= 1.0:
        return 12.0, 12.0  # polar night

    omega = math.acos(cos_omega)
    half_day_h = math.degrees(omega) / 15.0

    # UTC offset of dt (0 for naive datetimes)
    utc_offset_h = (
        dt.utcoffset().total_seconds() / 3600.0
        if dt.utcoffset() is not None else 0.0
    )

    # Solar noon in local time
    solar_noon_local = (
        12.0
        - params.astro_longitude / 15.0
        + utc_offset_h
        - EoT / 60.0
    )

    return solar_noon_local - half_day_h, solar_noon_local + half_day_h


# ──────────────────────────────────────────────────────────────────────────────
# Phase 6: Morning Pre-Discharge helper
# ──────────────────────────────────────────────────────────────────────────────

def _fast_floor(params: MaestroParams) -> tuple[bool, float]:
    """(aktiv, SoC) des Schnelllade-Bodens; Tagesrampe aus wirkt wie ein Boden."""
    ramp_off = params.charge_ramp_disabled
    soc = (
        max(params.charge_target, params.fast_charge_floor_soc)
        if ramp_off
        else params.fast_charge_floor_soc
    )
    return params.fast_charge_floor_enabled or ramp_off, soc


def _morning_discharge_decision(
    state: MaestroState,
    params: MaestroParams,
    now: datetime,
    target: float,
    current_price: float | None,
    trace: GateTrace | None = None,
) -> "MaestroDecision | None":
    """Return a PHASE_MORNING_DISCHARGE decision if conditions are met, else None.

    Activation requires ALL of:
    1. mode != "off"
    2. soc >= morning_unload_start_soc  (high enough to bother)
    3. soc >  morning_unload_soc        (still above target floor)
    4. charge_begin - offset <= now < charge_end_h - offset  (Fenster = Offset lang)
    5. PV forecast gating: pv_forecast_remaining_kwh >= needed * safety_factor
    """
    from .const import (
        MORNING_DISCHARGE_ACTIVE_GRID,
        MORNING_DISCHARGE_ACTIVE_HOUSE,
        MORNING_DISCHARGE_OFF,
        MORNING_DISCHARGE_PASSIVE,
        PHASE_MORNING_DISCHARGE,
        POWER_MODE_DISCHARGE,
        POWER_MODE_NORMAL,
    )

    mode = params.morning_discharge_mode
    if mode == MORNING_DISCHARGE_OFF:
        # Failed gate only: mode is off, so this section did not win.
        if trace is not None:
            trace.gates.append(eval_gate(
                "6.5.morning_discharge",
                term(
                    "morning_discharge_mode", mode, op=eq,
                    expected=MORNING_DISCHARGE_ACTIVE_HOUSE,
                ),
            ))
        return None

    # Tibber-Auto-Override: upgrade or downgrade mode based on price
    if params.pre_discharge_tibber_auto and params.dynamic_tariff_enabled and current_price is not None:
        if current_price > params.morning_grid_export_threshold:
            mode = MORNING_DISCHARGE_ACTIVE_GRID
        elif current_price <= params.cheap_threshold and mode == MORNING_DISCHARGE_ACTIVE_GRID:
            mode = MORNING_DISCHARGE_ACTIVE_HOUSE  # downgrade if buying is cheap

    # Condition 4: Time window – must be before (charge_end_h - offset)
    charge_end_h = seasonal_charge_end_hour(now, params)
    charge_begin_h = charge_end_h - params.pre_discharge_offset_h
    # Untere Grenze: Fenster ist genauso lang wie der Offset, nicht ab Mitternacht.
    window_start_h = max(0.0, charge_begin_h - params.pre_discharge_offset_h)
    hour_now = now.hour + now.minute / 60

    # Ein aktiver Schnelllade-Boden würde alles wieder auffüllen, was unter ihm
    # entladen wird (Pendeln um den Boden). Ziel daher nie unter den Boden.
    floor_on, floor_soc = _fast_floor(params)
    unload_soc = max(params.morning_unload_soc, floor_soc) if floor_on else params.morning_unload_soc

    # Conditions 2–5 as one gate (all must pass; pure inputs, order irrelevant):
    # SoC high enough to unload, still above the unload floor, before the
    # charge-begin time, and the PV forecast covers the refill (if gated).
    _md_terms = [
        term(
            "soc", state.soc, op=not_lt, expected=params.morning_unload_start_soc,
            setting_key="morning_unload_start_soc",
        ),
        term(
            "soc_above_floor", state.soc, op=not_le, expected=unload_soc,
            setting_key="morning_unload_soc",
        ),
        term("hour_now", hour_now, op=not_ge, expected=charge_begin_h),
        term("hour_now_in_window", hour_now, op=not_lt, expected=window_start_h),
    ]
    if params.pv_forecast_enabled and state.pv_forecast_remaining_kwh is not None:
        needed_kwh = (
            (params.charge_target - unload_soc) / 100.0
            * params.battery_capacity_kwh
        )
        min_forecast = needed_kwh * params.pre_discharge_safety_factor
        _md_terms.append(term(
            "pv_forecast_remaining_kwh", state.pv_forecast_remaining_kwh,
            op=not_lt, expected=min_forecast,
        ))
    gate = eval_gate("6.5.morning_discharge", *_md_terms)
    if trace is not None:
        trace.record(gate)
    if not gate.result:
        return None

    # Calculate discharge rate
    delta_soc = state.soc - unload_soc
    delta_kwh = delta_soc / 100.0 * params.battery_capacity_kwh
    remaining_h = max(0.001, charge_begin_h - hour_now)
    rate_w = delta_kwh * 1000.0 / remaining_h
    if mode == MORNING_DISCHARGE_ACTIVE_GRID:
        rate_w = max(rate_w, params.pre_discharge_max_power_w)
    rate_w = min(rate_w, params.pre_discharge_max_power_w)
    rate_w = max(100.0, rate_w)  # minimum meaningful discharge

    if mode in (MORNING_DISCHARGE_PASSIVE, MORNING_DISCHARGE_ACTIVE_HOUSE):
        # Nur Laden sperren, Entladung frei: E3DC deckt das Haus (kein IDLE).
        return MaestroDecision(
            phase=PHASE_MORNING_DISCHARGE,
            reason=(
                f"Vorentladung {'passiv' if mode == MORNING_DISCHARGE_PASSIVE else 'active_house'}: "
                f"SoC {state.soc:.0f}% → {unload_soc:.0f}% "
                f"(Ladestart {charge_begin_h:.1f} Uhr)"
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=0.0,
            target_soc=target,
            trace=trace,
        )
    else:
        # active_grid: aktiv mit festem Takt entladen
        return MaestroDecision(
            phase=PHASE_MORNING_DISCHARGE,
            reason=(
                f"Vorentladung {mode}: {delta_kwh:.2f} kWh in {remaining_h:.1f} h "
                f"→ {rate_w:.0f} W (SoC {state.soc:.0f}% → {unload_soc:.0f}%)"
            ),
            power_mode=POWER_MODE_DISCHARGE,
            charge_power_limit=None,
            discharge_power_limit=rate_w,
            target_soc=target,
            trace=trace,
        )


# ──────────────────────────────────────────────────────────────────────────────
# Main decision function
# ──────────────────────────────────────────────────────────────────────────────

# Wallbox-Lademodi (Maestro-gesteuert).
WALLBOX_MODE_SOLAR = "solar"
WALLBOX_MODE_SOLAR_GRID = "solar_grid"
WALLBOX_MODE_NOW = "now"
WALLBOX_MODE_OFF = "off"
WALLBOX_MODES = (
    WALLBOX_MODE_SOLAR, WALLBOX_MODE_SOLAR_GRID, WALLBOX_MODE_NOW, WALLBOX_MODE_OFF,
)


def wallbox_mode_of(params: MaestroParams) -> str:
    """Effektiver Modus; unbekannte Werte fallen auf ``solar`` zurück."""
    mode = params.wallbox_mode
    return mode if mode in WALLBOX_MODES else WALLBOX_MODE_SOLAR


def _price_plan_on(
    params: MaestroParams,
    price_plan: PricePlanAction | None,
    curtailment_guard_active: bool = False,
) -> bool:
    """Preisplan darf steuern: eingeschaltet, frisch (Plan vorhanden), kein Abregelschutz."""
    return bool(
        params.price_plan_enabled
        and params.price_plan_active
        and price_plan is not None
        and not curtailment_guard_active
    )


def wallbox_grid_cheap(params: MaestroParams, current_price: float | None) -> bool:
    """Ist Netzstrom für das Auto günstig? Nur Preis <= Grenze.

    Preisplan-Slots zählen bewusst nicht: Sie sagen nur, dass der Hausakku
    nachladen will (oft 1 bis 2 % in 15 Minuten), nicht dass Strom günstig ist.
    """
    return bool(
        params.wallbox_max_price is not None
        and current_price is not None
        and current_price <= params.wallbox_max_price
    )


def wallbox_grid_charging(
    state: MaestroState,
    params: MaestroParams,
    *,
    current_price: float | None = None,
) -> bool:
    """Lädt das Auto gerade per Maestro-Modus aus dem Netz ohne Akku-Mitversorgung?

    Wahr bei Modus ``now`` oder ``solar_grid`` (günstig), Auto zieht Strom und
    ``wallbox_battery_to_car`` ist aus. Dann bleibt der Netzschutz zu und die
    Entladung wird auf den Hausverbrauch begrenzt. Ebenso in ``solar_grid``,
    wenn Maestro die Box stoppen will, sie aber noch lädt (z. B. selbst gestartet).
    """
    if params.wallbox_battery_to_car or state.wallbox_power <= WALLBOX_CHARGING_W:
        return False
    target = wallbox_target(state, params, current_price=current_price)
    if target.from_grid:
        return True
    return target.turn_off and wallbox_mode_of(params) == WALLBOX_MODE_SOLAR_GRID


# Phasen, deren Entladegrenze der Wallbox-Netzschutz nicht öffnet. Netzladung,
# Preisplan-Halten und HT-Schutz sparen den Akku bewusst für teure Stunden; dort
# lädt das Auto aus dem (günstigen) Netz statt aus dem Akku.
WALLBOX_GUARD_EXEMPT_PHASES = frozenset({
    "off", "emergency", "feed_in_limit", "curtailment_guard",
    "reserve_protection", "evcc_pause", "force_discharge", "discharge_lock",
    "morning_discharge", "grid_charge", "grid_hold", "ht_protection",
})


def _apply_wallbox_discharge_guard(
    decision: MaestroDecision,
    state: MaestroState,
    params: MaestroParams,
    *,
    grid_mode_active: bool = False,
) -> MaestroDecision:
    """Keep battery discharge open while a car is charging – avoid grid import.

    Priority: **no grid import**. While the wallbox draws more than
    ``wallbox_discharge_guard_threshold_w``, Maestro forces the discharge limit
    up to ``max_charge_power`` so the home battery can cover any deficit of
    house + car. The battery may feed the car; that is preferred over buying
    grid power.

    Exempt phases keep winning (see ``WALLBOX_GUARD_EXEMPT_PHASES``) because
    they intentionally constrain charge/discharge for safety, explicit user
    intent or the tariff strategy (battery saved for expensive hours).
    """
    if grid_mode_active:
        return decision  # Maestro lädt das Auto bewusst aus dem Netz, Akku bleibt draußen
    if not params.wallbox_discharge_guard_enabled:
        return decision
    if state.wallbox_power <= params.wallbox_discharge_guard_threshold_w:
        return decision

    _exempt = WALLBOX_GUARD_EXEMPT_PHASES
    if decision.phase in _exempt:
        return decision

    # Voll freigeben: Akku darf Haus + Auto decken → kein Netzbezug.
    open_w = max(0.0, float(
        params.max_discharge_power if params.max_discharge_power is not None
        else params.max_charge_power
    ))
    if decision.discharge_power_limit is not None and decision.discharge_power_limit >= open_w:
        return decision

    # Modifier, not a phase winner: append the gate without touching
    # ``winning_gate`` (the phase gate that fired stays the winner).
    guard_trace = decision.trace if decision.trace is not None else GateTrace()
    guard_trace.gates.append(eval_gate(
        "post.wallbox_discharge_guard",
        term("wallbox_discharge_guard_enabled", params.wallbox_discharge_guard_enabled, op=is_true),
        term(
            "wallbox_power", state.wallbox_power, op=gt,
            expected=params.wallbox_discharge_guard_threshold_w,
            setting_key="wallbox_discharge_guard_threshold_w",
        ),
        term("phase_exempt", decision.phase in _exempt, op=is_false),
    ))
    return replace(
        decision,
        trace=guard_trace,
        discharge_power_limit=open_w,
        reason=(
            decision.reason
            + f" | Wallbox-Netzschutz: Entladung frei ({open_w:.0f} W) "
            + f"(Auto lädt {state.wallbox_power:.0f} W → kein Netzbezug)"
        ),
    )


def _apply_wallbox_grid_battery_cap(
    decision: MaestroDecision,
    state: MaestroState,
    params: MaestroParams,
    *,
    grid_mode_active: bool,
) -> MaestroDecision:
    """Netzladung des Autos: Akku deckt nur das Haus, nicht das Auto.

    Deckelt ``discharge_power_limit`` auf den Hausverbrauch. Ein bereits
    niedrigeres Limit (z. B. 0 W bei Netzladung) bleibt, Ladegrenzen bleiben
    unberührt. Ausnahme-Phasen (Vorentladung, erzwungene Entladung, ...)
    behalten ihr Limit wie beim Netzschutz.
    """
    if not grid_mode_active or decision.phase in WALLBOX_GUARD_EXEMPT_PHASES:
        return decision
    house_w = max(0.0, float(state.house_power))
    current = decision.discharge_power_limit
    if current is not None and current <= house_w:
        return decision

    cap_trace = decision.trace if decision.trace is not None else GateTrace()
    cap_trace.gates.append(eval_gate(
        "post.wallbox_grid_battery_cap",
        term("wallbox_battery_to_car", params.wallbox_battery_to_car, op=is_false),
        term("wallbox_power", state.wallbox_power, op=gt, expected=WALLBOX_CHARGING_W),
    ))
    return replace(
        decision,
        trace=cap_trace,
        discharge_power_limit=house_w,
        reason=(
            decision.reason
            + f" | Wallbox-Netzladung: Entladung auf Hausverbrauch begrenzt ({house_w:.0f} W) "
            + f"(Auto lädt {state.wallbox_power:.0f} W aus dem Netz, Akku versorgt nur das Haus)"
        ),
    )


# Phasen, in denen der Akku aus PV-Überschuss lädt und deshalb dem Auto
# Überschuss wegnehmen kann. Alle anderen Phasen (Notladung, Reserve, Netzladung,
# Abregelschutz, Einspeisebegrenzung, Entladen) bleiben unberührt.
_WALLBOX_PRIORITY_PHASES = frozenset({
    "corridor", "spreading", "fast_floor", "idle",
})


def wallbox_priority_reserve_w(params: MaestroParams) -> float:
    """Leistung (W), die das Auto bei maximalem Ladestrom aufnehmen kann."""
    return float(params.wallbox_max_current) * 230.0 * float(params.wallbox_phases)


def wallbox_start_surplus_w(params: MaestroParams) -> float:
    """Überschuss (W), ab dem die Wallbox laden darf.

    Nie weniger als die Leistung beim Mindeststrom: sonst startet z. B. eine
    3-phasige Wallbox mit 6 A (~4,1 kW) schon bei 1,4 kW Überschuss und zieht
    den Rest aus Netz oder Akku.
    """
    min_power = float(params.wallbox_min_current) * 230.0 * float(params.wallbox_phases)
    return max(float(params.wallbox_min_surplus), min_power)


# Ab dieser Wallbox-Leistung gilt das Auto als "lädt".
WALLBOX_CHARGING_W = 100.0
# So lange darf ein angestecktes Auto trotz freiem Überschuss nichts ziehen
# (voll, nicht ladebereit), bevor der Vorrang aufgegeben wird.
WALLBOX_GIVE_UP_MINUTES = 10.0


def wallbox_waiting_state(
    *,
    plugged: bool | None,
    wallbox_power: float,
    free_surplus_w: float,
    params: MaestroParams,
    idle_since: datetime | None,
    now: datetime,
) -> tuple[bool, datetime | None]:
    """Wartet ein Auto auf Solarstrom? Liefert (waiting, idle_since).

    * Lädt das Auto (> ``WALLBOX_CHARGING_W``), gilt es als wartend/aktiv.
    * Ohne Steckererkennung (``plugged is None``) greift der Vorrang nur
      während des Ladens, ein wartendes Auto lässt sich nicht erkennen.
    * Ist das Auto angesteckt, zieht aber trotz freiem Überschuss
      (>= :func:`wallbox_start_surplus_w`) länger als ``WALLBOX_GIVE_UP_MINUTES``
      nichts, ist es vermutlich voll: der Vorrang endet bis zum Abstecken
      oder bis es wieder lädt.
    """
    if wallbox_power > WALLBOX_CHARGING_W:
        return True, None
    if not plugged:
        return False, None
    if free_surplus_w >= wallbox_start_surplus_w(params):
        since = idle_since or now
        if (now - since).total_seconds() / 60.0 >= WALLBOX_GIVE_UP_MINUTES:
            return False, since
        return True, since
    return True, None


def wallbox_status(
    state: MaestroState,
    params: MaestroParams,
    *,
    plugged: bool | None,
    set_current: float | None,
    current_price: float | None = None,
) -> dict[str, Any]:
    """Momentaufnahme der Wallbox-Regelung für Panel und Attribute.

    ``mode``: ``charging`` | ``unplugged`` | ``full`` (angesteckt, zieht trotz
    Überschuss nichts) | ``waiting`` (zu wenig Überschuss) | ``ready``
    (Überschuss reicht, Auto lädt noch nicht) | ``idle`` (ohne Steckererkennung).
    """
    phases = float(params.wallbox_phases)
    surplus = state.pv_power - state.house_power - max(state.battery_power, 0)
    start_w = wallbox_start_surplus_w(params)
    if state.wallbox_power > WALLBOX_CHARGING_W:
        mode = "charging"
    elif plugged is False:
        mode = "unplugged"
    elif plugged and not state.wallbox_waiting:
        mode = "full"
    elif surplus < start_w:
        mode = "waiting" if plugged else "idle"
    else:
        mode = "ready" if plugged else "idle"
    wb = wallbox_target(state, params, current_price=current_price)
    target = wb.current
    return {
        "mode": mode,
        "wallbox_mode": wallbox_mode_of(params),
        "from_grid": wb.from_grid and state.wallbox_power > WALLBOX_CHARGING_W,
        "explanation": wb.reason,
        "control_enabled": bool(params.wallbox_enabled),
        "plugged": plugged,
        "waiting": bool(state.wallbox_waiting),
        "surplus_w": round(surplus),
        "start_w": round(start_w),
        "min_w": round(float(params.wallbox_min_current) * 230.0 * phases),
        "max_w": round(wallbox_priority_reserve_w(params)),
        "min_current": float(params.wallbox_min_current),
        "max_current": float(params.wallbox_max_current),
        "phases": int(phases),
        "target_current": int(target) if target is not None else None,
        "set_current": int(set_current) if set_current is not None else None,
    }


def _apply_wallbox_priority(
    decision: MaestroDecision,
    state: MaestroState,
    params: MaestroParams,
) -> MaestroDecision:
    """Wallbox-Vorrang: PV-Überschuss zuerst ans wartende Auto, Rest in den Akku.

    Greift nur, wenn die Wallbox-Regelung und der Vorrang aktiv sind, ein Auto
    wartet und der SoC über ``wallbox_priority_min_soc`` liegt. Das Akku-
    Ladelimit wird auf ``PV - Haus - max. Wallbox-Leistung`` gedeckelt (mindestens
    0 W). So bleibt der Überschuss für die Wallbox-Regelung übrig, statt als
    Einspeisung zu enden. Liegt ``PV - Haus`` unter der Startschwelle, kann das
    Auto nicht laden: dann bekommt der Akku alles. Netzladung und
    Sicherheitsphasen bleiben unberührt.
    """
    if not (params.wallbox_enabled and params.wallbox_priority_enabled):
        return decision
    if wallbox_mode_of(params) not in (WALLBOX_MODE_SOLAR, WALLBOX_MODE_SOLAR_GRID):
        return decision
    if not state.wallbox_waiting:
        return decision
    if decision.phase not in _WALLBOX_PRIORITY_PHASES:
        return decision
    if state.soc < params.wallbox_priority_min_soc:
        return decision
    free = state.pv_power - state.house_power
    if free < wallbox_start_surplus_w(params):
        return decision

    cap = max(0.0, free - wallbox_priority_reserve_w(params))
    if cap < params.min_charge_power:
        cap = 0.0
    current = decision.charge_power_limit
    if current is not None and current <= cap:
        return decision

    guard_trace = decision.trace if decision.trace is not None else GateTrace()
    guard_trace.gates.append(eval_gate(
        "post.wallbox_priority",
        term("wallbox_priority_enabled", params.wallbox_priority_enabled, op=is_true),
        term("wallbox_waiting", state.wallbox_waiting, op=is_true),
        term(
            "soc", state.soc, op=ge, expected=params.wallbox_priority_min_soc,
            setting_key="wallbox_priority_min_soc",
        ),
    ))
    return replace(
        decision,
        trace=guard_trace,
        charge_power_limit=cap,
        reason=(
            decision.reason
            + f" | Wallbox-Vorrang: Akku-Ladung auf {cap:.0f} W begrenzt "
            + "(Auto wartet auf Solarstrom)"
        ),
    )


def manual_reserve_soc(params: MaestroParams) -> float | None:
    """Fixed emergency reserve while the cockpit switch is on."""
    if not params.fixed_reserve_enabled:
        return None
    return max(0.0, min(100.0, float(params.fixed_reserve_soc)))


def seasonal_effective_reserve_soc(
    state: MaestroState, params: MaestroParams, now: datetime
) -> tuple[float | None, str]:
    """Seasonal or adaptive emergency reserve (%) and its source when active."""
    if not params.seasonal_reserve_enabled or params.fixed_reserve_enabled:
        return None, ""
    adaptive = adaptive_emergency_reserve_soc(state, params)
    if adaptive is not None:
        return adaptive, "verbrauchsadaptiv"
    return seasonal_reserve_soc(now, params), "saisonal"


def storm_reserve_soc(state: MaestroState, params: MaestroParams) -> float | None:
    """Unwetterreserve (%) während einer relevanten Warnung, sonst None."""
    if not params.storm_reserve_enabled or not state.storm_warning:
        return None
    return max(0.0, min(100.0, float(params.storm_reserve_soc)))


def reserve_band(reserve: float, hysteresis: float) -> tuple[float, float]:
    """(start, hold) in % for a reserve that is topped up from the grid.

    Discharge is locked up to ``hold``, grid charge starts strictly below
    ``start`` and ends at ``hold``. The band sits above the reserve, because
    E3DC corrects the SoC down by 1-2 % within minutes after the load is taken
    off, without any battery current (Issue #69). Near 100 % there is no room
    above, so the band moves below the reserve instead.
    """
    band = max(1.0, float(hysteresis))
    hold = min(100.0, reserve + band)
    return hold - band, hold


def held_reserve_release_soc(
    hold: float, hysteresis: float, charge_target: float, margin: float = RESERVE_RELEASE_MARGIN
) -> float:
    """SoC (%) from which a held reserve frees the discharge again.

    Never above what the battery can reach: a charge target (or 100 %) just
    above ``hold`` would otherwise keep the discharge locked for good.
    """
    return min(
        hold + max(margin, hysteresis, MIN_RESERVE_RELEASE_MARGIN),
        max(charge_target, hold + hysteresis),
        100.0,
    )


def dampened_soc(
    soc: float,
    stable: float | None,
    hysteresis: float,
    *,
    hold: float | None,
    charge_target: float,
    margin: float = RESERVE_RELEASE_MARGIN,
    previous_hold: float | None = None,
) -> float:
    """SoC the rule engine sees: ``stable`` until the change is significant.

    ``hold`` is the level up to which a grid-charged reserve locks discharge;
    None = no such reserve. Up to ``hold`` the raw SoC counts so grid charging
    stops cleanly at ``hold``; between ``hold`` and ``release`` the SoC stays
    clamped at ``hold`` to prevent discharge oscillation after E3DC SoC drift.

    ``previous_hold`` is the level ``stable`` was computed with. A seasonal or
    adaptive reserve moves over time; a slightly lower ``hold`` must not end the
    lock before ``release`` (Issue #76).
    """
    if stable is None:
        return soc
    if hold is not None:
        if soc <= hold:
            return soc
        locked_up_to = hold if previous_hold is None else max(hold, previous_hold)
        if stable <= locked_up_to:
            release = held_reserve_release_soc(hold, hysteresis, charge_target, margin)
            # Keep reported SoC pinned at hold until release is reached
            return soc if soc >= release else hold
    return soc if abs(soc - stable) >= hysteresis else stable


def reserve_grid_charge_due(
    soc: float,
    reserve: float,
    hysteresis: float,
    *,
    previous_reserve_charging: bool,
) -> bool:
    """Whether grid charge should top the reserve back up (see ``reserve_band``).

    Losing ``previous_reserve_charging`` (restart, other phase in between) can
    only cut a top-up short, never start one or free the discharge.
    """
    start, hold = reserve_band(reserve, hysteresis)
    return soc < start or (previous_reserve_charging and soc < hold)


def effective_reserve(
    state: MaestroState, params: MaestroParams, now: datetime
) -> tuple[float | None, str]:
    """Höchste aktuell aktive Reserve (%) und ihre Quelle, sonst (None, '')."""
    reserve: float | None = None
    source = ""

    manual = manual_reserve_soc(params)
    if manual is not None:
        reserve = manual
        source = "fest"

    if reserve is None:
        seasonal, seasonal_src = seasonal_effective_reserve_soc(state, params, now)
        if seasonal is not None:
            reserve = seasonal
            source = seasonal_src

    storm = storm_reserve_soc(state, params)
    if storm is not None and (reserve is None or storm > reserve):
        reserve = storm
        source = f"Unwetter: {state.storm_warning}"

    return reserve, source


def reserve_hold_soc(
    state: MaestroState, params: MaestroParams, now: datetime
) -> float | None:
    """SoC (%) up to which the reserve locks discharge; None = no reserve.

    Grid-charged reserves (fixed, seasonal/storm with grid charge) hold a hysteresis
    band above the reserve, all others lock at the reserve itself.
    """
    reserve, _ = effective_reserve(state, params, now)
    if reserve is None:
        return None
    charged = [manual_reserve_soc(params)]
    if params.seasonal_grid_charge_enabled:
        s_soc, _ = seasonal_effective_reserve_soc(state, params, now)
        charged.append(s_soc)
    if params.storm_grid_charge_enabled:
        charged.append(storm_reserve_soc(state, params))
    return max(
        reserve,
        *(
            reserve_band(r, params.soc_hysteresis_percent)[1]
            for r in charged
            if r is not None
        ),
        0.0,
    )


def reserve_floor_soc(state: MaestroState, params: MaestroParams, now: datetime) -> float:
    """Boden (%), unter den die Netzladung den Akku nicht einplant: max(Ladeschwelle, Reserve-Sperre)."""
    return max(
        float(params.charge_threshold),
        float(reserve_hold_soc(state, params, now) or 0.0),
    )


def grid_budget_left_kwh(params: MaestroParams, grid_charged_today_kwh: float) -> float:
    """Rest der Sicherheitsgrenze (kWh); ``inf`` ohne Grenze."""
    if params.max_grid_charge_kwh <= 0:
        return math.inf
    return max(0.0, params.max_grid_charge_kwh - grid_charged_today_kwh)


def decide(
    state: MaestroState,
    params: MaestroParams,
    now: datetime,
    *,
    regelung_aktiv: bool = True,
    grid_outage: bool = False,
    curtailment_guard_active: bool = False,
    current_price: float | None = None,
    grid_charged_today_kwh: float = 0.0,
    hp_running: bool = False,
    hp_last_change_minutes: float = 999,
    force_discharge: bool = False,
    discharge_lock: bool = False,
    previous_phase: str | None = None,
    previous_phase_since: datetime | None = None,
    previous_battery_priority: bool = False,
    previous_reserve_charging: bool = False,
    price_plan: PricePlanAction | None = None,
) -> MaestroDecision:
    """Public entry point: run the decision cascade + post-process guards.

    The core cascade (:func:`_decide_core`) is unchanged; afterwards the
    Wallbox grid-avoidance guard may open the returned ``discharge_power_limit``
    so the home battery covers EV load instead of drawing from the grid (see
    :func:`_apply_wallbox_discharge_guard`).
    """
    decision = _decide_core(
        state,
        params,
        now,
        regelung_aktiv=regelung_aktiv,
        grid_outage=grid_outage,
        curtailment_guard_active=curtailment_guard_active,
        current_price=current_price,
        grid_charged_today_kwh=grid_charged_today_kwh,
        hp_running=hp_running,
        hp_last_change_minutes=hp_last_change_minutes,
        force_discharge=force_discharge,
        discharge_lock=discharge_lock,
        previous_phase=previous_phase,
        previous_phase_since=previous_phase_since,
        previous_battery_priority=previous_battery_priority,
        previous_reserve_charging=previous_reserve_charging,
        price_plan=price_plan,
    )
    decision = _apply_wallbox_priority(decision, state, params)
    grid_mode = wallbox_grid_charging(state, params, current_price=current_price)
    decision = _apply_wallbox_discharge_guard(
        decision, state, params, grid_mode_active=grid_mode,
    )
    return _apply_wallbox_grid_battery_cap(decision, state, params, grid_mode_active=grid_mode)


def _decide_core(
    state: MaestroState,
    params: MaestroParams,
    now: datetime,
    *,
    regelung_aktiv: bool = True,
    grid_outage: bool = False,
    curtailment_guard_active: bool = False,
    current_price: float | None = None,
    grid_charged_today_kwh: float = 0.0,
    hp_running: bool = False,
    hp_last_change_minutes: float = 999,
    force_discharge: bool = False,
    discharge_lock: bool = False,
    previous_phase: str | None = None,
    previous_phase_since: datetime | None = None,
    previous_battery_priority: bool = False,
    previous_reserve_charging: bool = False,
    price_plan: PricePlanAction | None = None,
    skip_feed_in: bool = False,
) -> MaestroDecision:
    """Determine the desired action for this control cycle.

    Priority (highest first):
      1. Regelung off → clear everything, return PHASE_OFF
      1.1 Grid outage (E3DC on backup power) → clear everything, PHASE_OFF
      2. Emergency charge (SoC < charge_threshold)
      3. Feed-in limit exceeded
      4. Seasonal reserve protection (SoC ≤ seasonal reserve, B1)
      5. EVCC Now-mode pause (D1)
      6. HT protection (peak tariff window + SoC above ht_min_dynamic)
      6.5 Morning Pre-Discharge
      6.75 Astro-Wait (sunrise gate: don't charge before sunrise + offset)
      7. Seasonal corridor
      8. Idle

    Wallbox and heat pump decisions are appended independently.
    """
    from .const import (
        FEED_IN_PV_DELAY_COOLDOWN_S,
        FEED_IN_RELEASE_EXCESS_W,
        FEED_IN_TRIGGER_EXCESS_W,
        PHASE_CORRIDOR,
        PHASE_CURTAILMENT_GUARD,
        PHASE_EMERGENCY,
        PHASE_EVCC_PAUSE,
        PHASE_FEED_IN_LIMIT,
        PHASE_FORCE_DISCHARGE,
        PHASE_DISCHARGE_LOCK,
        PHASE_HT_PROTECTION,
        PHASE_IDLE,
        PHASE_MORNING_DISCHARGE,
        PHASE_MORNING_CAP,
        PHASE_HARD_SOC_LIMIT,
    PHASE_ASTRO_WAIT,
        PHASE_OFF,
        PHASE_PV_DELAY,
        PHASE_RESERVE_PROTECTION,
        PHASE_SPREADING,
        PHASE_FAST_FLOOR,
        PHASE_GRID_CHARGE,
        PHASE_GRID_HOLD,
        POWER_MODE_CHARGE,
        POWER_MODE_DISCHARGE,
        POWER_MODE_IDLE,
        POWER_MODE_NORMAL,
    )

    trace = GateTrace()
    target = target_soc_for_time(now, params)

    # Resolve active tariff class once (Phase C).
    schedule = tariff_schedule_from_params(params)
    tariff_class = current_tariff_class(now, schedule, current_price)
    active_slot = active_tariff_slot(now, schedule)

    # Preisplan (aktiv): Netzladung bzw. Entladung halten aus der Preiskurve.
    # Nur wenn der Nutzer die Steuerung eingeschaltet hat und der Plan frisch ist
    # (der Koordinator liefert ``None`` bei veraltetem/fehlendem Plan). Der
    # Abregelschutz hat Vorrang.
    _plan_on = _price_plan_on(params, price_plan, curtailment_guard_active)
    _hard_cap_reached = (
        params.hard_soc_limit_enabled and state.soc >= params.hard_soc_limit
    )
    _budget_left_kwh = grid_budget_left_kwh(params, grid_charged_today_kwh)
    _plan_charge = bool(
        _plan_on
        and price_plan.charge_now
        and price_plan.target_soc is not None
        and state.soc < price_plan.target_soc
        and _budget_left_kwh > 0
        and not _hard_cap_reached
    )
    _plan_hold = bool(_plan_on and price_plan.hold_now)

    # Aktive Netzladung im low-Slot (§6.97) würde in diesem Tick laden. Phasen,
    # die nur PV-Ladung drosseln oder sperren (Reserve-Sperre, Morning-Cap,
    # Astro-Wait, Schnelllade-Boden, Akku-Priorität), weichen dann – sonst
    # schalten sie die bewusst angeforderte Netzladung stumm ab (Issue #13, #15).
    # Just-in-Time (#33): erst starten, wenn die Restzeit knapp für Volllast
    # bis zum Ziel reicht – PV kann vorher nachladen, ohne das Ziel zu riskieren.
    _gc_target = low_slot_grid_charge_target(state, params, now)
    _gc_need_kwh = max(
        0.0,
        (_gc_target - state.soc) / 100.0 * params.battery_capacity_kwh,
    )
    _gc_hours_left = (
        low_slot_hours_left(now, active_slot)
        if tariff_class == TARIFF_LOW
        else None
    )
    # Einmal gestartet, lädt JIT bis zum Ziel durch: ganze SoC-Schritte und
    # schwankende Prognosen würden den Start sonst wieder zurücknehmen.
    _gc_jit_due = (
        not params.low_slot_grid_charge_jit
        or previous_phase == PHASE_GRID_CHARGE
        or grid_charge_jit_due(
            _gc_need_kwh,
            params.max_charge_power / 1000.0,
            _gc_hours_left,
        )
    )
    _gc_open = (
        params.low_slot_grid_charge_enabled
        and tariff_class == TARIFF_LOW
        and not curtailment_guard_active
        and state.soc < _gc_target
        and _budget_left_kwh > 0
    )
    _grid_charge_pending = _gc_open and _gc_jit_due
    _gc_jit_waiting = _gc_open and not _gc_jit_due
    _evcc_now = (
        params.evcc_enabled
        and state.evcc_charging
        and state.evcc_mode == params.evcc_now_value
    )
    _evcc_grid_charge = bool(
        _evcc_now
        and params.evcc_grid_charge_enabled
        and params.tariff_mode == "dynamic"
        and not curtailment_guard_active
        and state.soc < params.charge_target
        and _budget_left_kwh > 0
        and not _hard_cap_reached
    )

    # Schwacher-PV-Tag: einmal pro Tick auswerten und als Flag durchreichen.
    # Bei aktivem Flag wird Spreading übersprungen, die Korridor-Pause umgangen
    # und im Korridor der volle PV-Überschuss genutzt – ABER nur solange die
    # Restprognose den Restbedarf bis zum Ladeende-SoC (params.charge_target)
    # nicht bereits deckt (Bedarfsprüfung, siehe low_yield_coverage_ratio).
    # Ohne jede Restprognose (Deckungsgrad None) bleibt die Priorität aktiv,
    # sobald der Tag als "schwach" markiert ist – das ist die konservative,
    # rückwärtskompatible Default-Haltung.
    _low_yield = is_low_yield_day(state, params, dt=now)
    _low_yield_coverage = (
        low_yield_coverage_ratio(state, params, params.charge_target)
        if _low_yield else None
    )
    _low_yield_release_threshold = (
        LOW_YIELD_RELEASE_COVERAGE
        if previous_battery_priority
        else LOW_YIELD_REENGAGE_COVERAGE
    )
    _low_yield_released = (
        _low_yield_coverage is not None
        and _low_yield_coverage >= _low_yield_release_threshold
    )
    # Forecast-Gate: Reicht die konservative (P10) Restprognose nicht, um den
    # Akku bis zum Ziel zu füllen (× Sicherheitsfaktor), hat der Akku Vorrang –
    # Spreading würde sonst drosseln und den Überschuss ins Netz schicken,
    # obwohl später zu wenig Sonne kommt. Ohne Forecast-Daten (None) bleibt das
    # Gate inaktiv → keine Verhaltensänderung gegenüber vorher.
    # Gegen das Ladeende-Ziel rechnen, nicht gegen die Tagesrampe: sonst greift
    # das Gate nie, solange der SoC über dem Rampenziel liegt.
    _forecast_insufficient = _is_forecast_insufficient(state, params, params.charge_target)
    _battery_priority = (_low_yield and not _low_yield_released) or _forecast_insufficient
    _spread_on = params.spreading_enabled and not _battery_priority

    # ── 1. Master switch off ────────────────────────────────────────────────
    gate = eval_gate("1.off", term("regelung_aktiv", regelung_aktiv, op=is_false))
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_OFF,
            reason="Regelung deaktiviert",
            charge_power_limit=None,
            discharge_power_limit=None,
            power_mode=POWER_MODE_NORMAL,
            target_soc=target,
            trace=trace,
        )

    # ── 1.1 Netzausfall ─────────────────────────────────────────────────────
    # Im Inselbetrieb versorgt das E3DC das Haus allein. Jedes Lade- oder
    # Entladelimit würde dort die Versorgung abwürgen, deshalb steht diese
    # Stufe über allen manuellen Schaltern und Reserven.
    gate = eval_gate("1.1.grid_outage", term("grid_outage", grid_outage, op=is_true))
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_OFF,
            reason="Netzausfall: E3DC regelt den Notstrom selbst, Limits freigegeben",
            charge_power_limit=None,
            discharge_power_limit=None,
            power_mode=POWER_MODE_NORMAL,
            target_soc=target,
            trace=trace,
        )

    # ── 1.5 Manuelle Entladung (Dashboard-Schalter) ─────────────────────────
    # Höchste Priorität nach dem Master-Switch: erzwingt aktive Entladung des
    # Akkus bis zur Notstromreserve / Ladeschwelle.
    gate = eval_gate(
        "1.5.force_discharge",
        term("force_discharge", force_discharge, op=is_true),
    )
    trace.record(gate)
    if gate.result:
        floor_soc = reserve_floor_soc(state, params, now)
        gate = eval_gate(
            "1.5.force_discharge.active",
            term("soc", state.soc, op=gt, expected=floor_soc, setting_key="charge_threshold"),
        )
        trace.record(gate)
        if gate.result:
            rate_w = max(100.0, min(params.force_discharge_power_w, params.max_charge_power))
            return MaestroDecision(
                phase=PHASE_FORCE_DISCHARGE,
                reason=(
                    f"Manuelle Entladung erzwungen: SoC {state.soc:.0f}\u202f% → "
                    f"Floor {floor_soc:.0f}\u202f%, {rate_w:.0f}\u202fW"
                ),
                power_mode=POWER_MODE_DISCHARGE,
                charge_power_limit=None,
                discharge_power_limit=rate_w,
                target_soc=target,
                trace=trace,
            )
        gate = eval_gate(
            "1.5.force_discharge.pause",
            term("soc", state.soc, op=not_gt, expected=floor_soc, setting_key="charge_threshold"),
        )
        trace.record(gate)
        return MaestroDecision(
            phase=PHASE_FORCE_DISCHARGE,
            reason=(
                f"Manuelle Entladung: SoC {state.soc:.0f}\u202f% ≤ Floor "
                f"{floor_soc:.0f}\u202f% → Pause"
            ),
            power_mode=POWER_MODE_IDLE,
            target_soc=target,
            trace=trace,
        )

    # ── 1.6 Manuelle Entladesperre (Dashboard-Schalter) ─────────────────────
    # NORMAL + Entlade-Cap: PV darf laden, Entladung nur bis zur eingestellten
    # Leistung (0 W = voll sperren). Gegenstück zur erzwungenen Entladung.
    # Geplante Netzladung des Preisplans entlädt nicht und läuft daher weiter.
    gate = eval_gate(
        "1.6.discharge_lock",
        term("discharge_lock", discharge_lock, op=is_true),
        term("plan_charge", _plan_charge, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        limit_w = max(0.0, min(float(params.discharge_lock_power_w), params.max_charge_power))
        return MaestroDecision(
            phase=PHASE_DISCHARGE_LOCK,
            reason=(
                f"Manuelle Entladesperre: max. {limit_w:.0f}\u202fW"
                if limit_w > 0
                else "Manuelle Entladesperre: Entladung gesperrt, PV darf laden"
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=None,
            discharge_power_limit=limit_w,
            target_soc=target,
            trace=trace,
        )

    feed_in_limit = _feed_in_limit_w(params)

    # ── 2. Emergency charge ─────────────────────────────────────────────────
    gate = eval_gate(
        "2.emergency",
        term(
            "soc", state.soc, op=lt, expected=params.charge_threshold,
            setting_key="charge_threshold",
        ),
    )
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_EMERGENCY,
            reason=f"SoC {state.soc:.0f}% unter Ladeschwelle {params.charge_threshold:.0f}%",
            power_mode=POWER_MODE_CHARGE,
            charge_power_limit=params.max_charge_power,
            target_soc=target,
            target_charge_power=params.max_charge_power,
            trace=trace,
        )

    # ── 3. Feed-in limit ────────────────────────────────────────────────────
    # Hysterese: Neuaktivierung erst ab FEED_IN_TRIGGER_EXCESS_W über dem Limit.
    # Phase wird gehalten solange excess > FEED_IN_RELEASE_EXCESS_W (verhindert
    # sofortigen Abbruch durch Messrauschen, z.B. 4–150 W Schwankungen).
    #
    # Halten: grid_power ist die Einspeisung *nach* dem eigenen Ladebefehl,
    # den diese Phase genau auf das Limit regelt – excess ≈ 0 beendet sie im
    # nächsten Takt, die Folgephase lädt weniger, und das Spiel beginnt von
    # vorn. Gehalten wird deshalb über den Überschuss ohne Akkuladung, und nur
    # solange die übrige Kaskade ihn nicht selbst aufnimmt.
    _feed_in_excess = state.grid_power - feed_in_limit
    _feed_in_needed = state.battery_power + _feed_in_excess
    gate = eval_gate(
        "3.feed_in.trigger",
        term("skip_feed_in", skip_feed_in, op=is_false),
        term(
            "feed_in_excess_w", _feed_in_excess, op=ge,
            expected=FEED_IN_TRIGGER_EXCESS_W,
        ),
    )
    trace.record(gate)
    _feed_in_active = gate.result
    gate = eval_gate(
        "3.feed_in.hold",
        term("skip_feed_in", skip_feed_in, op=is_false),
        term("feed_in_active", _feed_in_active, op=is_false),
        term("previous_phase", previous_phase, op=eq, expected=PHASE_FEED_IN_LIMIT),
        term(
            "feed_in_needed_w", _feed_in_needed, op=gt,
            expected=FEED_IN_RELEASE_EXCESS_W,
        ),
    )
    if not _feed_in_active:
        trace.record(gate)
    if gate.result:
        # The recursive call builds its own trace from the remaining ladder; if it
        # absorbs the excess it is returned as-is (with that trace).
        fallback = _decide_core(
            state,
            params,
            now,
            regelung_aktiv=regelung_aktiv,
            grid_outage=grid_outage,
            curtailment_guard_active=curtailment_guard_active,
            current_price=current_price,
            grid_charged_today_kwh=grid_charged_today_kwh,
            hp_running=hp_running,
            hp_last_change_minutes=hp_last_change_minutes,
            force_discharge=force_discharge,
            discharge_lock=discharge_lock,
            previous_phase=previous_phase,
            previous_phase_since=previous_phase_since,
            previous_battery_priority=previous_battery_priority,
            previous_reserve_charging=previous_reserve_charging,
                price_plan=price_plan,
            skip_feed_in=True,
        )
        if fallback.charge_power_limit is None:
            absorbs = fallback.power_mode == POWER_MODE_NORMAL
        else:
            absorbs = fallback.charge_power_limit >= _feed_in_needed
        if absorbs:
            return fallback
        # Modifier, not a phase winner: append without touching ``winning_gate``.
        trace.gates.append(eval_gate(
            "3.feed_in.hold.not_absorbed",
            term("fallback_absorbs", absorbs, op=is_false),
        ))
        _feed_in_active = True
    if _feed_in_active:
        # Akku-voll-Schutz: bei (nahezu) vollem Akku kann eine zusätzliche
        # Ladeanforderung den Überschuss nicht aufnehmen → Wechselrichter
        # regelt PV von selbst ab. Statt einen wirkungslosen Ladebefehl zu
        # senden, geben wir IDLE zurück und lassen die Limits frei.
        gate = eval_gate(
            "3.feed_in.battery_full",
            term("soc", state.soc, op=ge, expected=BATTERY_FULL_SOC_CEILING),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_IDLE,
                reason=(
                    f"Einspeisung {state.grid_power:.0f}W > Limit {feed_in_limit:.0f}W, "
                    f"aber SoC {state.soc:.0f}% ≥ {BATTERY_FULL_SOC_CEILING:.0f}% – "
                    "Akku voll, keine zusätzliche Ladeanforderung"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=None,
                target_soc=target,
                trace=trace,
            )
        excess = _feed_in_excess
        boost = min(_feed_in_needed, params.max_charge_power)
        if trace.winning_gate not in ("3.feed_in.trigger", "3.feed_in.hold"):
            trace.record(eval_gate(
                "3.feed_in.hold",
                term("feed_in_active", _feed_in_active, op=is_true),
            ))
        return MaestroDecision(
            phase=PHASE_FEED_IN_LIMIT,
            reason=(
                f"Einspeisung {state.grid_power:.0f}W > Limit {feed_in_limit:.0f}W, "
                f"Ladeleistung auf {boost:.0f}W erhöht"
            ),
            power_mode=POWER_MODE_CHARGE,
            charge_power_limit=boost,
            target_soc=target,
            target_charge_power=boost,
            feed_in_excess_w=excess,
            trace=trace,
        )

    # ── 4. Seasonal reserve protection (B1) ───────────────────────────────────────────────
    # Soll NUR die Entladung sperren (siehe Reason-Text) – nicht hart alles
    # blockieren. POWER_MODE_IDLE schickt dem E3DC jedoch RSCP-Modus "1"
    # (manueller Hard-Lock), der auch die Ladung und das E3DC-Eigenmanagement
    # (inkl. externer Steuerungen wie EVCC) sperrt. Analog zur EVCC-Now-Pause
    # (§5) daher NORMAL + discharge_power_limit=0 statt IDLE – das sperrt nur
    # die Entladung, lässt PV-/Netzladung aber durch.
    #
    # Ausnahme: Lädt die aktive Netzladung im low-Slot, der Preisplan oder
    # EVCC-Sofortladen gerade über die Reserve hinaus (Issue #13, #68), müssen
    # die Gates weiter unten erreichbar bleiben.
    # Ohne anstehende Netzladung (Ziel 0 oder erreicht, Grenze erschöpft)
    # bleibt die Reserve geschützt.
    # Grid-charged reserves (fixed, seasonal, storm with grid charge) charge
    # from below the reserve up to one SoC-hysteresis band above it; that band
    # is held by 4.reserve.protection without any remembered state (Issue #69).
    _reserve_hyst = params.soc_hysteresis_percent
    manual_reserve = manual_reserve_soc(params)
    if manual_reserve is not None:
        charge_until = reserve_band(manual_reserve, _reserve_hyst)[1]
        gate = eval_gate(
            "4.reserve.manual_charge",
            term("manual_reserve_set", True, op=is_true),
            term(
                "reserve_charge_due",
                reserve_grid_charge_due(
                    state.soc,
                    manual_reserve,
                    _reserve_hyst,
                    previous_reserve_charging=previous_reserve_charging,
                ),
                op=is_true,
                setting_key="fixed_reserve_soc",
            ),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_RESERVE_PROTECTION,
                reason=(
                    f"Notstromreserve {manual_reserve:.0f}% (fest), SoC {state.soc:.0f}% – "
                    f"Netzladung bis {charge_until:.0f}%, {params.max_charge_power:.0f} W"
                ),
                power_mode=POWER_MODE_CHARGE,
                charge_power_limit=params.max_charge_power,
                discharge_power_limit=0.0,
                target_soc=charge_until,
                target_charge_power=params.max_charge_power,
                trace=trace,
            )
    seasonal_res, seasonal_src = seasonal_effective_reserve_soc(state, params, now)
    if seasonal_res is not None:
        charge_until = reserve_band(seasonal_res, _reserve_hyst)[1]
        gate = eval_gate(
            "4.reserve.seasonal_charge",
            term("seasonal_grid_charge_enabled", params.seasonal_grid_charge_enabled, op=is_true),
            term(
                "reserve_charge_due",
                reserve_grid_charge_due(
                    state.soc,
                    seasonal_res,
                    _reserve_hyst,
                    previous_reserve_charging=previous_reserve_charging,
                ),
                op=is_true,
            ),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_RESERVE_PROTECTION,
                reason=(
                    f"Notstromreserve {seasonal_res:.0f}% ({seasonal_src}), SoC {state.soc:.0f}% – "
                    f"Netzladung bis {charge_until:.0f}%, {params.max_charge_power:.0f} W"
                ),
                power_mode=POWER_MODE_CHARGE,
                charge_power_limit=params.max_charge_power,
                discharge_power_limit=0.0,
                target_soc=charge_until,
                target_charge_power=params.max_charge_power,
                trace=trace,
            )
    storm_reserve = storm_reserve_soc(state, params)
    if storm_reserve is not None:
        charge_until = reserve_band(storm_reserve, _reserve_hyst)[1]
        gate = eval_gate(
            "4.reserve.storm_charge",
            term(
                "storm_grid_charge_enabled", params.storm_grid_charge_enabled,
                op=is_true, setting_key="storm_grid_charge_enabled",
            ),
            term(
                "reserve_charge_due",
                reserve_grid_charge_due(
                    state.soc,
                    storm_reserve,
                    _reserve_hyst,
                    previous_reserve_charging=previous_reserve_charging,
                ),
                op=is_true,
                setting_key="storm_reserve_soc",
            ),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_RESERVE_PROTECTION,
                reason=(
                    f"Unwetterreserve {storm_reserve:.0f}% ({state.storm_warning}), "
                    f"SoC {state.soc:.0f}% – Netzladung bis {charge_until:.0f}%, "
                    f"{params.max_charge_power:.0f} W"
                ),
                power_mode=POWER_MODE_CHARGE,
                charge_power_limit=params.max_charge_power,
                discharge_power_limit=0.0,
                target_soc=charge_until,
                target_charge_power=params.max_charge_power,
                trace=trace,
            )
    reserve_soc, source = effective_reserve(state, params, now)
    hold_soc = reserve_hold_soc(state, params, now)
    if reserve_soc is not None and hold_soc is not None:
        gate = eval_gate(
            "4.reserve.protection",
            term("soc", state.soc, op=le, expected=hold_soc),
            term("plan_charge", _plan_charge, op=is_false),
            term("grid_charge_pending", _grid_charge_pending, op=is_false),
            term("evcc_grid_charge", _evcc_grid_charge, op=is_false),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_RESERVE_PROTECTION,
                reason=(
                    f"Notstromreserve {reserve_soc:.0f}% ({source}), SoC {state.soc:.0f}% – "
                    f"Entladung bis {hold_soc:.0f}% gesperrt"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=None,
                discharge_power_limit=0.0,
                target_soc=target,
                trace=trace,
            )

    # ── 5. EVCC Now-mode pause (D1) ───────────────────────────────────────────────────────
    gate = eval_gate(
        "5.evcc_pause",
        term("evcc_enabled", params.evcc_enabled, op=is_true),
        term("evcc_charging", state.evcc_charging, op=is_true),
        term("evcc_mode", state.evcc_mode, op=eq, expected=params.evcc_now_value),
    )
    trace.record(gate)
    if gate.result:
        if params.evcc_grid_charge_enabled:
            gate = eval_gate(
                "5.evcc_pause.grid_charge",
                term(
                    "evcc_grid_charge_enabled", params.evcc_grid_charge_enabled,
                    op=is_true, setting_key="evcc_grid_charge_enabled",
                ),
                term("tariff_mode", params.tariff_mode, op=eq, expected="dynamic"),
                term("curtailment_guard_active", curtailment_guard_active, op=is_false),
                term(
                    "soc", state.soc, op=lt, expected=params.charge_target,
                    setting_key="charge_target",
                ),
                term("grid_budget_left_kwh", _budget_left_kwh, op=gt, expected=0),
                term("hard_cap_reached", _hard_cap_reached, op=is_false),
            )
            trace.record(gate)
        if _evcc_grid_charge:
            return MaestroDecision(
                phase=PHASE_EVCC_PAUSE,
                reason=(
                    f"Sofortladen ({params.evcc_now_value!r}) – Akku lädt aus dem Netz "
                    f"mit {params.max_charge_power:.0f} W, SoC {state.soc:.0f}% → "
                    f"{params.charge_target:.0f}%"
                ),
                power_mode=POWER_MODE_CHARGE,
                charge_power_limit=params.max_charge_power,
                discharge_power_limit=0.0,
                target_soc=params.charge_target,
                target_charge_power=params.max_charge_power,
                trace=trace,
            )
        if params.evcc_house_limit_enabled:
            # Ohne Wallbox-Messwert steckt das Auto womöglich im Hausverbrauch,
            # dann gilt der feste Wert. Mit Netzladung bleibt der Akku nach dem
            # Ziel gesperrt, sonst würde er ständig entladen und nachgeladen.
            gate = eval_gate(
                "5.evcc_pause.house_limit",
                term(
                    "evcc_house_limit_enabled", params.evcc_house_limit_enabled,
                    op=is_true, setting_key="evcc_house_limit_enabled",
                ),
                term("wallbox_power", state.wallbox_power, op=gt, expected=WALLBOX_CHARGING_W),
                term(
                    "evcc_grid_charge",
                    params.evcc_grid_charge_enabled and params.tariff_mode == "dynamic",
                    op=is_false,
                ),
            )
            trace.record(gate)
            if gate.result:
                max_w = (
                    params.max_discharge_power
                    if params.max_discharge_power is not None
                    else params.max_charge_power
                )
                return MaestroDecision(
                    phase=PHASE_EVCC_PAUSE,
                    # Ohne Wattzahl: sonst entsteht bei jeder Laständerung ein Protokolleintrag.
                    reason=(
                        f"Sofortladen ({params.evcc_now_value!r}) – Akku versorgt nur das Haus, "
                        "Entladung folgt dem Hausverbrauch"
                    ),
                    power_mode=POWER_MODE_NORMAL,
                    charge_power_limit=None,
                    discharge_power_limit=min(max(0.0, float(state.house_power)), float(max_w)),
                    target_soc=target,
                    trace=trace,
                )
        limit_w = params.evcc_discharge_limit_w
        if limit_w <= 0:
            # Entladung vollständig sperren
            gate = eval_gate(
                "5.evcc_pause.lock",
                term(
                    "evcc_discharge_limit_w",
                    limit_w,
                    op=le,
                    expected=0,
                    setting_key="evcc_discharge_limit_w",
                ),
            )
            trace.record(gate)
            return MaestroDecision(
                phase=PHASE_EVCC_PAUSE,
                reason=f"EVCC lädt im Now-Modus ({params.evcc_now_value!r}) – Entladung gesperrt",
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=None,
                discharge_power_limit=0.0,
                target_soc=target,
                trace=trace,
            )
        else:
            # Entladung auf Grundlastwert begrenzen
            gate = eval_gate(
                "5.evcc_pause.limit",
                term(
                    "evcc_discharge_limit_w",
                    limit_w,
                    op=not_le,
                    expected=0,
                    setting_key="evcc_discharge_limit_w",
                ),
            )
            trace.record(gate)
            return MaestroDecision(
                phase=PHASE_EVCC_PAUSE,
                reason=f"EVCC lädt im Now-Modus ({params.evcc_now_value!r}) – Entladung auf {limit_w:.0f} W begrenzt",
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=None,
                discharge_power_limit=limit_w,
                target_soc=target,
                trace=trace,
            )

    # ── 5.5 Preisplan (aktiv) ────────────────────────────────────────────────────────────
    # Netzladung in günstigen Slots bzw. Entladung sperren, um Akku-Energie für
    # teurere Slots aufzusparen. Notfall/Einspeisebegrenzung/EVCC stehen davor.
    gate = eval_gate(
        "5.5.price_plan_charge",
        term("plan_charge", _plan_charge, op=is_true),
    )
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_GRID_CHARGE,
            reason=(
                f"Preisplan: Netzladung jetzt – SoC {state.soc:.0f}% → "
                f"{price_plan.target_soc:.0f}%"
            ),
            power_mode=POWER_MODE_CHARGE,
            charge_power_limit=params.max_charge_power,
            target_soc=price_plan.target_soc,
            target_charge_power=params.max_charge_power,
            trace=trace,
        )
    gate = eval_gate(
        "5.5.price_plan_hold",
        term("plan_hold", _plan_hold, op=is_true),
    )
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_GRID_HOLD,
            reason=(
                f"Preisplan: Entladung halten – Akku-Energie (SoC {state.soc:.0f}%) "
                "für teurere Slots aufsparen"
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=1 if _hard_cap_reached else None,
            discharge_power_limit=0.0,
            target_soc=target,
            trace=trace,
        )

    # ── 6. HT protection ─────────────────────────────────────────────────────────────────────
    if tariff_class == TARIFF_HIGH:
        slot_floor = active_slot.min_reserve_soc if active_slot else None
        adaptive_floor = adaptive_ht_reserve_soc(state, params, active_slot)
        if slot_floor is not None:
            ht_min = slot_floor
            ht_min_source = "Slot-Override"
        elif (
            params.low_slot_grid_charge_enabled
            and params.low_slot_forecast_based
        ):
            # Issue #27: Die Bridge plant bis zum Notstrom-/Ladeschwellen-Boden.
            # Eine höhere saisonale/adaptive HT-Sperre würde denselben Energie-
            # sockel hinter die teure Phase schieben. Expliziter Slot-Override
            # bleibt Vorrang.
            ht_min = reserve_floor_soc(state, params, now)
            ht_min_source = "Planungsboden"
        elif adaptive_floor is not None:
            ht_min = adaptive_floor
            ht_min_source = "verbrauchsadaptiv"
        else:
            ht_min = ht_min_dynamic(now, params)
            ht_min_source = "saisonal"
        # Floor-Semantik (analog Notstromreserve): Im Hochtarif deckt der Akku
        # das Haus, bis er auf die HT-Reserve fällt. Erst dann wird die
        # Entladung gesperrt, damit der Rest des HT-Fensters abgesichert bleibt.
        # Oberhalb der Reserve fällt die Entscheidung durch → normaler
        # Eigenverbrauch (POWER_MODE_NORMAL im Catch-all).
        #
        # POWER_MODE_IDLE nicht verwenden: RSCP-Modus "1" sperrt auch die Ladung
        # (siehe §4 Notstromreserve). Discussion #37: PV-Überschuss unter der
        # HT-Reserve muss weiter in den Akku dürfen.
        gate = eval_gate(
            "6.ht_protection",
            term("tariff_class", tariff_class, op=eq, expected=TARIFF_HIGH),
            term("soc", state.soc, op=le, expected=ht_min),
        )
        trace.record(gate)
        if gate.result:
            slot_start = active_slot.start_h if active_slot else 0.0
            slot_end = active_slot.end_h if active_slot else 24.0
            return MaestroDecision(
                phase=PHASE_HT_PROTECTION,
                reason=(
                    f"Hochtarif-Slot ({slot_start:.0f}–{slot_end:.0f} Uhr), "
                    f"SoC {state.soc:.0f}% ≤ HT-Reserve {ht_min:.0f}% ({ht_min_source}) – "
                    f"Entladung gesperrt"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=None,
                discharge_power_limit=0.0,
                target_soc=target,
                trace=trace,
            )
    # ── 6.4 Low-Slot-Halten: Ziel erreicht oder JIT wartet → Entladung sperren ─────────
    # Ohne diese Sperre entlädt das Haus den Akku unter das Ziel, die aktive
    # Netzladung (§6.97) lädt kurz darauf wieder nach – Lade-/Entlade-Schwingen
    # im Minutentakt (Issue #15). Wartet JIT auf den Start, würde der Akku das
    # Haus sonst im günstigen Fenster versorgen und später teuer nachgeladen.
    # PV-Überschuss darf weiter laden, außer der harte Max-SoC-Deckel greift.
    gate = eval_gate(
        "6.4.low_slot_hold.entry",
        term(
            "low_slot_grid_charge_enabled", params.low_slot_grid_charge_enabled,
            op=is_true,
        ),
        term("low_slot_hold_discharge", params.low_slot_hold_discharge, op=is_true),
        term("tariff_class", tariff_class, op=eq, expected=TARIFF_LOW),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        _hold_target = _gc_target
        gate = eval_gate(
            "6.4.low_slot_hold",
            term("hold_target", _hold_target, op=gt, expected=0),
            term(
                "target_reached_or_jit_waiting",
                state.soc >= _hold_target or _gc_jit_waiting,
                op=is_true,
            ),
        )
        trace.record(gate)
        if gate.result:
            _hold_cap = (
                1
                if params.hard_soc_limit_enabled and state.soc >= params.hard_soc_limit
                else None
            )
            if state.soc >= _hold_target:
                _hold_why = f"Ziel {_hold_target:.0f}% erreicht (SoC {state.soc:.0f}%)"
            else:
                _hold_why = (
                    f"Just-in-Time wartet, noch {_gc_hours_left or 0.0:.1f} h Fenster "
                    f"(SoC {state.soc:.0f}% < Ziel {_hold_target:.0f}%)"
                )
            return MaestroDecision(
                phase=PHASE_GRID_HOLD,
                reason=(
                    f"Günstiger Slot: {_hold_why} – Entladung gesperrt, "
                    "Haus läuft aus dem günstigen Netz"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=_hold_cap,
                discharge_power_limit=0.0,
                target_soc=_hold_target,
                trace=trace,
            )

    # ── 6.5 Morning Pre-Discharge ──────────────────────────────────────────────────────
    _md_decision = _morning_discharge_decision(
        state, params, now, target, current_price, trace=trace
    )
    if _md_decision is not None:
        return _md_decision

    # ── 6.7 Morning-Cap: block charging until cap_until_h (must run BEFORE astro_wait) ─
    # Morning-Cap is a hard SoC ceiling — it overrides astro_wait, otherwise astro_wait
    # would hand control back to E3DC and the device would charge to 100% on its own,
    # ignoring the cap. Convention: POWER_MODE_NORMAL + charge_power_limit=1 W blocks
    # charging while leaving discharge free, so the battery still covers the house load.
    #
    # Yields to Curtailment Guard and on weak-PV days. We yield on the *latched*
    # low-yield flag (``_low_yield``), not just on the intraday-gated
    # ``_battery_priority``: on a day whose *total* forecast is weak but whose
    # *morning* is sunny, the remaining-forecast coverage gate can momentarily
    # release the priority (``_low_yield_released``) and thereby re-enable the cap
    # — so the morning surplus gets exported and the battery stays short when the
    # afternoon clouds over. On a latched weak-PV day the midday PV peak is low, so
    # the cap's purpose (leave headroom for midday PV / avoid curtailment) does not
    # apply and blocking only causes the exact failure the low-yield path exists to
    # prevent. ``_forecast_insufficient`` is included so the cap also yields when the
    # remaining forecast cannot fill the battery even on non-latched days.
    # (``_low_yield or _forecast_insufficient`` == ``_battery_priority or _low_yield``.)
    _morning_cap_yields = _low_yield or _forecast_insufficient
    gate = eval_gate(
        "6.7.morning_cap",
        term("morning_cap_enabled", params.morning_cap_enabled, op=is_true),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        term("morning_cap_yields", _morning_cap_yields, op=is_false),
        term("grid_charge_pending", _grid_charge_pending, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        hour_now = now.hour + now.minute / 60
        gate = eval_gate(
            "6.7.morning_cap.active",
            term(
                "hour_now",
                hour_now,
                op=lt,
                expected=params.morning_cap_until_h,
                setting_key="morning_cap_until_h",
            ),
            term(
                "soc",
                state.soc,
                op=ge,
                expected=params.morning_cap_soc,
                setting_key="morning_cap_soc",
            ),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_MORNING_CAP,
                reason=(
                    f"Morning-Cap: SoC {state.soc:.0f}% ≥ Cap {params.morning_cap_soc:.0f}% "
                    f"(aktiv bis {params.morning_cap_until_h:.1f} Uhr lokal, "
                    f"jetzt {hour_now:.1f} Uhr)"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=1,  # 1 W = effektiv keine Ladung, Entladen frei
                target_soc=target,
                trace=trace,
            )

    # ── 6.75 Astro-Wait: Ladestart-Sperre bis Sonnenaufgang + Offset ────────────────
    # NORMAL + 1 W: blockt Laden, lässt Entladung zur Hausabdeckung zu (sonst würde
    # der Akku nachts unnötig auf 100 % bleiben oder gar Netzbezug verursachen).
    # Weicht an schwachen PV-Tagen wie das Morning-Cap: ohne Mittagsspitze gibt es
    # keinen Grund, Platz freizuhalten – der Morgen-Überschuss ginge nur ins Netz.
    gate = eval_gate(
        "6.75.astro_wait",
        term("astro_enabled", params.astro_enabled, op=is_true),
        term(
            "soc",
            state.soc,
            op=lt,
            expected=params.charge_target,
            setting_key="charge_target",
        ),
        term("grid_charge_pending", _grid_charge_pending, op=is_false),
        term("weak_pv_day", _morning_cap_yields, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        sunrise_h, _ = astro_sunrise_sunset(now, params)
        charge_start_gate_h = sunrise_h + params.charge_start_sunrise_offset_h
        hour_now = now.hour + now.minute / 60
        # delay_min_soc: Floor unterhalb dem astro_wait nicht blockieren darf.
        gate = eval_gate(
            "6.75.astro_wait.active",
            term("hour_now", hour_now, op=lt, expected=charge_start_gate_h),
            term(
                "soc",
                state.soc,
                op=ge,
                expected=params.delay_min_soc,
                setting_key="delay_min_soc",
            ),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_ASTRO_WAIT,
                reason=(
                    f"Astro-Modus: Ladestart ab {charge_start_gate_h:.1f} Uhr "
                    f"(Sonnenaufgang {sunrise_h:.1f} Uhr + {params.charge_start_sunrise_offset_h:.1f} h), "
                    f"SoC {state.soc:.0f}%"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=1,  # 1 W = effektiv keine Ladung, Entladen frei
                target_soc=target,
                trace=trace,
            )

    # ── 6.9 Hard SoC Limit (G0): aktiver Lade-Stop oberhalb des Deckels ─────────────
    # Sobald SoC ≥ hard_soc_limit greift ein 1 W-Lade-Limit (Entladung bleibt
    # frei). Der Curtailment Guard ist absichtlich ausgenommen, damit sonst
    # abgeregelte PV-Leistung weiter in den Akku gepuffert werden kann.
    gate = eval_gate(
        "6.9.hard_soc_limit",
        term("hard_soc_limit_enabled", params.hard_soc_limit_enabled, op=is_true),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        term(
            "soc",
            state.soc,
            op=ge,
            expected=params.hard_soc_limit,
            setting_key="hard_soc_limit",
        ),
    )
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_HARD_SOC_LIMIT,
            reason=(
                f"Hard-SoC-Limit: SoC {state.soc:.0f}\u202f% \u2265 Deckel "
                f"{params.hard_soc_limit:.0f}\u202f% \u2013 Ladung blockiert, "
                "Entladen frei (Abregelschutz bleibt aktiv)"
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=1,  # 1 W = effektiv keine Ladung
            target_soc=target,
            trace=trace,
        )

    # ── 6.95 Schnelllade-Boden ───────────────────────────────────────────
    # Solange SoC < fast_charge_floor_soc: kein Korridor-Cap,
    # charge_power_limit = max_charge_power → E3DC nutzt vollen PV-Überschuss.
    # Curtailment Guard hat höhere Priorität (bereits vorab aktiv, falls nötig).
    # Tagesrampe aus wirkt wie ein Boden auf Ladeende-Ziel: voller Überschuss bis dahin.
    _ramp_off = params.charge_ramp_disabled
    _floor_on, _floor_soc = _fast_floor(params)
    gate = eval_gate(
        "6.95.fast_floor",
        term("fast_charge_floor_enabled", _floor_on, op=is_true),
        term(
            "soc",
            state.soc,
            op=lt,
            expected=_floor_soc,
            setting_key="charge_target" if _ramp_off else "fast_charge_floor_soc",
        ),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        term("grid_charge_pending", _grid_charge_pending, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        _floor_label = "Tagesrampe aus" if _ramp_off else "Schnelllade-Boden"
        return MaestroDecision(
            phase=PHASE_FAST_FLOOR,
            reason=(
                f"{_floor_label}: SoC {state.soc:.0f}\u202f% < "
                f"Ziel {_floor_soc:.0f}\u202f% "
                f"\u2192 voller PV-\u00dcberschuss"
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=params.max_charge_power,
            target_soc=_floor_soc,
            trace=trace,
        )

    # ── 6.96 Akku-Priorität: PV-Überschuss-Priorität (wie Korridor 7d) ───
    # Greift bei schwachem PV-Tag ODER unzureichender Restprognose (P10).
    # NORMAL + max_charge_power: E3DC nutzt PV-Überschuss selbst, kein Netzbezug.
    # Fester Cap statt Momentan-Überschuss → kein ständiges Nachregeln.
    # Ausnahme: Steht die aktive Netzladung im low-Slot (§6.97) an, hat sie als
    # bewusster Nutzerwunsch (explizit zum Überbrücken schwacher PV-Tage
    # gedacht) Vorrang vor dieser Heuristik – sonst verhindert schon minimale
    # Resteinstrahlung (_pv_now > 0) dauerhaft die gewünschte Netzladung tagsüber.
    gate = eval_gate(
        "6.96.battery_priority.entry",
        term("battery_priority", _battery_priority, op=is_true),
        term(
            "soc", state.soc, op=lt, expected=params.charge_target,
            setting_key="charge_target",
        ),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        term("grid_charge_pending", _grid_charge_pending, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        _pv_now = (
            state.pv_power_instant
            if state.pv_power_instant is not None
            else state.pv_power
        ) or 0.0
        gate = eval_gate(
            "6.96.battery_priority",
            term("pv_now_w", _pv_now, op=gt, expected=0),
        )
        trace.record(gate)
        if gate.result:
            _prio_note = (
                "Schwacher-PV-Tag"
                if (_low_yield and not _low_yield_released)
                else "Prognose unzureichend"
            )
            _coverage_note = (
                f", Restprognose-Deckung {_low_yield_coverage:.2f}"
                if _low_yield_coverage is not None
                else ""
            )
            # Dieser Zweig lädt bewusst über das Tages-Rampenziel (``target``)
            # hinaus bis zum Ladeende-SoC (``params.charge_target``) – der
            # Akku soll den vollen PV-Überschuss aufnehmen, solange die
            # Restprognose den Bedarf nicht sicher deckt. target_soc spiegelt
            # deshalb das tatsächlich verfolgte Ziel (Ladeende-SoC), nicht
            # das an diesem Tick übersteuerte Rampenziel – sonst widersprechen
            # sich Sensor-Anzeige ("Ziel X %") und Aktion (Ladung bis 100 %).
            _ramp_override_note = (
                f" (Rampen-Ziel {target:.0f}% übersteuert)"
                if params.charge_target > target
                else ""
            )
            return MaestroDecision(
                phase=PHASE_CORRIDOR,
                reason=(
                    f"Ladekorridor [{_prio_note}: Überschuss-Priorität]: "
                    f"SoC {state.soc:.0f}% → Ladeende-Ziel {params.charge_target:.0f}%"
                    f"{_ramp_override_note}, "
                    f"max_charge {params.max_charge_power:.0f} W "
                    f"(E3DC nutzt PV-Überschuss, kein Netz{_coverage_note})"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=params.max_charge_power,
                target_soc=params.charge_target,
                target_charge_power=params.max_charge_power,
                battery_priority=True,
                trace=trace,
            )

    # ── 6.97 Aktive Netzladung im low-Slot (NT-Fenster) ──────────────────
    # Anders als der passive TARIFF_LOW-Bypass in _apply_house_ceiling (der nur
    # das PV-Ceiling aufhebt) lädt diese Phase AKTIV aus dem Netz, um ein
    # günstiges Fenster zu nutzen und die Zeit bis zur PV-Deckung zu
    # überbrücken. Unabhängig vom tariff_mode, weil hier ein bewusster
    # Nutzerwunsch vorliegt. Die Sicherheitsgrenze max_grid_charge_kwh stoppt
    # nur im Fehlerfall; Curtailment-Guard hat weiterhin Vorrang.
    gate = eval_gate(
        "6.97.grid_charge",
        term(
            "low_slot_grid_charge_enabled", params.low_slot_grid_charge_enabled,
            op=is_true,
        ),
        term("tariff_class", tariff_class, op=eq, expected=TARIFF_LOW),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        term("soc", state.soc, op=lt, expected=_gc_target),
        term("budget_left_kwh", _budget_left_kwh, op=gt, expected=0),
        term("jit_due", _gc_jit_due, op=is_true),
    )
    trace.record(gate)
    if gate.result:
        if not params.low_slot_forecast_based:
            target_src = "fest"
        elif state.low_slot_need_kwh is None:
            target_src = "fest, keine Verbrauchsprofile"
        else:
            target_src = f"Bedarf {state.low_slot_need_kwh:.1f} kWh bis zum nächsten günstigen Fenster"
        budget_note = (
            f", Sicherheitsgrenze noch {_budget_left_kwh:.1f} kWh"
            if math.isfinite(_budget_left_kwh)
            else ""
        )
        jit_note = (
            f", Just-in-Time noch {_gc_hours_left:.1f} h Fenster"
            if params.low_slot_grid_charge_jit and _gc_hours_left is not None
            else ""
        )
        gc_power = params.max_charge_power
        if not params.low_slot_grid_charge_jit and params.low_slot_grid_charge_even:
            gc_power = max(
                params.min_charge_power,
                grid_charge_even_power_w(
                    _gc_need_kwh, params.max_charge_power, _gc_hours_left
                ),
            )
            if _gc_hours_left is not None:
                jit_note = (
                    f", gleichmäßig {gc_power:.0f} W über {_gc_hours_left:.1f} h Fenster"
                )
        return MaestroDecision(
            phase=PHASE_GRID_CHARGE,
            reason=(
                f"Netzladung im günstigen Slot: SoC {state.soc:.0f}% < "
                f"Ziel {_gc_target:.0f}% ({target_src}){budget_note}{jit_note}"
            ),
            power_mode=POWER_MODE_CHARGE,
            charge_power_limit=gc_power,
            target_soc=_gc_target,
            target_charge_power=gc_power,
            trace=trace,
        )

    charge_power = desired_charge_power(state.soc, target, params, now)
    gate = eval_gate(
        "7.corridor.entry",
        term("charge_power", charge_power, op=gt, expected=0),
        term(
            "soc", state.soc, op=lt, expected=params.charge_target,
            setting_key="charge_target",
        ),
    )
    trace.record(gate)
    if gate.result:
        # 7a. PV forecast → delay charging if enough sun expected today
        # Aber NICHT bei aktivem Abregelschutz: dort muss Ladung als Senke
        # für überschüssige PV einspringen, sonst wird Strom abgeregelt.
        gate = eval_gate(
            "7a.pv_delay.entry",
            term("pv_forecast_enabled", params.pv_forecast_enabled, op=is_true),
            term(
                "pv_forecast_available",
                state.pv_forecast_remaining_kwh is not None,
                op=is_true,
            ),
            term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        )
        trace.record(gate)
        if gate.result:
            required_kwh = max(
                0.0,
                (target - state.soc) / 100.0 * params.battery_capacity_kwh,
            )
            min_required = max(
                params.pv_forecast_threshold_kwh,
                required_kwh * params.pv_forecast_safety_factor,
            )
            charge_end_h = seasonal_charge_end_hour(now, params)
            hour_now = now.hour + now.minute / 60
            # only delay before charge-end time → otherwise we'd never fill
            # delay_min_soc: SoC-Floor – darunter darf pv_delay nicht blockieren,
            # damit der Korridor erst die Mindestreserve auflädt.
            # Anti-Pendel-Cooldown: pv_delay direkt nach feed_in_limit unterdrücken,
            # damit das feed_in_limit → pv_delay → feed_in_limit-Dreieck endet.
            _pv_delay_cooldown_ok = not (
                previous_phase == PHASE_FEED_IN_LIMIT
                and previous_phase_since is not None
                and (now - previous_phase_since).total_seconds() < FEED_IN_PV_DELAY_COOLDOWN_S
            )
            # Bei aktivem Spreading hat die zeitbasierte Spreading-Rate Vorrang
            # über pv_delay. Sonst preempted pv_delay die Spreading-Phase und
            # fällt durch charge_power_limit=None auf den E3DC-Default zurück
            # → Wechselrichter lädt mit voller PV-Überschussleistung statt
            # gleichmäßig über das Tagesfenster. Analog zur Korridor-Pause
            # weiter unten.
            _spreading_blocks_pv_delay = (
                _spread_on and state.soc < BATTERY_FULL_SOC_CEILING
            )
            # Gelatchter Schwacher-PV-Tag: nicht auf spätere Sonne warten
            # (analog Morning-Cap), auch wenn die Restprognose-Deckung die
            # Akku-Priorität gerade freigegeben hat.
            gate = eval_gate(
                "7a.pv_delay",
                term(
                    "pv_forecast_remaining_kwh", state.pv_forecast_remaining_kwh,
                    op=ge, expected=min_required,
                ),
                term("hour_now", hour_now, op=lt, expected=charge_end_h),
                term(
                    "soc", state.soc, op=ge, expected=params.delay_min_soc,
                    setting_key="delay_min_soc",
                ),
                term("cooldown_ok", _pv_delay_cooldown_ok, op=is_true),
                term(
                    "spreading_blocks_pv_delay", _spreading_blocks_pv_delay,
                    op=is_false,
                ),
                term("low_yield", _low_yield, op=is_false),
            )
            trace.record(gate)
            _pv_delay_gate_ok = gate.result
            if _LOGGER.isEnabledFor(logging.DEBUG):
                _LOGGER.debug(
                    "[pv_delay-gate] would_trigger=%s pv_remain=%.1fkWh "
                    "min_req=%.1fkWh hour=%.2f end=%.2f soc=%.1f%% "
                    "floor=%.1f%% cooldown_ok=%s spread_on=%s low_yield=%s "
                    "spread_blocks=%s ceiling=%.1f%%",
                    _pv_delay_gate_ok,
                    state.pv_forecast_remaining_kwh,
                    min_required,
                    hour_now,
                    charge_end_h,
                    state.soc,
                    params.delay_min_soc,
                    _pv_delay_cooldown_ok,
                    _spread_on,
                    _low_yield,
                    _spreading_blocks_pv_delay,
                    BATTERY_FULL_SOC_CEILING,
                )
            if _pv_delay_gate_ok:
                floor_note = (
                    f", Floor {params.delay_min_soc:.0f}%"
                    if params.delay_min_soc > 0
                    else ""
                )
                # power_mode=NORMAL + charge_power_limit=0 → sendet max_charge=0
                # an den E3DC (Lade-Sperre), lässt aber die Entladung frei.
                # Das Haus darf weiter aus dem Akku versorgt werden, z. B.
                # bei kurzen PV-Einbrüchen durch Bewölkung. Discharge-Sperre
                # ist ausschließlich der Notstromreserve vorbehalten.
                return MaestroDecision(
                    phase=PHASE_PV_DELAY,
                    reason=(
                        f"PV-Prognose {state.pv_forecast_remaining_kwh:.1f} kWh "
                        f"≥ benötigt {min_required:.1f} kWh → Ladung verzögert "
                        f"(SoC {state.soc:.0f}% → Ziel {target:.0f}%{floor_note})"
                    ),
                    power_mode=POWER_MODE_NORMAL,
                    charge_power_limit=0.0,
                    target_soc=target,
                    trace=trace,
                )
        # 7b. Lower-corridor pause: if charge power too low and no curtailment → idle
        # ABER: bei aktivem Spreading hat die zeitbasierte Spreading-Rate
        # Vorrang. Sonst entstehen Treppen, weil time_to_target_power knapp
        # über interim-target winzige Leistungen liefert (< lower_corridor)
        # → IDLE → Pause → Lücke wächst → CORRIDOR feuert hart → Pause …
        # Mit spreading_enabled fällt der Code stattdessen durch zur
        # Spreading-Phase und produziert eine glatte Ladekurve.
        gate = eval_gate(
            "7b.lower_corridor_pause",
            term(
                "lower_corridor_pause_enabled", params.lower_corridor_pause_enabled,
                op=is_true,
            ),
            term(
                "charge_power", charge_power, op=lt, expected=params.lower_corridor,
                setting_key="lower_corridor",
            ),
            term("curtailment_guard_active", curtailment_guard_active, op=is_false),
            term("battery_priority", _battery_priority, op=is_false),
            # gelatchter Schwacher-PV-Tag: keine Korridor-Pause
            term("low_yield", _low_yield, op=is_false),
            term(
                "spreading_smooths",
                _spread_on and state.soc < BATTERY_FULL_SOC_CEILING,
                op=is_false,
            ),
        )
        trace.record(gate)
        if gate.result:
            return _corridor_pause_decision(
                f"Korridor-Pause: Soll-Ladeleistung {charge_power:.0f} W "
                f"< unterer Korridor {params.lower_corridor:.0f} W",
                block_charge=_spread_on,
                params=params,
                target=target,
                trace=trace,
            )
        # 7c. Spreading-Cap auf Korridor: Wenn Spreading aktiv ist, begrenzt
        # die zeitbasierte Spreading-Rate (kWh bis Ladeende / Restzeit) zusätzlich
        # die Korridor-Leistung. Damit wird auch im Korridor (SoC < charge_target)
        # auf eine sanfte, gleichmäßige Ladekurve geglättet, statt dass der
        # Wechselrichter zwischen 0 W und max_charge_power oszilliert. Die
        # Spreading-Obergrenze bleibt das Spreading-Ziel (typ. 100 %), damit
        # die Rate konsistent ist mit der Phase nach Erreichen von charge_target.
        smoothing_note = ""
        _cap_upper_soc = (
            params.charge_target_late
            if params.two_tier_enabled
            else params.spreading_target_soc
        )
        gate = eval_gate(
            "7c.spreading_cap",
            term("spread_on", _spread_on, op=is_true),
            term("soc", state.soc, op=lt, expected=BATTERY_FULL_SOC_CEILING),
            term("soc_below_target", state.soc, op=lt, expected=_cap_upper_soc),
        )
        trace.record(gate)
        if gate.result:
            _charge_end_h = seasonal_charge_end_hour(now, params)
            _hour_now = now.hour + now.minute / 60
            _cap_end_h = (
                params.late_charge_end_h
                if params.two_tier_enabled and _hour_now >= _charge_end_h
                else _charge_end_h
            )
            _remaining_hours = _cap_end_h - _hour_now
            if _remaining_hours > 0:
                _remaining_kwh = (
                    (_cap_upper_soc - state.soc) / 100.0
                    * params.battery_capacity_kwh
                )
                _smooth_rate_w = _remaining_kwh * 1000.0 / _remaining_hours
                # Cap nicht unter min_charge_power drücken – sonst Anlauf-
                # Probleme. Auf max_charge_power clampen für Konsistenz.
                _smooth_rate_w = max(
                    params.min_charge_power,
                    min(params.max_charge_power, _smooth_rate_w),
                )
                # Modifier, not a phase winner: append without touching winning_gate.
                smooth_gate = eval_gate(
                    "7c.spreading_cap.smoothing",
                    term("smooth_rate_w", _smooth_rate_w, op=lt, expected=charge_power),
                )
                if smooth_gate.result:
                    trace.gates.append(smooth_gate)
                    smoothing_note = (
                        f", Glättung {_smooth_rate_w:.0f}W "
                        f"({_remaining_kwh:.1f}kWh/{_remaining_hours:.1f}h)"
                    )
                    charge_power = _smooth_rate_w
        # 7d. Nach Erreichen von charge_end_h und solange Ziel-SoC nicht erreicht:
        # Maestro entfernt das harte Power-Cap und gibt der E3DC-Hardware
        # max_charge_power frei. Andernfalls cappt _apply_house_ceiling auf
        # die EWMA-geglättete PV-Surplus-Differenz und bleibt deutlich unter
        # dem realen Surplus → unnötige Einspeisung obwohl Akku noch Platz hat.
        _charge_end_h_late = seasonal_charge_end_hour(now, params)
        _hour_now_late = now.hour + now.minute / 60
        gate = eval_gate(
            "7d.post_charge_end",
            term("hour_now", _hour_now_late, op=ge, expected=_charge_end_h_late),
            term("soc", state.soc, op=lt, expected=target),
            term("pv_power", state.pv_power, op=gt, expected=0),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_CORRIDOR,
                reason=(
                    f"Ladekorridor (nach Ladeende-Stunde {_charge_end_h_late:.1f}h): "
                    f"SoC {state.soc:.0f}% < Ziel {target:.0f}%, "
                    f"Power-Cap entfernt → E3DC nutzt PV-Surplus selbst"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=params.max_charge_power,
                target_soc=target,
                target_charge_power=params.max_charge_power,
                trace=trace,
            )
        effective_charge = _apply_house_ceiling(
            charge_power, state, params, PHASE_CORRIDOR, current_price,
            tariff_class=tariff_class, trace=trace,
        )
        # 7e. Post-ceiling corridor pause: if the house-ceiling reduced effective
        # charge below lower_corridor, don't send a tiny limit to the E3DC —
        # block charging (charge_power_limit=0.0) so the inverter does NOT
        # fall back to its internal default (which may charge at full PV surplus).
        #
        # Rationale: In the field we observed situations where the computed
        # "usable surplus" is temporarily underestimated (sensor glitches /
        # aggregation artefacts). If we "free the limits" in that moment, E3DC
        # may immediately charge at full power, defeating the corridor/spreading
        # strategy and causing the exact "why is it charging full power?" issue.
        #
        # This check is intentionally placed
        # AFTER _apply_house_ceiling so that it catches the case where
        # charge_power itself was above lower_corridor (no pause in 7b) but the
        # available surplus is too small to justify a cap at all.
        gate = eval_gate(
            "7e.post_ceiling_pause",
            term(
                "lower_corridor_pause_enabled", params.lower_corridor_pause_enabled,
                op=is_true,
            ),
            term(
                "effective_charge", effective_charge, op=lt,
                expected=params.lower_corridor, setting_key="lower_corridor",
            ),
            term("curtailment_guard_active", curtailment_guard_active, op=is_false),
            term("battery_priority", _battery_priority, op=is_false),
            # gelatchter Schwacher-PV-Tag: keine Korridor-Pause
            term("low_yield", _low_yield, op=is_false),
        )
        trace.record(gate)
        if gate.result:
            return _corridor_pause_decision(
                f"Korridor-Pause (nach Surplus-Cap): nutzbarer Überschuss "
                f"{effective_charge:.0f} W < unterer Korridor "
                f"{params.lower_corridor:.0f} W",
                block_charge=_spread_on,
                params=params,
                target=target,
                trace=trace,
            )
        trace.record(eval_gate("7.corridor", term("corridor", True, op=is_true)))
        return MaestroDecision(
            phase=PHASE_CORRIDOR,
            reason=(
                f"Ladekorridor: SoC {state.soc:.0f}% → Ziel {target:.0f}%, "
                + (
                    f"Ladelimit {effective_charge:.0f}W{smoothing_note}"
                    if effective_charge > 0
                    else f"kein Ladelimit (alle Limits frei){smoothing_note}"
                )
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=effective_charge if effective_charge > 0 else None,
            target_soc=target,
            target_charge_power=effective_charge,
            trace=trace,
        )

    # ── 8. Spreading: limit charge rate to spread remaining capacity to charge-end ──
    # Phase 4 Two-Tier: use charge_target_late as upper goal when in late window
    _spread_upper_soc = (
        params.charge_target_late
        if params.two_tier_enabled
        else params.spreading_target_soc
    )
    # Akku-voll-Schutz: oberhalb der Sättigungsschwelle gibt es nichts mehr zu
    # verteilen – jegliche zusätzliche Ladeleistung wäre wirkungslos.
    # Außerdem: Bei aktivem Abregelschutz hat dieser Vorrang, damit sonst
    # abgeregelte PV-Leistung als Senke in den Akku darf (sonst würde
    # Spreading mit ~1–2 kW limitieren und der Rest würde abgeregelt).
    # Schwacher-PV-Tag: Spreading komplett überspringen, damit der
    # Überschuss direkt in den Akku geht (Akku-Priorität statt Glättung).
    gate = eval_gate(
        "8.spreading.entry",
        term("soc", state.soc, op=lt, expected=BATTERY_FULL_SOC_CEILING),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
        term("spread_on", _spread_on, op=is_true),
        term("soc_below_target", state.soc, op=lt, expected=_spread_upper_soc),
    )
    trace.record(gate)
    if gate.result:
        charge_end_h = seasonal_charge_end_hour(now, params)
        hour_now = now.hour + now.minute / 60
        # Determine the end of the spreading window
        _spread_end_h = (
            params.late_charge_end_h
            if params.two_tier_enabled and hour_now >= charge_end_h
            else charge_end_h
        )
        # Hinweis: Früher gab es hier ein PV-Forecast-Gate, das Spreading
        # an sonnigen Tagen komplett übersprungen hat (return PV_DELAY mit
        # charge_power_limit=None → clear_power_limits → Akku lädt mit
        # voller PV-Überschussleistung). Das widerspricht aber dem Ziel
        # von Spreading („Akku gleichmäßig bis charge_end füllen, damit
        # PV-Überschuss tagsüber ins Netz gehen kann"). Die Spreading-Rate
        # selbst (remaining_kwh / remaining_hours) limitiert die Ladung
        # bereits sanft – ein zusätzliches Skip ist nicht nötig.
        gate = eval_gate(
            "8.spreading.window",
            term("hour_now", hour_now, op=lt, expected=_spread_end_h),
        )
        trace.record(gate)
        if gate.result:
            remaining_hours = _spread_end_h - hour_now
            remaining_soc = _spread_upper_soc - state.soc
            remaining_kwh = remaining_soc / 100.0 * params.battery_capacity_kwh
            if remaining_hours > 0:
                spreading_rate_w = remaining_kwh * 1000.0 / remaining_hours
                spreading_rate_w = max(
                    params.min_charge_power,
                    min(params.max_charge_power, spreading_rate_w),
                )
                # House-ceiling: don't draw from grid unless bypass condition
                spreading_rate_w = _apply_house_ceiling(
                    spreading_rate_w, state, params, PHASE_SPREADING, current_price,
                    tariff_class=tariff_class, trace=trace,
                )
                gate = eval_gate(
                    "8.spreading.pause",
                    term(
                        "spreading_rate_w", spreading_rate_w, op=lt,
                        expected=params.min_charge_power,
                        setting_key="min_charge_power",
                    ),
                )
                trace.record(gate)
                if gate.result:
                    # charge_power_limit=0.0 statt None: blockiert Ladung,
                    # Entladung bleibt frei (Haus darf aus Akku ziehen).
                    return MaestroDecision(
                        phase=PHASE_IDLE,
                        reason=(
                            f"Spreading-Pause: PV-Überschuss "
                            f"{max(0.0, state.pv_power - state.house_power):.0f}\u202fW "
                            f"< Min-Ladeleistung {params.min_charge_power:.0f}\u202fW"
                        ),
                        power_mode=POWER_MODE_NORMAL,
                        charge_power_limit=0.0,
                        target_soc=target,
                        trace=trace,
                    )
                trace.record(eval_gate(
                    "8.spreading",
                    term(
                        "spreading_rate_w", spreading_rate_w, op=not_lt,
                        expected=params.min_charge_power,
                        setting_key="min_charge_power",
                    ),
                ))
                return MaestroDecision(
                    phase=PHASE_SPREADING,
                    reason=(
                        f"Ladeverteilung: {remaining_kwh:.1f}\u202fkWh in "
                        f"{remaining_hours:.1f}\u202fh \u2192 {spreading_rate_w:.0f}\u202fW "
                        f"(SoC {state.soc:.0f}\u202f% \u2192 {_spread_upper_soc:.0f}\u202f% "
                        f"bis {_spread_end_h:.1f}\u202fUhr)"
                    ),
                    power_mode=POWER_MODE_NORMAL,
                    charge_power_limit=spreading_rate_w,
                    target_soc=target,
                    target_charge_power=spreading_rate_w,
                    trace=trace,
                )

    # ── 8b. Spreading-Ziel erreicht: Ladung aktiv blockieren ────────────────
    # Wenn der SoC das Spreading-Ziel überschritten hat (z.B. User reduziert
    # spreading_target_soc von 100 % auf 90 %, aktueller SoC 95 %), würde
    # die Engine sonst auf Section 10 IDLE fallen → clear_power_limits →
    # Wechselrichter lädt mit vollem PV-Überschuss bis 100 %. Stattdessen
    # setzen wir hier ein hartes Mini-Limit, damit Überschuss ins Netz fließt.
    gate = eval_gate(
        "8b.spreading_target_reached",
        term("spread_on", _spread_on, op=is_true),
        term("soc", state.soc, op=ge, expected=_spread_upper_soc),
        term("soc_below_full", state.soc, op=lt, expected=BATTERY_FULL_SOC_CEILING),
        term("curtailment_guard_active", curtailment_guard_active, op=is_false),
    )
    trace.record(gate)
    if gate.result:
        return MaestroDecision(
            phase=PHASE_IDLE,
            reason=(
                f"Spreading-Ziel erreicht: SoC {state.soc:.0f}\u202f% \u2265 "
                f"{_spread_upper_soc:.0f}\u202f% \u2013 Ladung blockiert, "
                "\u00dcberschuss \u2192 Netz"
            ),
            power_mode=POWER_MODE_NORMAL,
            charge_power_limit=1,  # 1 W = effektiv keine Ladung
            target_soc=target,
            trace=trace,
        )

    # ── 9. Curtailment Guard (idle would win – curtailment may still be active) ──
    gate = eval_gate(
        "9.curtailment.entry",
        term("curtailment_guard_enabled", params.curtailment_guard_enabled, op=is_true),
        term("curtailment_guard_active", curtailment_guard_active, op=is_true),
    )
    trace.record(gate)
    if gate.result:
        # Akku-voll-Schutz: gleicher Grund wie in Feed-in-Limit. Wenn der Akku
        # gesättigt ist, kann ein Ladebefehl die Abregelung nicht verhindern;
        # wir lassen den Wechselrichter regulär abregeln.
        gate = eval_gate(
            "9.curtailment.battery_full",
            term("soc", state.soc, op=ge, expected=BATTERY_FULL_SOC_CEILING),
        )
        trace.record(gate)
        if gate.result:
            return MaestroDecision(
                phase=PHASE_IDLE,
                reason=(
                    f"Abregelschutz unterdrückt: SoC {state.soc:.0f}% ≥ "
                    f"{BATTERY_FULL_SOC_CEILING:.0f}% – Akku voll, keine Ladeanforderung"
                ),
                power_mode=POWER_MODE_NORMAL,
                charge_power_limit=None,
                target_soc=target,
                trace=trace,
            )
        floor_w = _curtailment_floor_w(state, params)
        gate = eval_gate(
            "9.curtailment",
            term("curtailment_floor_w", floor_w, op=gt, expected=0),
        )
        trace.record(gate)
        if gate.result:
            guard_power = min(floor_w, params.max_charge_power)
            return MaestroDecision(
                phase=PHASE_CURTAILMENT_GUARD,
                reason=(
                    f"Abregelschutz: PV {state.pv_power:.0f}W, "
                    f"Haus {state.house_power:.0f}W, "
                    f"Limit {_feed_in_limit_w(params):.0f}W → "
                    f"Mindest-Ladeleistung {guard_power:.0f}W"
                ),
                power_mode=POWER_MODE_CHARGE,
                charge_power_limit=guard_power,
                target_soc=target,
                target_charge_power=guard_power,
                trace=trace,
            )

    # ── 10. Idle ─────────────────────────────────────────────────────────────
    # SoC am oder über dem Ziel und keine andere Phase aktiv: Ladung hart
    # blockieren (sonst würde clear_power_limits den Eigenverbrauchs-Default
    # auslösen → Akku füllt sich mit vollem PV-Überschuss bis 100 %).
    # power_mode=NORMAL mit charge_power_limit=1 W deckelt nur das Laden;
    # Entladen bleibt vollständig erlaubt, damit plötzliche Lastspitzen
    # weiterhin aus dem Akku gedeckt werden statt Netzbezug zu erzeugen.
    # Nur Section 9 (Abregelschutz) darf vorher noch laden, falls die
    # Einspeisegrenze überschritten würde – und dann auch nur den Überschuss.
    gate = eval_gate("10.idle", term("idle", True, op=is_true))
    trace.record(gate)
    return MaestroDecision(
        phase=PHASE_IDLE,
        reason=(
            f"SoC {state.soc:.0f}% ≥ Ziel {target:.0f}%, kein Handlungsbedarf "
            "(Ladung blockiert, Entladen frei)"
        ),
        power_mode=POWER_MODE_NORMAL,
        charge_power_limit=1,  # 1 W = effektiv keine Ladung, Entladen unberührt
        target_soc=target,
        trace=trace,
    )


# ──────────────────────────────────────────────────────────────────────────────
# Wallbox surplus calculation
# ──────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class WallboxTarget:
    """Soll der Wallbox-Regelung: Strom, Aus-Befehl, Netzbezug und Begründung."""

    current: float | None
    turn_off: bool
    from_grid: bool
    reason: str


def _de_num(value: float, digits: int = 1) -> str:
    """Zahl mit deutschem Komma, ohne überflüssige Nachkommastellen."""
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _phase_text(params: MaestroParams) -> str:
    n = int(params.wallbox_phases)
    return f"{n} Phase" if n == 1 else f"{n} Phasen"


def wallbox_target(
    state: MaestroState,
    params: MaestroParams,
    *,
    current_price: float | None = None,
) -> WallboxTarget:
    """Soll-Ladestrom je Modus (siehe ``WALLBOX_MODES``) mit deutscher Begründung.

    ``current_price`` in EUR/kWh; ohne ihn gilt ``state.wallbox_price``.
    ``current=None, turn_off=False`` heißt: Maestro fasst die Wallbox nicht an.
    """
    if current_price is None:
        current_price = state.wallbox_price
    mode = wallbox_mode_of(params)
    if not params.wallbox_enabled or mode == WALLBOX_MODE_OFF:
        return WallboxTarget(None, False, False, "Aus: Maestro steuert die Wallbox nicht")

    phases_s = _phase_text(params)
    max_a = float(params.wallbox_max_current)
    max_txt = f"{max_a:.0f} A × {phases_s}"
    if mode == WALLBOX_MODE_NOW:
        return WallboxTarget(max_a, False, True, f"Sofort: {max_txt}")

    prefix = "Solar + Netz" if mode == WALLBOX_MODE_SOLAR_GRID else "Solar"
    limit = params.wallbox_max_price
    grid_note = ""
    if mode == WALLBOX_MODE_SOLAR_GRID:
        if wallbox_grid_cheap(params, current_price):
            return WallboxTarget(
                max_a, False, True,
                f"{prefix}: Preis {_de_num(current_price * 100)} ct unter Grenze "
                f"{_de_num(limit * 100)} ct, {max_txt}",
            )
        if limit is None:
            grid_note = ", keine Preisgrenze gesetzt"
        elif current_price is None:
            grid_note = ", kein Strompreis verfügbar"
        else:
            grid_note = (
                f", Preis {_de_num(current_price * 100)} ct über Grenze "
                f"{_de_num(limit * 100)} ct"
            )

    surplus = state.pv_power - state.house_power - max(state.battery_power, 0)
    desired = surplus / (230.0 * float(params.wallbox_phases))
    desired = max(params.wallbox_min_current, min(params.wallbox_max_current, desired))
    start_w = wallbox_start_surplus_w(params)
    if surplus < start_w:
        return WallboxTarget(
            None, True, False,
            f"{prefix}: Überschuss {_de_num(surplus / 1000)} kW unter Start "
            f"{_de_num(start_w / 1000)} kW ({phases_s}){grid_note}",
        )
    return WallboxTarget(
        desired, False, False,
        f"{prefix}: Überschuss {_de_num(surplus / 1000)} kW, "
        f"{int(desired)} A × {phases_s}{grid_note}",
    )


def wallbox_desired_current(
    state: MaestroState,
    params: MaestroParams,
    current_wallbox_current: float = 0,
    *,
    current_price: float | None = None,
) -> tuple[float | None, bool]:
    """Return (desired_current_A, turn_off); Dünner Wrapper um :func:`wallbox_target`."""
    t = wallbox_target(state, params, current_price=current_price)
    return t.current, t.turn_off


# ──────────────────────────────────────────────────────────────────────────────
# Heat pump decision
# ──────────────────────────────────────────────────────────────────────────────

def hp_surplus_w(state: MaestroState, params: MaestroParams) -> float:
    """PV-Überschuss für die Wärmepumpe (W) ohne Wallbox; optional ohne Akkuladung."""
    surplus = state.pv_power - state.house_power - max(state.wallbox_power, 0)
    if params.hp_subtract_battery:
        surplus -= max(state.battery_power, 0)
    return surplus


def hp_in_window(params: MaestroParams, now: datetime) -> bool:
    """True inside the HP time window; windows may cross midnight."""
    start = time.fromisoformat(params.hp_time_start)
    end = time.fromisoformat(params.hp_time_end)
    t = now.time()
    if start <= end:
        return start <= t <= end
    return t >= start or t <= end


def hp_action_explanation(
    turn_on: bool,
    state: MaestroState,
    params: MaestroParams,
    current_price: float | None,
    now: datetime,
    surplus_for_minutes: float = 0.0,
    shadow: bool = False,
) -> str:
    """German one-liner explaining why the heat pump was switched."""
    surplus = hp_surplus_w(state, params)
    bat = "an" if params.hp_subtract_battery else "aus"
    price_s = f"{current_price:.3f}" if current_price is not None else "–"
    cheap = current_price is not None and current_price <= params.hp_max_price
    stamp = now.strftime("%H:%M") + (" Schattenmodus:" if shadow else "")
    if turn_on:
        reasons: list[str] = []
        if surplus >= params.hp_min_surplus:
            reasons.append(
                f"Überschuss {surplus:.0f} W ≥ {params.hp_min_surplus:.0f} W "
                f"seit {surplus_for_minutes:.0f} min"
            )
        if cheap:
            reasons.append(f"Preis {price_s} €/kWh ≤ {params.hp_max_price:.3f}")
        why = " und ".join(reasons) or f"Überschuss {surplus:.0f} W"
        verb = "würde einschalten" if shadow else "eingeschaltet"
        return f"{stamp} Wärmepumpe {verb}: {why} (Akku-Abzug {bat})."
    if not hp_in_window(params, now):
        why = f"außerhalb des Zeitfensters {params.hp_time_start}–{params.hp_time_end}"
    else:
        why = (
            f"Überschuss {surplus:.0f} W unter Aus-Schwelle "
            f"{params.hp_off_surplus:.0f} W, Preis {price_s} €/kWh"
        )
    verb = "würde ausschalten" if shadow else "ausgeschaltet"
    return f"{stamp} Wärmepumpe {verb}: {why} (Akku-Abzug {bat})."


def hp_desired_state(
    state: MaestroState,
    params: MaestroParams,
    now: datetime,
    current_price: float | None,
    hp_running: bool,
    hp_last_change_minutes: float,
    surplus_for_minutes: float = math.inf,
) -> bool | None:
    """Return True/False to switch HP, or None for no change.

    Switch-on needs the surplus to hold ``hp_surplus_delay_minutes``; a running
    HP stays on down to ``hp_off_surplus`` because its own load is in the
    house power.
    """
    if not params.hp_enabled:
        return None

    in_window = hp_in_window(params, now)
    surplus = hp_surplus_w(state, params)
    cheap = current_price is not None and current_price <= params.hp_max_price

    if not hp_running:
        surplus_on = (
            surplus >= params.hp_min_surplus
            and surplus_for_minutes >= params.hp_surplus_delay_minutes
        )
        if in_window and (surplus_on or cheap):
            if hp_last_change_minutes >= params.hp_min_pause_minutes:
                return True
        return None

    keep = in_window and (surplus >= params.hp_off_surplus or cheap)
    if not keep and hp_last_change_minutes >= params.hp_min_run_minutes:
        return False
    return None

    now_time = now.time()
    start = time.fromisoformat(params.hp_time_start)
    end = time.fromisoformat(params.hp_time_end)
    in_window = start <= now_time <= end

    surplus = hp_surplus_w(state, params)
    cheap = current_price is not None and current_price <= params.hp_max_price
    want_on = in_window and (surplus >= params.hp_min_surplus or cheap)

    if want_on and not hp_running:
        if hp_last_change_minutes >= params.hp_min_pause_minutes:
            return True
    elif not want_on and hp_running:
        if hp_last_change_minutes >= params.hp_min_run_minutes:
            return False
    return None
