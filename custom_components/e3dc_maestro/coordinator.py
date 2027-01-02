"""DataUpdateCoordinator for E3DC Maestro.

Polls configured sensor entities, runs the rule engine, and calls
e3dc_rscp services when the decision changes (debounced).
Handles Watchdog / Failsafe / Master-Switch off transitions.
"""
from __future__ import annotations

import asyncio
import dataclasses
import logging
from collections import deque
from datetime import date, datetime, timedelta
from collections.abc import Mapping
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .battery_sizing import SizingAnalysisResult
from .capacity_estimate import CapacityEstimator, capacity_mismatch
from .const import (
    CONF_BATTERY_CHARGED_TODAY_SENSOR,
    CONF_BATTERY_DISCHARGED_TODAY_SENSOR,
    CONF_CURTAILMENT_ACTIVATION_W,
    CONF_CURTAILMENT_RELEASE_W,
    CONF_DYNAMIC_TARIFF_ENABLED,
    CONF_HOUSE_POWER_SENSOR,
    CONF_PRICE_SENSOR,
    CONF_PV_POWER_SENSOR,
    CONF_PV_BIAS_CORRECTION_ENABLED,
    CONF_PV_SNOW_SINCE,
    CONF_OUTAGE_NOTIFY_TARGETS,
    CONF_WALLBOX_INCLUDED_IN_HOUSE,
    CONF_WALLBOX_MODE,
    CONF_WALLBOX_MODE_RESET,
    CONF_WALLBOX_MAX_PRICE,
    CONF_WALLBOX_ENABLED,
    CONF_WALLBOX_PLUG_ENTITY,
    CONF_WALLBOX_POWER_SENSOR,
    DEFAULT_WALLBOX_MODE_RESET,
    CONF_REGELUNG_AKTIV,
    CONF_REGELUNG_PAUSE_UNTIL,
    CONF_UPDATE_INTERVAL,
    PAUSE_HOURS,
    DEFAULT_CURTAILMENT_ACTIVATION_W,
    DEFAULT_CURTAILMENT_RELEASE_W,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    EWMA_JUMP_THRESHOLD_W,
    EWMA_TAU_S,
    WALLBOX_POWER_FREEZE_SECONDS,
    wallbox_energy_sensor_id,
    PHASE_CURTAILMENT_GUARD,
    PHASE_FEED_IN_LIMIT,
    PHASE_IDLE,
    PHASE_OFF,
    PHASE_RESERVE_PROTECTION,
    POWER_MODE_CHARGE,
    STAT_BATTERY_THROUGHPUT_TODAY,
    STAT_BATTERY_WEAR_TODAY_EUR,
    STAT_CHARGED_TODAY,
    STAT_COST_TODAY_EUR,
    STAT_COST_TODAY_SIM_EUR,
    STAT_CURTAILMENT_AVOIDED,
    STAT_DISCHARGED_TODAY,
    STAT_FEED_IN_AVOIDED,
    STAT_FEED_IN_INTERVENTIONS,
    STAT_FEED_IN_REVENUE_TODAY_EUR,
    STAT_GRID_DRAW_TODAY,
    STAT_GRID_FEED_IN_TODAY,
    STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY,
    STAT_GRID_TO_BATTERY_TODAY,
    STAT_HOUSE_CONSUMPTION_TODAY,
    STAT_PV_ADDITIONAL_INTEGRATED,
    STAT_PV_ADDITIONAL_TODAY,
    STAT_PV_PRODUCTION_TODAY,
    STAT_PV_SAVED,
    STAT_PV_SAVINGS_TODAY_EUR,
    STAT_PV_SAVINGS_TODAY_SIM_EUR,
    STAT_PV_SELF_CONSUMPTION_TODAY,
    STAT_WALLBOX_ENERGY_TODAY,
)
from .cost_accounting import buy_prices_for_stats
from .energy_day_guard import (
    PV_NATIVE_RESET_EPS_KWH,
    PV_NATIVE_RESET_GRACE,
    clamp_wallbox_today_kwh,
    pv_main_has_reset,
)
from .grid_charge_justify import JUSTIFIED_GRID_CHARGE_PHASES
from .consumption_stats import ConsumptionStats
from .soh_forecast import SohForecastResult, SohForecastService
from .control_engine import (
    MaestroDecision,
    MaestroParams,
    MaestroState,
    active_tariff_slot as _active_tariff_slot,
    dampened_soc,
    decide,
    forward_looking_charge_target as _forward_looking_charge_target,
    manual_reserve_soc,
    reserve_band,
    seasonal_effective_reserve_soc,
    storm_reserve_soc,
    wallbox_mode_of,
    wallbox_waiting_state,
    WALLBOX_MODE_NOW,
    WALLBOX_MODE_SOLAR,
    WALLBOX_MODES,
    tariff_schedule_from_params as _tariff_schedule_from_params,
)
from .coordinator_act import CoordinatorActMixin, parse_plug_state
from .coordinator_diagnostics import CoordinatorDiagnosticsMixin
from .coordinator_forecast import CoordinatorForecastMixin
from .coordinator_helpers import (
    E3DC_RSCP_POWER_MODE_MAP,
    POWER_DEBOUNCE_W,
    _action_history_changed,
    _apply_gentle_charge,
    _build_power_mode_data,
    _soc_jump_unconfirmed,
    _FULL_POWER_PHASES,
    _effective_discharge_limit_w,
    energy_interval_hours as _energy_interval_hours,
    _ewma_update,
    _limits_changed_vs_sent_values,
    _params_from_options,
    _open_cap_ramp_reference_w,
    _ramp_bypass_due_to_resync,
    _ramp_bypass_for_phase,
    _run_optimizer_sync,
    _tariff_schedule_from_stored,
)
from .coordinator_price_plan import CoordinatorPricePlanMixin
from .coordinator_sensors import CoordinatorSensorsMixin
from .coordinator_pv_bias import CoordinatorPvBiasMixin
from .coordinator_service_case import CoordinatorServiceCaseMixin
from .coordinator_sizing import CoordinatorSizingMixin
from .coordinator_audit import CoordinatorAuditMixin
from .coordinator_battery_health import CoordinatorBatteryHealthMixin
from .coordinator_decision_log import CoordinatorDecisionLogMixin
from .coordinator_monthly_report import CoordinatorMonthlyReportMixin
from .coordinator_tariff_replay import CoordinatorTariffReplayMixin
from .coordinator_wallbox_info import CoordinatorWallboxInfoMixin
from .forecast import ForecastResult
from .grid_charge_need import horizon_price_fn as _horizon_price_fn
from .grid_charge_strategy import strategy_updates
from .grid_outage import (
    async_send_outage_push,
    clean_notify_targets,
    emergency_power_active,
    outage_loads_blocked,
    outage_since,
)
from .price_plan_runner import profile_w_at
from .pv_snow import (
    SNOW_END_MELTED,
    snow_clear_since,
    snow_end_reason,
    snow_since,
)

# Re-exports for tests and external imports (public API stability).
__all__ = [
    "E3DCMaestroCoordinator",
    "E3DC_RSCP_POWER_MODE_MAP",
    "POWER_DEBOUNCE_W",
    "_action_history_changed",
    "_apply_gentle_charge",
    "_build_power_mode_data",
    "_effective_discharge_limit_w",
    "_limits_changed_vs_sent_values",
    "_params_from_options",
    "_open_cap_ramp_reference_w",
    "_ramp_bypass_due_to_resync",
    "_ramp_bypass_for_phase",
    "_run_optimizer_sync",
    "_tariff_schedule_from_stored",
    "_ewma_update",
]

_LOGGER = logging.getLogger(__name__)


def _optional_float(value: Any) -> float | None:
    """Parse a stored numeric value; return None when missing or invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def regelung_aktiv_from_options(options: Mapping[str, Any]) -> bool:
    """Last master-switch position. Missing means on, so existing installs stay on."""
    if CONF_REGELUNG_AKTIV not in options:
        return True
    return bool(options[CONF_REGELUNG_AKTIV])


def pause_until_from_options(options: Mapping[str, Any]) -> float | None:
    """Unix time when a temporary off period ends. Missing means permanent."""
    raw = options.get(CONF_REGELUNG_PAUSE_UNTIL)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


class E3DCMaestroCoordinator(
    CoordinatorActMixin,
    CoordinatorForecastMixin,
    CoordinatorPricePlanMixin,
    CoordinatorSizingMixin,
    CoordinatorTariffReplayMixin,
    CoordinatorMonthlyReportMixin,
    CoordinatorAuditMixin,
    CoordinatorDecisionLogMixin,
    CoordinatorBatteryHealthMixin,
    CoordinatorServiceCaseMixin,
    CoordinatorSensorsMixin,
    CoordinatorDiagnosticsMixin,
    CoordinatorPvBiasMixin,
    CoordinatorWallboxInfoMixin,
    DataUpdateCoordinator[dict[str, Any]],
):
    """Central coordinator: poll → decide → act."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        opts = entry.options
        interval = int(opts.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
        )
        self.entry = entry
        self._params = _params_from_options(opts)
        # Always use HA's configured location for astro calculations.
        # Some installations deliver the coordinates as strings.
        self._params.astro_latitude = float(hass.config.latitude)
        self._params.astro_longitude = float(hass.config.longitude)

        # Runtime state. The master switch is stored in options so a restart
        # keeps the last position instead of turning control back on.
        self.regelung_aktiv: bool = regelung_aktiv_from_options(opts)
        self.regelung_pause_until: float | None = (
            None if self.regelung_aktiv else pause_until_from_options(opts)
        )
        self.force_discharge: bool = False
        self.discharge_lock: bool = False
        self.last_decision: MaestroDecision | None = None
        self.last_phase: str = PHASE_OFF
        self.last_action_info: dict[str, Any] = {}
        # Ringpuffer der letzten Phasen-/Grund-Wechsel für den Dashboard-Ticker.
        # Neue Einträge nur bei geändertem (phase, reason) – nicht bei jedem Tick
        # mit identischem Ergebnis (coordinator_act._async_act).
        self._action_history: deque[dict[str, Any]] = deque(maxlen=40)

        # Statistics (reset at midnight, persisted across restarts)
        self.stats: dict[str, float] = {
            STAT_CHARGED_TODAY: 0.0,
            STAT_DISCHARGED_TODAY: 0.0,
            STAT_FEED_IN_INTERVENTIONS: 0,
            STAT_CURTAILMENT_AVOIDED: 0.0,
            STAT_FEED_IN_AVOIDED: 0.0,
            STAT_PV_SAVED: 0.0,
            STAT_GRID_DRAW_TODAY: 0.0,
            STAT_GRID_FEED_IN_TODAY: 0.0,
            STAT_PV_PRODUCTION_TODAY: 0.0,
            STAT_PV_ADDITIONAL_TODAY: 0.0,
            STAT_PV_ADDITIONAL_INTEGRATED: 0.0,
            STAT_HOUSE_CONSUMPTION_TODAY: 0.0,
            STAT_GRID_TO_BATTERY_TODAY: 0.0,
            STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY: 0.0,
            STAT_BATTERY_THROUGHPUT_TODAY: 0.0,
            STAT_COST_TODAY_EUR: 0.0,
            STAT_COST_TODAY_SIM_EUR: 0.0,
            STAT_FEED_IN_REVENUE_TODAY_EUR: 0.0,
            STAT_PV_SELF_CONSUMPTION_TODAY: 0.0,
            STAT_PV_SAVINGS_TODAY_EUR: 0.0,
            STAT_PV_SAVINGS_TODAY_SIM_EUR: 0.0,
            STAT_BATTERY_WEAR_TODAY_EUR: 0.0,
            STAT_WALLBOX_ENERGY_TODAY: 0.0,
        }
        # True while € counters bill at the fixed price and a dynamic sim is tracked.
        self.cost_simulation_active: bool = False
        self._last_stats_date: str | None = None
        # Per-entity midnight bases for additional lifetime energy totals.
        self._additional_bases: dict[str, float] = {}
        # Last good per-producer day delta while a lifetime total is unavailable.
        self._additional_last_delta: dict[str, float] = {}
        # Main PV day-counter end-of-day value; used to hold PV-today at 0 after
        # midnight until the native meter resets (avoids LTS double-count).
        self._pv_main_last_kwh: float | None = None
        self._pv_main_end_kwh: float | None = None
        self._pv_hold_deadline: datetime | None = None
        # Persistence: store stats in HA's .storage so a restart preserves
        # daily counters until the next midnight reset.
        self._stats_store: Store = Store(
            hass, version=1, key=f"{DOMAIN}_stats_{entry.entry_id}"
        )
        self._stats_dirty: bool = False
        self._init_pv_bias(hass, entry.entry_id)
        # Nutzbare Akkukapazität aus SoC-Hüben; Proben überleben Neustarts im Stats-Store.
        self._capacity = CapacityEstimator()

        # Failsafe / watchdog
        self._consecutive_failures: int = 0
        self._watchdog_notified: bool = False
        # Separate RSCP service-failure counter (sensor reads stay independent)
        self._consecutive_rscp_failures: int = 0
        self._rscp_watchdog_notified: bool = False
        # Netzausfall (E3DC meldet Notstrom): bestätigter Zustand + Zähler gegen Flackern
        self.grid_outage_active: bool = False
        self._grid_outage_flips: int = 0
        # Ungefilterte Lesung: die Regelung gibt sofort frei, nicht erst nach zwei Takten.
        self._emergency_power_reading: bool = False
        self._grid_outage_since: datetime | None = None
        # Schnee: seit wann die gemessene PV zur Prognose passt (automatisches Ende)
        self._pv_snow_clear_since: datetime | None = None
        self.storm_warning_info = None
        # False after a failed act → force resend next tick even if decision identical
        self._last_rscp_act_ok: bool = True

        # Shutdown / background-task tracking
        self._shutting_down: bool = False
        self._background_tasks: set[asyncio.Task[Any]] = set()
        # Latest pending actuation payload (last-write-wins coalescing).
        self._pending_act: tuple[Any, Any, dict, float | None] | None = None
        self._act_lock: asyncio.Lock = asyncio.Lock()
        self._act_task: asyncio.Task[Any] | None = None

        # Energy integration: actual elapsed time between ticks
        self._last_energy_tick: datetime | None = None

        # Forecast cache (input fingerprint → skip redundant 96-step sims)
        self._forecast_fingerprint: tuple[Any, ...] | None = None
        self._forecast_lock: asyncio.Lock = asyncio.Lock()
        self._forecast_generation: int = 0
        self._forecast_pv_source: str | None = None
        self._auto_run_failed: bool = False

        # Manual charge rate-limit
        self._last_manual_charge: datetime | None = None

        # Last decide() kwargs (what-if / Warum reuse exact tick inputs).
        self._last_decide_kwargs: dict[str, Any] | None = None
        self._last_current_price: float | None = None

        # Heat pump tracking
        self._hp_running: bool = False
        self._hp_last_change: datetime = dt_util.utcnow()
        self._hp_last_explanation: str | None = None
        # Verlauf der letzten WP-Ereignisse (neueste zuerst), unabhängig vom
        # kurzen Debug-Log, damit man später nachsehen kann, warum geschaltet wurde.
        self._hp_history: deque[dict[str, str]] = deque(maxlen=20)
        self._hp_surplus_since: datetime | None = None
        self._hp_no_target_warned: bool = False

        # Debug log ring buffer (last 200 lines)
        self.debug_log: deque[str] = deque(maxlen=200)
        self.debug_enabled: bool = False

        # Wallbox current tracking for debounce
        self._last_wallbox_current: float | None = None
        # E3DC-Wallbox aus dem e3dc_rscp-Registry (Gerät, Lade-Toggle, Abbruch-Status)
        self._e3dc_wallbox: dict[str, str] | None = None
        self._wallbox_toggled_at: datetime | None = None
        self._wallbox_retry_after: datetime | None = None
        self._wallbox_below_since: datetime | None = None
        self._max_discharge_power_w: float | None = None
        # Panel: Steckerstatus und letzte Wallbox-Ereignisse (neueste zuerst)
        self._wallbox_plugged: bool | None = None
        self._wallbox_history: deque[dict[str, Any]] = deque(maxlen=30)
        # Wallbox-Vorrang: seit wann zieht ein angestecktes Auto trotz Überschuss nichts
        self._wallbox_idle_since: datetime | None = None
        self._wallbox_phases_latched: int | None = None
        self._wallbox_phases_source: str = "config"
        self._wallbox_phases_entity_effective: str | None = None
        self.current_price: float | None = None
        # Riemann freeze guard: stuck power must not inflate daily kWh.
        self._wallbox_energy_last_power: float | None = None
        self._wallbox_energy_power_changed_at: datetime | None = None

        # A1: SoC hysteresis – dampened SoC for rule engine
        self._stable_soc: float | None = None
        self._stable_soc_hold: float | None = None  # reserve level it was computed with
        self._last_raw_soc: float | None = None

        # A2: Charge-power ramp – last ramped target (internal, not RSCP)
        self._last_applied_charge_power: int = 0
        # Last charge/discharge limits actually sent via e3dc_rscp (for debounce)
        self._last_sent_charge_limit: int | None = None
        self._last_sent_discharge_limit: int | None = None
        self._last_sent_power_mode: str | None = None

        # A3: EWMA-geglättete Leistungswerte (anti-flapping)
        self._ewma_pv: float | None = None
        self._ewma_house: float | None = None
        # Wallbox-Leistung separat geglättet (W); 0 wenn kein Sensor konfiguriert
        self._ewma_wallbox: float | None = None

        # Anti-Pendel-Cooldown: Zeitpunkt des letzten Phasenwechsels
        self._last_phase_changed_at: datetime | None = None

        # E3/Phase 1: Curtailment Guard hysteresis state
        self._curtailment_guard_active: bool = False

        # F1+: Forward-Looking – zuletzt errechnetes dynamisches Ziel (für Sensor)
        self._fwd_looking_target: float | None = None

        # Phase D: Verbrauchsadaptive Reserven. Wallbox vom Profil abziehen,
        # wenn der Hauszähler sie schon enthält (gleiche Semantik wie live).
        house_sensor = opts.get(CONF_HOUSE_POWER_SENSOR)
        wallbox_subtract = (
            opts.get(CONF_WALLBOX_POWER_SENSOR)
            if opts.get(CONF_WALLBOX_INCLUDED_IN_HOUSE)
            else None
        )
        self._consumption_stats: ConsumptionStats | None = (
            ConsumptionStats(hass, house_sensor, wallbox_subtract)
            if house_sensor
            else None
        )

        # F1: PV-Profil für Forecast-Simulator
        pv_sensor = opts.get(CONF_PV_POWER_SENSOR)
        self._pv_stats: ConsumptionStats | None = (
            ConsumptionStats(hass, pv_sensor) if pv_sensor else None
        )
        # Last computed forecast (exposed to sensor entities)
        self.forecast: ForecastResult | None = None
        # F1+: Separate, träge EWMA (10 min) für die Forecast-Anker –
        # entkoppelt von der schnellen Regel-EWMA (_ewma_house/_ewma_pv, 60 s).
        self._forecast_house_ewma: float | None = None
        self._forecast_battery_ewma: float | None = None

        # F3: Auto-Optimierungs-Modus override state
        self._auto_params: MaestroParams | None = None
        self._auto_last_run: datetime | None = None
        self._auto_result = None  # OptimizerResult | None
        # Suppress options-update reload when triggered by entity toggle (not config flow)
        self._skip_reload: bool = False

        # C1: Autonomiezeit – rolling house-power window (~60 min)
        window_size = max(10, int(3600 // max(1, interval)))
        self._house_power_window: deque[float] = deque(maxlen=window_size)

        # Resolved device id for e3dc_rscp service calls
        self._e3dc_device_id: str | None = None

        # PV-Forecast Auto-Detect: cached entity_id after first discovery (avoids
        # repeated full sensor scan and log spam every cycle)
        self._autodetected_pv_sensor: str | None = None
        # Zuletzt gelesener PV-Prognose-Sensor je Tag (0 = heute), für den Support-Dump.
        self._pv_profile_sensor_ids: dict[int, str] = {}
        # Schwacher-PV-Tag: Tagesprognose einmal pro Tag latchen (kein Flip durch
        # Solcast-Updates). Schwelle/Referenz-Params wirken live – siehe
        # ``_is_low_yield_day_active``.
        self._low_yield_latch_date: date | None = None
        self._low_yield_stats_peak_kwh: float | None = None
        self._low_yield_today_kwh: float | None = None

        # Device-reported module SOH → months-to-80 % forecast (≤1×/day)
        self._soh_forecast = SohForecastService(hass)
        self.soh_forecast: SohForecastResult | None = None

        # Battery & PV Sizing Advisor
        self.sizing_analysis: SizingAnalysisResult | None = None
        self.sizing_running: bool = False
        # Hypothetical scenario sliders (updated by number entities)
        self.sizing_hypothetical_kwh: float = 10.0
        self.sizing_hypothetical_pv_kwp: float = 5.0
        # Live-editable cost inputs (override the static option defaults so the
        # user can replay the cost calculation directly from the dashboard
        # without re-running the full sweep).
        from .const import (
            CONF_SIZING_BATTERY_PRICE_EUR_KWH,
            CONF_SIZING_INVERTER_UPGRADE_PRICE_EUR,
            CONF_SIZING_PV_PRICE_EUR_PER_KWP,
            DEFAULT_SIZING_BATTERY_PRICE_EUR_KWH,
            DEFAULT_SIZING_INVERTER_UPGRADE_PRICE_EUR,
            DEFAULT_SIZING_PV_PRICE_EUR_PER_KWP,
        )
        _opts = entry.options or entry.data or {}
        self.sizing_price_battery_kwh: float = float(
            _opts.get(CONF_SIZING_BATTERY_PRICE_EUR_KWH, DEFAULT_SIZING_BATTERY_PRICE_EUR_KWH)
        )
        self.sizing_price_pv_kwp: float = float(
            _opts.get(CONF_SIZING_PV_PRICE_EUR_PER_KWP, DEFAULT_SIZING_PV_PRICE_EUR_PER_KWP)
        )
        self.sizing_price_inverter: float = float(
            _opts.get(CONF_SIZING_INVERTER_UPGRADE_PRICE_EUR, DEFAULT_SIZING_INVERTER_UPGRADE_PRICE_EUR)
        )
        # Zusatzkosten (Montage, Nebenkosten, …) – nicht in Optionen vorhanden,
        # daher Default 0 €.
        self.sizing_price_extra: float = 0.0
        self._sizing_store: Store = Store(
            hass, version=1, key=f"{DOMAIN}_sizing_{entry.entry_id}"
        )
        self._init_tariff_replay(hass, entry.entry_id)
        self._init_monthly_report(hass, entry.entry_id)
        self._init_audit(hass, entry.entry_id)
        self._init_decision_log(hass, entry.entry_id)
        self._init_wallbox_info(hass, entry.entry_id)
        self._init_battery_health(hass, entry.entry_id)
        self._init_service_case()


    async def async_shutdown(self) -> None:
        """Release limits when integration is unloaded."""
        self._shutting_down = True
        for task in list(self._background_tasks):
            task.cancel()
        # Persist stats before shutdown so a restart preserves daily counters
        await self._async_save_stats()
        await self._async_save_monthly_report()
        await self._async_save_decision_log()
        await self._async_save_battery_health()
        await self._async_save_wallbox_session()
        await self._async_release_limits("Integration entladen")


    @property
    def skip_reload(self) -> bool:
        """True while a live entity write updates options (no full reload)."""
        return self._skip_reload


    def set_regelung_aktiv(self, active: bool) -> None:
        """Called by the master switch entity. Off from here stays off."""
        self._apply_regelung(active, None, refresh=True)


    def pause_for(self, hours: int | None) -> None:
        """Turn control off for a fixed slot, or until someone turns it on."""
        if hours is not None and hours not in PAUSE_HOURS:
            raise ValueError(f"unsupported pause: {hours}")
        until = None if hours is None else dt_util.utcnow().timestamp() + hours * 3600
        self._apply_regelung(False, until, refresh=True)


    def resume_pause_if_due(self, now: datetime | None = None) -> None:
        """Turn control back on once the stored end time has passed."""
        until = self.regelung_pause_until
        if self.regelung_aktiv or until is None:
            return
        moment = dt_util.utcnow() if now is None else now
        if moment.timestamp() < until:
            return
        self._apply_regelung(True, None, refresh=False)


    def _apply_regelung(self, active: bool, until: float | None, *, refresh: bool) -> None:
        was_active = self.regelung_aktiv
        self.regelung_aktiv = active
        self.regelung_pause_until = None if active else until
        self._persist_regelung(active, self.regelung_pause_until)
        if was_active and not active:
            self._create_background_task(
                self._async_release_limits("Master-Switch deaktiviert"),
                "e3dc_maestro_release_limits",
            )
        elif not was_active and active:
            self._ewma_pv = None
            self._ewma_house = None
            self._ewma_wallbox = None
            self._forecast_house_ewma = None
            self._forecast_battery_ewma = None
            self._last_phase_changed_at = None
            self.last_decision = None
            if refresh:
                self._create_background_task(
                    self.async_request_refresh(),
                    "e3dc_maestro_refresh",
                )
        self.async_update_listeners()


    def _persist_regelung(self, active: bool, until: float | None) -> None:
        """Store the master switch and its end time without reloading."""
        stored_until = self.entry.options.get(CONF_REGELUNG_PAUSE_UNTIL)
        same_until = stored_until == until or (stored_until is None and until is None)
        if self.entry.options.get(CONF_REGELUNG_AKTIV) is active and same_until:
            return
        new_options = dict(self.entry.options)
        new_options[CONF_REGELUNG_AKTIV] = active
        if until is None:
            new_options.pop(CONF_REGELUNG_PAUSE_UNTIL, None)
        else:
            new_options[CONF_REGELUNG_PAUSE_UNTIL] = until
        self._skip_reload = True
        try:
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        finally:
            self._skip_reload = False


    def set_force_discharge(self, active: bool) -> None:
        """Called by the manual force-discharge switch entity.

        Toggling OFF releases any active discharge limits so the inverter
        returns to normal operation immediately, without waiting for the
        next decide() tick.
        """
        was_active = self.force_discharge
        self.force_discharge = active
        if active and self.discharge_lock:
            self.discharge_lock = False
        if was_active and not active:
            self._create_background_task(
                self._async_release_limits("Manuelle Entladung deaktiviert"),
                "e3dc_maestro_release_limits",
            )
        # Trigger a refresh so the new state is reflected without delay.
        self._create_background_task(
            self.async_request_refresh(),
            "e3dc_maestro_refresh",
        )


    def set_discharge_lock(self, active: bool) -> None:
        """Called by the manual discharge-lock switch entity.

        Keeps NORMAL mode and caps max discharge (0 W = full lock). Mutually
        exclusive with forced discharge. Turning OFF releases the cap.
        """
        was_active = self.discharge_lock
        self.discharge_lock = active
        if active and self.force_discharge:
            self.force_discharge = False
        if was_active and not active:
            self._create_background_task(
                self._async_release_limits("Manuelle Entladesperre deaktiviert"),
                "e3dc_maestro_release_limits",
            )
        self._create_background_task(
            self.async_request_refresh(),
            "e3dc_maestro_refresh",
        )


    def set_fixed_reserve(self, active: bool) -> None:
        """Cockpit switch for a fixed emergency reserve."""
        from .const import CONF_FIXED_RESERVE_ENABLED

        self.update_param(CONF_FIXED_RESERVE_ENABLED, active)
        self._create_background_task(
            self.async_request_refresh(),
            "e3dc_maestro_refresh",
        )

    @property
    def pv_snow_since(self) -> datetime | None:
        return snow_since(self.entry.options)

    def set_pv_snow(self, active: bool) -> None:
        """Schnee auf den Modulen: PV-Prognose 0, bis die Sonne wieder durchkommt."""
        if active == (self.pv_snow_since is not None):
            return
        new_options = dict(self.entry.options)
        if active:
            new_options[CONF_PV_SNOW_SINCE] = dt_util.now().isoformat()
        else:
            new_options.pop(CONF_PV_SNOW_SINCE, None)
        self._pv_snow_clear_since = None
        self._skip_reload = True
        try:
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        finally:
            self._skip_reload = False
        self._log("Schnee auf den Modulen: an" if active else "Schnee auf den Modulen: aus")
        self._forecast_fingerprint = None
        self._create_background_task(
            self.async_request_refresh(),
            "e3dc_maestro_refresh",
        )

    def _check_pv_snow(self, pv_w: float, now: datetime) -> None:
        """Schnee-Schalter beenden, wenn die PV wieder zur Prognose passt."""
        since = self.pv_snow_since
        if since is None:
            self._pv_snow_clear_since = None
            return
        profile = self._read_pv_forecast_profile(now, 0, ignore_enabled=True, raw=True)
        if profile is None and self._pv_stats is not None:
            profile = self._pv_stats.hourly_profile_w
        self._pv_snow_clear_since = snow_clear_since(
            self._pv_snow_clear_since,
            pv_w=pv_w,
            forecast_w=profile_w_at(profile, now),
            now=now,
        )
        reason = snow_end_reason(since, self._pv_snow_clear_since, now)
        if reason is None:
            return
        self.set_pv_snow(False)
        message = (
            "Die PV-Leistung passt wieder zur Prognose. Maestro rechnet wieder mit PV."
            if reason == SNOW_END_MELTED
            else "Nach sieben Tagen automatisch beendet. Maestro rechnet wieder mit PV."
        )
        persistent_notification.async_create(
            self.hass,
            message,
            title="E3DC Maestro: Schnee-Modus beendet",
            notification_id="e3dc_maestro_pv_snow",
        )


    def poll_interval_seconds(self) -> float | None:
        """Control-cycle length. Not stored on MaestroParams."""
        interval = self.update_interval
        if interval is None:
            return None
        return float(interval.total_seconds())

    def set_poll_interval(self, seconds: float) -> None:
        """Persist the control-cycle interval and reschedule the coordinator."""
        seconds = int(seconds)
        self.update_param(CONF_UPDATE_INTERVAL, seconds)
        interval = timedelta(seconds=seconds)
        # Home Assistant's DataUpdateCoordinator has no public setter. Writing
        # update_interval only stores the value; the already scheduled tick
        # still uses the old interval until something calls _schedule_refresh.
        self.update_interval = interval
        if getattr(self, "_listeners", None):
            self._schedule_refresh()

    def set_grid_charge_strategy(self, strategy: str) -> None:
        """Switch every grid-charge toggle that the chosen strategy implies."""
        for key, value in strategy_updates(strategy, self._params).items():
            self.update_param(key, value)
        self._create_background_task(self.async_request_refresh(), "e3dc_maestro_refresh")

    def _maybe_reset_wallbox_mode(self, plugged: bool | None) -> None:
        """Nach dem Abstecken springt „Sofort“ zurück auf Solar (wenn eingeschaltet).

        Greift auch beim ersten Lesen nach einem Neustart, falls das Auto
        abgesteckt wurde, während HA aus war.
        """
        if (
            plugged is False
            and self._wallbox_plugged is not False
            and self.entry.options.get(CONF_WALLBOX_MODE_RESET, DEFAULT_WALLBOX_MODE_RESET)
            and wallbox_mode_of(self._params) == WALLBOX_MODE_NOW
        ):
            self.update_param(CONF_WALLBOX_MODE, WALLBOX_MODE_SOLAR)
            self._log("Wallbox-Lademodus nach Abstecken auf Solar zurückgesetzt")
            self._wallbox_record("mode_reset")

    def update_param(self, key: str, value: Any) -> None:
        """Called by number/select/switch entities when user changes a value."""
        # Lat/lon come from HA config, not user entities
        if key in ("astro_latitude", "astro_longitude"):
            return
        new_options = dict(self.entry.options)
        if key == CONF_WALLBOX_MAX_PRICE:
            try:
                stored = float(value)
            except (TypeError, ValueError):
                stored = 0.0
            value = stored
            setattr(self._params, "wallbox_max_price", None if stored <= 0 else stored)
        elif key == CONF_WALLBOX_MODE:
            if value not in WALLBOX_MODES:
                value = WALLBOX_MODE_SOLAR
            setattr(self._params, key, value)
        elif key == CONF_WALLBOX_MODE_RESET:
            pass  # nur in entry.options, nicht auf MaestroParams
        elif key == CONF_PV_BIAS_CORRECTION_ENABLED:
            pass  # nur in entry.options, nicht auf MaestroParams
        elif hasattr(self._params, key):
            setattr(self._params, key, value)
        if hasattr(self._params, key) or key in (
            CONF_WALLBOX_MAX_PRICE,
            CONF_WALLBOX_MODE,
            CONF_WALLBOX_MODE_RESET,
            CONF_PV_BIAS_CORRECTION_ENABLED,
        ):
            self._log(f"Parameter '{key}' geändert → {value}")
            # F3: any manual param write invalidates the auto-mode override
            self.invalidate_auto_params()
            self._forecast_fingerprint = None
        # Also persist to options so it survives restarts.
        # Set _skip_reload so the options-update listener doesn't trigger a
        # full integration reload for live entity changes.
        new_options[key] = value
        # The cheap threshold of a stored slot schedule depends on these two
        # options → rebuild it so live changes take effect without a reload.
        if key in ("dynamic_tariff_enabled", "cheap_threshold"):
            _schedule = _tariff_schedule_from_stored(new_options)
            if _schedule is not None:
                self._params.tariff_schedule = _schedule
        self._skip_reload = True
        try:
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        finally:
            self._skip_reload = False
        if key == "fixed_reserve_soc":
            self._create_background_task(
                self.async_request_refresh(),
                "e3dc_maestro_refresh",
            )


    @property
    def grid_outage_now(self) -> bool:
        """Notstrom für die Regelung: bestätigt oder schon in der ersten Lesung."""
        return self.grid_outage_active or self._emergency_power_reading

    @property
    def outage_loads_blocked(self) -> bool:
        """Wallbox und Wärmepumpe im Notstrom angehalten (Schalter aus oder Verzögerung läuft)."""
        return outage_loads_blocked(
            self._grid_outage_since,
            dt_util.utcnow(),
            allowed=self._params.outage_loads_enabled,
            delay_min=self._params.outage_loads_delay_min,
        )

    def _check_grid_outage(self, soc: float | None) -> None:
        """Notstrom-Status übernehmen; Wechsel erst nach zwei gleichen Lesungen, dann Push."""
        reading = emergency_power_active(self.hass)
        self._emergency_power_reading = reading is True
        if reading is None or reading == self.grid_outage_active:
            self._grid_outage_flips = 0
            return
        self._grid_outage_flips += 1
        if self._grid_outage_flips < 2:
            return
        self._grid_outage_flips = 0
        self.grid_outage_active = reading
        self._log("Netzausfall erkannt (Notstrom aktiv)" if reading else "Netz wieder da (Notstrom beendet)")
        targets = clean_notify_targets(self.entry.options.get(CONF_OUTAGE_NOTIFY_TARGETS))
        if targets:
            self._create_background_task(
                async_send_outage_push(self.hass, targets, reading, soc),
                "e3dc_maestro_grid_outage_push",
            )

    def invalidate_auto_params(self) -> None:
        """Drop the current optimizer override and force a re-run next cycle."""
        if self._auto_params is not None or self._auto_last_run is not None:
            self._auto_params = None
            self._auto_last_run = None
            self._auto_run_failed = False
            self._forecast_fingerprint = None


    @property
    def _active_params(self) -> MaestroParams:
        """Effective MaestroParams: auto override (if active) or manual config."""
        if (
            self._params.auto_mode_enabled
            and self._auto_params is not None
        ):
            return self._auto_params
        return self._params


    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch sensor states and run the rule engine."""
        self.resume_pause_if_due()
        opts = self.entry.options
        now = dt_util.now()

        # Restore persisted stats on first run after restart (before midnight reset).
        if self._last_stats_date is None:
            await self._async_load_stats()
            await self._async_load_sizing()
            await self._async_load_tariff_replay()
            await self._async_load_monthly_report()
            await self._async_load_audit()
            await self._async_load_decision_log()
            await self._async_load_wallbox_session()
            await self._async_load_battery_health()
        if not self._pv_bias_loaded:
            await self._async_load_pv_bias()
            self._pv_bias_loaded = True

        # Reset daily statistics at midnight
        today_str = now.strftime("%Y-%m-%d")
        if self._last_stats_date != today_str:
            self._reset_daily_stats(now, today_str)

        # Read sensor values
        try:
            state_data = self._read_sensors(opts)
        except ValueError as err:
            self._consecutive_failures += 1
            self._check_watchdog()
            raise UpdateFailed(f"Sensordaten nicht lesbar: {err}") from err

        self._consecutive_failures = 0

        self._check_grid_outage(state_data.soc)
        self._grid_outage_since = outage_since(
            self._grid_outage_since, self.grid_outage_now, dt_util.utcnow()
        )
        self._update_wallbox_phases(opts)

        # C1: Append house power to rolling window for autonomy calculation
        self._house_power_window.append(state_data.house_power)

        _raw_soc = state_data.soc
        _prev_raw_soc = self._last_raw_soc
        self._last_raw_soc = _raw_soc
        if _soc_jump_unconfirmed(_raw_soc, self._stable_soc, _prev_raw_soc):
            self._log(
                f"SoC-Sprung {self._stable_soc:.0f}% → {_raw_soc:.0f}% verworfen "
                f"(unbestätigt, vermutlich Sensor-Aussetzer)"
            )
            state_data = dataclasses.replace(state_data, soc=self._stable_soc)
        _capacity_soc = state_data.soc

        # A1: SoC hysteresis – only update _stable_soc when change exceeds dead-band
        self._update_stable_soc(state_data, now)

        # Feed dampened SoC to rule engine
        state_data = dataclasses.replace(state_data, soc=self._stable_soc)

        # A3: EWMA-Glättung von PV und Hausverbrauch (anti-flapping)
        # grid_power und battery_power bleiben roh – feed_in_limit braucht
        # schnelle Reaktion und wird separat durch Schwellen-Hysterese entstört.
        _instant_pv = state_data.pv_power
        _instant_house = state_data.house_power
        _instant_wallbox = state_data.wallbox_power or 0.0
        _dt_s = self.update_interval.total_seconds()
        self._ewma_pv = _ewma_update(
            self._ewma_pv, state_data.pv_power or 0.0,
            EWMA_TAU_S, _dt_s, EWMA_JUMP_THRESHOLD_W,
        )
        self._ewma_house = _ewma_update(
            self._ewma_house, state_data.house_power or 0.0,
            EWMA_TAU_S, _dt_s, EWMA_JUMP_THRESHOLD_W,
        )
        # openWB/custom meters report exact 0 W when idle — not an RSCP glitch.
        # With zero_glitch=True the last charge power would stick forever.
        self._ewma_wallbox = _ewma_update(
            self._ewma_wallbox, state_data.wallbox_power or 0.0,
            EWMA_TAU_S, _dt_s, EWMA_JUMP_THRESHOLD_W,
            zero_glitch=False,
        )
        state_data = dataclasses.replace(
            state_data,
            pv_power=self._ewma_pv,
            house_power=self._ewma_house,
            wallbox_power=self._ewma_wallbox or 0.0,
            pv_power_instant=_instant_pv,
            house_power_instant=_instant_house,
        )
        # Instant wallbox power for energy bookkeeping (EWMA is for control only).
        self._wallbox_power_instant = _instant_wallbox
        self._check_pv_snow(state_data.pv_power, now)
        self._tick_pv_bias(state_data, now)

        # Wallbox-Vorrang: wartet ein angestecktes Auto auf Solarstrom?
        _plug_eid = (
            self._wallbox_plug_entity_id(opts)
            if opts.get(CONF_WALLBOX_ENABLED)
            else opts.get(CONF_WALLBOX_PLUG_ENTITY)
        )
        _plugged: bool | None = None
        if _plug_eid:
            _ps = self.hass.states.get(_plug_eid)
            _plugged = parse_plug_state(_ps.state if _ps is not None else None)
        if _plugged is not None and self._wallbox_plugged is not None and _plugged != self._wallbox_plugged:
            self._wallbox_record("plug" if _plugged else "unplug")
        self._maybe_reset_wallbox_mode(_plugged)
        self._wallbox_plugged = _plugged
        _waiting, self._wallbox_idle_since = wallbox_waiting_state(
            plugged=_plugged,
            wallbox_power=state_data.wallbox_power,
            free_surplus_w=max(0.0, state_data.pv_power - state_data.house_power),
            params=self._params,
            idle_since=self._wallbox_idle_since,
            now=dt_util.now(),
        )
        state_data = dataclasses.replace(state_data, wallbox_waiting=_waiting)

        # Current electricity price (optional). Octopus day-rate events have a
        # timestamp state — fall back to the slot that covers ``now``.
        # The wallbox price limit works with any grid-charge strategy; everything
        # else only sees the price while the dynamic tariff is on.
        sensor_price = self._sensor_price(opts, now)
        state_data = dataclasses.replace(state_data, wallbox_price=sensor_price)
        current_price = sensor_price if opts.get(CONF_DYNAMIC_TARIFF_ENABLED) else None
        self._last_current_price = current_price

        # Phase D / F1: refresh rolling consumption stats (≤1×/h).
        # Always run when the sensor is configured – the forecast also needs it,
        # independent of whether adaptive_reserve is enabled.
        if self._consumption_stats is not None:
            try:
                schedule = _tariff_schedule_from_params(self._params)
                ht_slot = _active_tariff_slot(now, schedule)
                # Pick any HT slot of the schedule when none is active right now,
                # so the HT-window mean is still computed during the day.
                if ht_slot is None:
                    quarter = (now.month - 1) // 3 + 1
                    highs = [s for s in schedule.slots if s.class_ == "high"]
                    ht_slot = next(
                        (s for s in highs if s.quarters is None or quarter in s.quarters),
                        highs[0] if highs else None,
                    )
                await self._consumption_stats.async_refresh(
                    self._params.adaptive_reserve_lookback_days, ht_slot
                )
                if self._params.adaptive_reserve_enabled:
                    state_data = dataclasses.replace(
                        state_data,
                        consumption_avg_w_24h=self._consumption_stats.avg_w_24h,
                        consumption_avg_w_ht_window=self._consumption_stats.avg_w_ht_window,
                        consumption_data_days=self._consumption_stats.data_days,
                    )
            except Exception as err:
                _LOGGER.debug("ConsumptionStats refresh failed: %s", err)

        try:
            self.soh_forecast = await self._soh_forecast.async_refresh()
        except Exception as err:
            _LOGGER.debug("SOH forecast refresh failed: %s", err)

        # F1: Refresh PV stats + compute 24h forecast (≤1×/h)
        if self._pv_stats is not None:
            try:
                await self._pv_stats.async_refresh(
                    self._params.adaptive_reserve_lookback_days, None
                )
            except Exception as err:
                _LOGGER.debug("PV stats refresh failed: %s", err)
        horizon = (
            await self._async_price_horizon(now)
            if self._params.price_plan_enabled or opts.get(CONF_DYNAMIC_TARIFF_ENABLED)
            else None
        )
        price_fn = _horizon_price_fn(horizon)
        need_fn = self._bridge_need_fn(now, price_fn)
        if need_fn is not None:
            state_data = dataclasses.replace(state_data, low_slot_need_kwh=need_fn(now))
        await self._async_update_forecast(state_data, now, need_fn=need_fn, price_fn=price_fn)
        await self._async_update_price_plan(state_data, now, self._plan_horizon(now, horizon))
        await self._async_maybe_run_optimizer(state_data, now)

        # Rule engine
        hp_running = self._hp_running
        hp_last_change_min = (dt_util.utcnow() - self._hp_last_change).total_seconds() / 60

        # E3/Phase 1: Curtailment Guard hysteresis update
        if self._params.curtailment_guard_enabled:
            from .control_engine import _curtailment_floor_w
            floor_w = _curtailment_floor_w(state_data, self._params)
            activation_w = float(self.entry.options.get(
                CONF_CURTAILMENT_ACTIVATION_W, DEFAULT_CURTAILMENT_ACTIVATION_W
            ))
            release_w = float(self.entry.options.get(
                CONF_CURTAILMENT_RELEASE_W, DEFAULT_CURTAILMENT_RELEASE_W
            ))
            if not self._curtailment_guard_active and floor_w >= activation_w:
                self._curtailment_guard_active = True
                self._log(f"Curtailment Guard aktiviert (Floor {floor_w:.0f}W ≥ {activation_w:.0f}W)")
            elif self._curtailment_guard_active and floor_w < release_w:
                self._curtailment_guard_active = False
                self._log(f"Curtailment Guard deaktiviert (Floor {floor_w:.0f}W < {release_w:.0f}W)")

        active = dataclasses.replace(
            self._active_params,
            max_discharge_power=self._refresh_max_discharge_power(),
        )
        self.current_price = current_price
        # F1+: Forward-Looking – Ladeziel dynamisch anheben wenn morgen wenig
        # PV erwartet wird. Pure Funktion → kein Persist, nur Tick-Override.
        if active.forward_looking_enabled:
            new_target = _forward_looking_charge_target(
                state_data, active, active.charge_target
            )
            if new_target != active.charge_target:
                active = dataclasses.replace(active, charge_target=new_target)
                self._fwd_looking_target = new_target
            else:
                self._fwd_looking_target = active.charge_target
        else:
            self._fwd_looking_target = None
        self._last_decide_kwargs = {
            "regelung_aktiv": self.regelung_aktiv,
            "grid_outage": self.grid_outage_now,
            "curtailment_guard_active": self._curtailment_guard_active,
            "current_price": current_price,
            "grid_charged_today_kwh": self.stats.get("grid_to_battery_today_kwh", 0.0),
            "hp_running": hp_running,
            "hp_last_change_minutes": hp_last_change_min,
            "force_discharge": self.force_discharge,
            "discharge_lock": self.discharge_lock,
            "previous_phase": self.last_phase,
            "previous_phase_since": self._last_phase_changed_at,
            "previous_battery_priority": (
                self.last_decision.battery_priority
                if self.last_decision is not None
                else False
            ),
            "previous_reserve_charging": (
                self.last_decision is not None
                and self.last_decision.phase == PHASE_RESERVE_PROTECTION
                and self.last_decision.power_mode == POWER_MODE_CHARGE
            ),
            "price_plan": self._price_plan_action(now),
        }
        decision = decide(state_data, active, now, **self._last_decide_kwargs)

        # Act on decision (debounced)
        # A2: Charge-power ramp – limit how fast charge power rises
        # Phase 5: bypass hängt an decision.battery_priority (nur wenn Abschnitt
        # 6.96 diesen Tick tatsächlich gegriffen hat), nicht mehr am
        # Ganztags-Flag low_yield_day_active.
        bypass_ramp = _ramp_bypass_for_phase(decision)
        if decision.charge_power_limit is not None:
            target_p = int(decision.charge_power_limit)
            ramp = active.charge_ramp_w_per_cycle
            # Resync-Bypass: zuletzt gesendetes Cap liegt deutlich daneben
            # (Phasenwechsel, Korridor-Dip → Spreading-Rate). Ohne Bypass
            # ramped die Hardware aus 51 W in 200-W-Schritten hoch und
            # verliert mehrere Minuten Lade-Energie.
            if _ramp_bypass_due_to_resync(target_p, self._last_sent_charge_limit, ramp):
                bypass_ramp = True
            if not bypass_ramp and target_p > self._last_applied_charge_power + ramp:
                ramped_p = self._last_applied_charge_power + ramp
                decision = dataclasses.replace(
                    decision,
                    charge_power_limit=float(ramped_p),
                    target_charge_power=float(ramped_p),
                    reason=decision.reason + f" (Anlauf {ramped_p}/{target_p}W)",
                )
                self._last_applied_charge_power = ramped_p
            else:
                self._last_applied_charge_power = target_p
        else:
            # Kein Lade-Cap (z. B. Akku halten): die E3DC lädt offen. Die Rampe
            # startet danach nicht bei 0, sonst bremst sie die nächste Phase.
            self._last_applied_charge_power = _open_cap_ramp_reference_w(
                active.max_charge_power
            )

        # F0: Gentle-Charge (nicht bei Vollleistung und Akku-Priorität)
        decision = _apply_gentle_charge(
            decision,
            active.gentle_charge_enabled,
            active.gentle_charge_factor,
            active.max_charge_power,
        )

        await self._async_schedule_act(decision, state_data, opts, current_price)

        previous_phase = self.last_phase
        if decision.phase != previous_phase:
            self._last_phase_changed_at = now
        self.last_decision = decision
        self.last_phase = decision.phase

        # Ringpuffer für Support-Dump: bei aktivem Debug jeden Takt eine Zeile,
        # nicht nur bei RSCP-Writes (sonst bleibt der Dump bei stabilem Korridor leer).
        if self.debug_enabled:
            ch = decision.charge_power_limit
            dis = decision.discharge_power_limit
            ch_s = f"{ch:.0f}W" if ch is not None else "—"
            dis_s = f"{dis:.0f}W" if dis is not None else "—"
            self._log(
                f"[{decision.phase}] charge={ch_s} discharge={dis_s} "
                f"pv={state_data.pv_power:.0f}W haus={state_data.house_power:.0f}W "
                f"akku={state_data.battery_power:.0f}W → {decision.reason}"
            )

        # Update statistics
        charged_native = None
        discharged_native = None
        if opts.get(CONF_BATTERY_CHARGED_TODAY_SENSOR):
            charged_native = self._read_float(
                opts[CONF_BATTERY_CHARGED_TODAY_SENSOR], required=False
            )
        if opts.get(CONF_BATTERY_DISCHARGED_TODAY_SENSOR):
            discharged_native = self._read_float(
                opts[CONF_BATTERY_DISCHARGED_TODAY_SENSOR], required=False
            )

        _grid_to_battery_before = self.stats[STAT_GRID_TO_BATTERY_TODAY]
        now_utc = dt_util.utcnow()
        interval_h = _energy_interval_hours(
            self._last_energy_tick, now_utc, self.update_interval
        )
        self._last_energy_tick = now_utc

        capacity_sample = self._capacity.update(
            _capacity_soc, state_data.battery_power, interval_h
        )
        if capacity_sample is not None:
            self._log(f"Akkukapazität aus SoC-Hub gemessen: {capacity_sample:.1f} kWh")
            self._stats_dirty = True
        self._sync_capacity_repair()
        self._tick_battery_health(now_utc, _capacity_soc, state_data.battery_power, discharged_native)

        if charged_native is not None:
            self.stats[STAT_CHARGED_TODAY] = charged_native
        elif interval_h is not None and state_data.battery_power > 0:
            self.stats[STAT_CHARGED_TODAY] += state_data.battery_power / 1000 * interval_h

        if discharged_native is not None:
            self.stats[STAT_DISCHARGED_TODAY] = discharged_native
        elif interval_h is not None and state_data.battery_power < 0:
            self.stats[STAT_DISCHARGED_TODAY] += abs(state_data.battery_power) / 1000 * interval_h

        # PV heute = Haupt (RSCP) + Zusatz (externer Zähler). Wie Live: pv + additional.
        # Haus: RSCP-Tageszähler, sonst Integration der Instant-Leistung (nicht EWMA).
        main_pv_native = self._read_pv_production_today_kwh(opts)
        house_native = self._read_house_consumption_today_kwh(opts)
        if house_native is not None:
            self.stats[STAT_HOUSE_CONSUMPTION_TODAY] = house_native
        additional_w = self._read_additional_power_w(opts)
        pv_w = (
            state_data.pv_power_instant
            if state_data.pv_power_instant is not None
            else state_data.pv_power
        )
        house_w = (
            state_data.house_power_instant
            if state_data.house_power_instant is not None
            else state_data.house_power
        )
        if self._should_hold_pv_zero(now, main_pv_native):
            # Publish 0 until the native main day meter resets; avoids a
            # total_increasing LTS bump from main+extra → main → 0.
            self.stats[STAT_PV_PRODUCTION_TODAY] = 0.0
            self.stats[STAT_PV_ADDITIONAL_TODAY] = 0.0
            self.stats[STAT_PV_ADDITIONAL_INTEGRATED] = 0.0
        elif main_pv_native is not None:
            add_today = await self._async_additional_today_kwh(opts, interval_h, additional_w)
            self.stats[STAT_PV_PRODUCTION_TODAY] = main_pv_native + add_today
            self._pv_main_last_kwh = main_pv_native
        elif interval_h is not None and pv_w > 0:
            # Kein Haupt-Tageszähler: Gesamt-PV (inkl. Zusatz) aus Leistung integrieren.
            self.stats[STAT_PV_PRODUCTION_TODAY] += pv_w / 1000 * interval_h

        # v0.2.0 / v0.3.0: Grid energy bookkeeping for cost sensors + sanity check.
        # grid_power: positiv = Einspeisung (über HA-Konvention im Setup), negativ = Bezug.
        # Abrechnung: Fixpreis, außer Tarif ist wirklich dynamisch. Bei Simulation
        # (Fixpreis + dynamischer Sensor) parallel den dynamischen €-Zähler pflegen.
        _buy_price, _buy_sim = buy_prices_for_stats(
            tariff_mode=getattr(self._params, "tariff_mode", "fixed"),
            dynamic_tariff_enabled=bool(opts.get(CONF_DYNAMIC_TARIFF_ENABLED)),
            fixed_buy_price=getattr(self._params, "fixed_buy_price", 0.30),
            current_price=current_price,
        )
        self.cost_simulation_active = _buy_sim is not None
        _feed_in_price = getattr(self._params, "feed_in_price", 0.08)

        # Wallbox today: prefer energy meter (openWB / E3DC energy-all), else Riemann.
        _wallbox_kwh_before = float(self.stats.get(STAT_WALLBOX_ENERGY_TODAY, 0.0) or 0.0)
        await self._async_update_wallbox_energy_today(
            opts,
            interval_h,
            getattr(self, "_wallbox_power_instant", state_data.wallbox_power or 0.0),
        )
        self._tick_wallbox_info(
            opts,
            state_data,
            self._wallbox_power_instant,
            self.stats[STAT_WALLBOX_ENERGY_TODAY] - _wallbox_kwh_before,
        )

        if interval_h is not None:
            if state_data.grid_power > 0:
                feed_kwh = state_data.grid_power / 1000 * interval_h
                self.stats[STAT_GRID_FEED_IN_TODAY] += feed_kwh
                self.stats[STAT_FEED_IN_REVENUE_TODAY_EUR] += feed_kwh * _feed_in_price
            elif state_data.grid_power < 0:
                grid_draw_w = abs(state_data.grid_power)
                draw_kwh = grid_draw_w / 1000 * interval_h
                self.stats[STAT_GRID_DRAW_TODAY] += draw_kwh
                self.stats[STAT_COST_TODAY_EUR] += draw_kwh * _buy_price
                if _buy_sim is not None:
                    self.stats[STAT_COST_TODAY_SIM_EUR] += draw_kwh * _buy_sim
                # Grid → Akku: Netzbezug UND Akku lädt gleichzeitig.
                if state_data.battery_power > 0:
                    gtb_kwh = min(grid_draw_w, state_data.battery_power) / 1000 * interval_h
                    self.stats[STAT_GRID_TO_BATTERY_TODAY] += gtb_kwh
                    # Reserve / Notladung / Abregelung dürfen auch bei Festtarif laden.
                    if decision.phase in JUSTIFIED_GRID_CHARGE_PHASES:
                        self.stats[STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY] += gtb_kwh

            if house_native is None and house_w > 0:
                self.stats[STAT_HOUSE_CONSUMPTION_TODAY] += house_w / 1000 * interval_h

            # Throughput = |Akku-Leistung| für Wear-Cost-Berechnung.
            throughput_kwh = abs(state_data.battery_power) / 1000 * interval_h
            self.stats[STAT_BATTERY_THROUGHPUT_TODAY] += throughput_kwh
            # Wear cost: capex / (cycles × 2 × capacity_kwh) × throughput
            _cap = max(getattr(self._params, "battery_capacity_kwh", 10.0), 1.0)
            _cycles = max(getattr(self._params, "battery_total_cycles", 5000.0), 100.0)
            _capex = max(getattr(self._params, "battery_capex_eur", 8000.0), 0.0)
            _wear_per_kwh = _capex / (_cycles * 2.0 * _cap)
            self.stats[STAT_BATTERY_WEAR_TODAY_EUR] += throughput_kwh * _wear_per_kwh

            # PV self-consumption = min(pv, house + wallbox) per interval
            pv_w_self = (
                state_data.pv_power_instant
                if state_data.pv_power_instant is not None
                else state_data.pv_power
            )
            house_load_self_w = state_data.house_power + max(0.0, state_data.wallbox_power)
            pv_self_w = min(pv_w_self, house_load_self_w)
            if pv_self_w > 0:
                pv_self_kwh = pv_self_w / 1000 * interval_h
                self.stats[STAT_PV_SELF_CONSUMPTION_TODAY] += pv_self_kwh

            # Ersparnis = vermiedener Netzbezug durch Eigenversorgung (PV + Akku-Entladung).
            house_load_w = state_data.house_power + max(0.0, state_data.wallbox_power)
            battery_charge_w = max(0.0, state_data.battery_power)
            grid_draw_w_for_savings = max(0.0, -state_data.grid_power)
            self_supplied_w = max(
                0.0,
                house_load_w + battery_charge_w - grid_draw_w_for_savings,
            )
            if self_supplied_w > 0:
                self_supplied_kwh = self_supplied_w / 1000 * interval_h
                self.stats[STAT_PV_SAVINGS_TODAY_EUR] += self_supplied_kwh * _buy_price
                if _buy_sim is not None:
                    self.stats[STAT_PV_SAVINGS_TODAY_SIM_EUR] += self_supplied_kwh * _buy_sim

            # E3/Phase 1: Track avoided curtailment energy
            if decision.phase == PHASE_CURTAILMENT_GUARD and decision.charge_power_limit is not None:
                kwh = decision.charge_power_limit / 1000 * interval_h
                self.stats[STAT_CURTAILMENT_AVOIDED] += kwh
                self.stats[STAT_PV_SAVED] += kwh
            elif (
                decision.phase == PHASE_IDLE
                and self._curtailment_guard_active
                and state_data.battery_power > 0
            ):
                # Abregelschutz war aktiv, aber Akku war voll → E3DC lädt via PV-Überschuss.
                kwh = state_data.battery_power / 1000 * interval_h
                self.stats[STAT_CURTAILMENT_AVOIDED] += kwh
                self.stats[STAT_PV_SAVED] += kwh

            # Feed-in avoided energy while in FEED_IN_LIMIT (time-integrated)
            if decision.phase == PHASE_FEED_IN_LIMIT and decision.feed_in_excess_w is not None:
                kwh = decision.feed_in_excess_w / 1000 * interval_h
                self.stats[STAT_FEED_IN_AVOIDED] += kwh
                self.stats[STAT_PV_SAVED] += kwh

        # Count feed-in interventions once per phase entry, not every poll.
        if decision.phase == PHASE_FEED_IN_LIMIT and previous_phase != PHASE_FEED_IN_LIMIT:
            self.stats[STAT_FEED_IN_INTERVENTIONS] += 1

        await self._async_tick_decision_log(now, decision, state_data, current_price)
        await self._async_tick_monthly_report(
            now,
            decision.phase,
            interval_h,
            self.stats[STAT_GRID_TO_BATTERY_TODAY] - _grid_to_battery_before,
        )

        # Persist stats roughly once per minute so a restart preserves
        # daily counters. Throttled via _last_stats_save to avoid disk thrash.
        self._stats_dirty = True
        last_save = getattr(self, "_last_stats_save", None)
        if last_save is None or (now - last_save).total_seconds() >= 60:
            self._last_stats_save = now
            await self._async_save_stats()

        return {
            "decision": decision,
            "state": state_data,
            "stats": dict(self.stats),
            "current_price": current_price,
        }


    def _wallbox_power_for_energy(self, power_w: float) -> float:
        """Power for Riemann integration; zero when the reading looks frozen."""
        now = dt_util.utcnow()
        rounded = round(max(0.0, power_w), 1)
        last = self._wallbox_energy_last_power
        if last is None or rounded != last:
            self._wallbox_energy_last_power = rounded
            self._wallbox_energy_power_changed_at = now
            return rounded
        changed_at = self._wallbox_energy_power_changed_at
        if changed_at is None:
            self._wallbox_energy_power_changed_at = now
            return rounded
        if rounded > 0 and (now - changed_at).total_seconds() >= WALLBOX_POWER_FREEZE_SECONDS:
            return 0.0
        return rounded

    def _reset_daily_stats(self, now: datetime, today_str: str) -> None:
        """Zero day counters and arm the PV hold until the native meter resets."""
        main_end = self._pv_main_last_kwh
        self.stats = {k: 0.0 for k in self.stats}
        self._additional_bases = {}
        self._additional_last_delta = {}
        self._wallbox_energy_last_power = None
        self._wallbox_energy_power_changed_at = None
        self._pv_main_end_kwh = main_end
        if main_end is not None and main_end > PV_NATIVE_RESET_EPS_KWH:
            self._pv_hold_deadline = now + PV_NATIVE_RESET_GRACE
        else:
            self._pv_hold_deadline = None
            self._pv_main_end_kwh = None
        self._last_stats_date = today_str
        self._watchdog_notified = False
        self._stats_dirty = True

    def _should_hold_pv_zero(self, now: datetime, main_pv_native: float | None) -> bool:
        """Hold PV-today at 0 after midnight until the main day meter resets."""
        if self._pv_hold_deadline is None:
            return False
        if pv_main_has_reset(main_pv_native, self._pv_main_end_kwh):
            self._pv_hold_deadline = None
            self._pv_main_end_kwh = None
            return False
        if now >= self._pv_hold_deadline:
            # Stuck/missing reset: unblock rather than freeze the day at 0.
            self._pv_hold_deadline = None
            self._pv_main_end_kwh = None
            return False
        return True

    async def _async_update_wallbox_energy_today(
        self,
        opts: Mapping[str, Any],
        interval_h: float | None,
        wallbox_power_w: float,
    ) -> None:
        """Set wallbox_energy_today from a kWh meter or integrate power."""
        energy_eid = wallbox_energy_sensor_id(dict(opts))
        if energy_eid:
            total_now = self._read_energy_total_kwh(energy_eid)
            if total_now is not None:
                base = self._additional_bases.get(energy_eid)
                if base is None:
                    change = await self._async_today_stat_change(energy_eid)
                    if change is not None:
                        self._additional_bases[energy_eid] = max(0.0, total_now - change)
                    else:
                        self._additional_bases[energy_eid] = total_now
                elif total_now < base:
                    # Day/month meter reset: keep today's already counted kWh.
                    self._additional_bases[energy_eid] = total_now - float(
                        self.stats.get(STAT_WALLBOX_ENERGY_TODAY, 0.0) or 0.0
                    )
                prev = float(self.stats.get(STAT_WALLBOX_ENERGY_TODAY, 0.0) or 0.0)
                new = max(0.0, total_now - self._additional_bases[energy_eid])
                clamped = clamp_wallbox_today_kwh(prev, new)
                if clamped != new:
                    # Impossible jump (lost base): re-anchor so today stays put.
                    self._additional_bases[energy_eid] = total_now - clamped
                    _LOGGER.warning(
                        "Wallbox-Tageszähler Sprung %.1f→%.1f kWh verworfen (%s)",
                        prev,
                        new,
                        energy_eid,
                    )
                self.stats[STAT_WALLBOX_ENERGY_TODAY] = clamped
                return
        if interval_h is None:
            return
        integrate_w = self._wallbox_power_for_energy(wallbox_power_w)
        if integrate_w > 0:
            self.stats[STAT_WALLBOX_ENERGY_TODAY] += integrate_w / 1000 * interval_h

    async def _async_today_stat_change(self, statistic_id: str) -> float | None:
        """Sum of recorder ``change`` for ``statistic_id`` since local midnight."""
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import (
                statistics_during_period,
            )
        except Exception:  # noqa: BLE001
            return None
        start_local = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            raw = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                start_local,
                dt_util.utcnow(),
                {statistic_id},
                "hour",
                None,
                {"change"},
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Recorder-Tagesänderung für %s fehlgeschlagen: %s", statistic_id, err)
            return None
        rows = raw.get(statistic_id) if isinstance(raw, dict) else None
        if not rows:
            return None
        total = 0.0
        saw = False
        for row in rows:
            change = row.get("change")
            if change is None:
                continue
            total += float(change)
            saw = True
        return total if saw else 0.0

    async def _async_additional_today_kwh(
        self,
        opts: dict,
        interval_h: float | None,
        additional_w: float,
    ) -> float:
        """Zusatz-PV heute: Summe der Lebensdauerzähler-Deltas + Integration.

        Mehrere Erzeuger: Energiezähler und Leistungssensoren (Listen). Index i der
        Leistung gehört zu Index i des Energiezählers; überschüssige Leistungen
        ohne Zähler werden integriert. Passt zum Live-Fluss (``pv + additional``).
        """
        total_ids = self._additional_total_entity_ids(opts)
        power_ids = self._additional_power_entity_ids(opts)

        deltas = 0.0
        totals_ok = 0
        for entity_id in total_ids:
            total_now = self._read_energy_total_kwh(entity_id)
            if total_now is None:
                deltas += self._additional_last_delta.get(entity_id, 0.0)
                if entity_id in self._additional_bases:
                    totals_ok += 1
                continue
            if entity_id not in self._additional_bases:
                change = await self._async_today_stat_change(entity_id)
                if change is not None:
                    self._additional_bases[entity_id] = max(0.0, total_now - change)
                else:
                    # Kein Recorder: ab jetzt zählen (Vormittag geht verloren).
                    self._additional_bases[entity_id] = total_now
            day_delta = max(0.0, total_now - self._additional_bases[entity_id])
            self._additional_last_delta[entity_id] = day_delta
            deltas += day_delta
            totals_ok += 1

        # Leistung ohne passenden Energiezähler (Index ≥ Anzahl Totals) integrieren.
        if totals_ok > 0:
            unpaired_w = 0.0
            for index, entity_id in enumerate(power_ids):
                if index < len(total_ids):
                    continue
                unpaired_w += max(0.0, self._read_power_w(entity_id, required=False) or 0.0)
        else:
            unpaired_w = additional_w

        if interval_h is not None and unpaired_w > 0:
            self.stats[STAT_PV_ADDITIONAL_INTEGRATED] += unpaired_w / 1000 * interval_h

        add_today = deltas + self.stats.get(STAT_PV_ADDITIONAL_INTEGRATED, 0.0)
        self.stats[STAT_PV_ADDITIONAL_TODAY] = add_today
        return add_today

    def _update_stable_soc(self, state_data: MaestroState, now: datetime) -> None:
        """Advance the dampened SoC and remember the reserve level it belongs to."""
        hysteresis = self._params.soc_hysteresis_percent
        held_reserves = [manual_reserve_soc(self._params)]
        if self._params.seasonal_grid_charge_enabled:
            s_res, _ = seasonal_effective_reserve_soc(state_data, self._params, now)
            held_reserves.append(s_res)
        if self._params.storm_grid_charge_enabled:
            held_reserves.append(storm_reserve_soc(state_data, self._params))
        hold = max(
            (reserve_band(r, hysteresis)[1] for r in held_reserves if r is not None),
            default=None,
        )
        self._stable_soc = dampened_soc(
            state_data.soc,
            self._stable_soc,
            hysteresis,
            hold=hold,
            charge_target=self._params.charge_target,
            margin=self._params.reserve_release_margin,
            previous_hold=self._stable_soc_hold,
        )
        self._stable_soc_hold = hold

    async def _async_load_stats(self) -> None:
        """Load persisted stats from disk (called once during first refresh)."""
        try:
            data = await self._stats_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Stats konnten nicht geladen werden: %s", err)
            return
        if not data:
            return
        samples = data.get("capacity_samples")
        if isinstance(samples, list):
            self._capacity = CapacityEstimator(
                [float(s) for s in samples if isinstance(s, (int, float))]
            )
        # Dampened SoC is not a day counter: restore it before the date check, or a
        # restart would free the discharge just above a held reserve.
        stable_soc = _optional_float(data.get("stable_soc"))
        if stable_soc is not None and 0.0 <= stable_soc <= 100.0:
            self._stable_soc = stable_soc
            hold = _optional_float(data.get("stable_soc_hold"))
            if hold is not None and 0.0 <= hold <= 100.0:
                self._stable_soc_hold = hold
        stored_date = data.get("date")
        today_str = dt_util.now().strftime("%Y-%m-%d")
        main_last = _optional_float(data.get("pv_main_last_kwh"))
        main_end = _optional_float(data.get("pv_main_end_kwh"))
        if main_last is not None:
            self._pv_main_last_kwh = main_last
        if stored_date != today_str:
            # Stale day counters → ignore; keep yesterday's main end so the
            # midnight hold can arm on the first refresh of the new day.
            if main_end is not None:
                self._pv_main_last_kwh = main_end
            elif main_last is not None:
                self._pv_main_last_kwh = main_last
            return
        stored_stats = data.get("stats")
        if isinstance(stored_stats, dict):
            for key in self.stats:
                if key in stored_stats:
                    self.stats[key] = stored_stats[key]
            self._last_stats_date = stored_date
            self._bootstrap_justified_grid_charge(stored_stats)
        bases = data.get("additional_bases")
        if isinstance(bases, dict):
            cleaned: dict[str, float] = {}
            for key, value in bases.items():
                if not isinstance(key, str) or not key:
                    continue
                try:
                    cleaned[key] = float(value)
                except (TypeError, ValueError):
                    continue
            self._additional_bases = cleaned
        if main_end is not None:
            self._pv_main_end_kwh = main_end
        deadline_raw = data.get("pv_hold_deadline")
        if isinstance(deadline_raw, str) and deadline_raw:
            try:
                self._pv_hold_deadline = datetime.fromisoformat(deadline_raw)
            except ValueError:
                self._pv_hold_deadline = None

    def _sync_capacity_repair(self) -> None:
        """Create or clear the repair when the configured capacity is off."""
        measured = self._capacity.measured_kwh()
        configured = float(getattr(self._params, "battery_capacity_kwh", 0.0) or 0.0)
        mismatch = capacity_mismatch(measured, configured)
        state = (
            (round(measured, 1), round(configured, 1), len(self._capacity.samples))
            if mismatch and measured is not None
            else None
        )
        if state == getattr(self, "_capacity_repair_state", None):
            return
        self._capacity_repair_state = state
        issue_id = f"battery_capacity_mismatch_{self.entry.entry_id}"
        if state is None:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="battery_capacity_mismatch",
            translation_placeholders={
                "measured": f"{state[0]:.1f}",
                "configured": f"{state[1]:.1f}",
                "samples": str(state[2]),
            },
        )

    def _bootstrap_justified_grid_charge(self, stored_stats: dict[str, Any]) -> None:
        """One-shot: credit pre-tracking Netz→Akku to justified when reserve is on.

        Older builds only counted total grid→battery. After upgrade the problem
        flag would otherwise stay on for the rest of the day even though the
        charge was intentional Notstromreserve.
        """
        if STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY in stored_stats:
            return
        total = float(self.stats.get(STAT_GRID_TO_BATTERY_TODAY, 0.0) or 0.0)
        if total <= 0:
            return
        params = self._params
        if not (
            getattr(params, "fixed_reserve_enabled", False)
            or getattr(params, "seasonal_reserve_enabled", False)
        ):
            return
        self.stats[STAT_GRID_TO_BATTERY_JUSTIFIED_TODAY] = total
        self._stats_dirty = True

    async def _async_save_stats(self) -> None:
        """Persist current stats to disk."""
        try:
            await self._stats_store.async_save(
                {
                    "date": self._last_stats_date,
                    "stats": dict(self.stats),
                    "additional_bases": dict(self._additional_bases),
                    "capacity_samples": list(self._capacity.samples),
                    "stable_soc": self._stable_soc,
                    "stable_soc_hold": self._stable_soc_hold,
                    "pv_main_last_kwh": self._pv_main_last_kwh,
                    "pv_main_end_kwh": self._pv_main_end_kwh,
                    "pv_hold_deadline": (
                        self._pv_hold_deadline.isoformat()
                        if self._pv_hold_deadline is not None
                        else None
                    ),
                }
            )
            self._stats_dirty = False
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Stats konnten nicht gesichert werden: %s", err)


    def set_debug_enabled(self, enabled: bool) -> None:
        """Toggle the in-memory debug ring buffer (panel / switch.e3dc_maestro_debug)."""
        if enabled:
            self.debug_enabled = True
            self._log("Debug-Logging aktiviert")
        else:
            if self.debug_enabled:
                self._log("Debug-Logging deaktiviert")
            self.debug_enabled = False

    def _log(self, msg: str) -> None:
        ts = dt_util.now().strftime("%H:%M:%S")
        line = f"{ts} {msg}"
        _LOGGER.debug(line)
        if self.debug_enabled:
            self.debug_log.append(line)
