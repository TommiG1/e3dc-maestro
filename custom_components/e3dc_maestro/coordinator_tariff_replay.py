"""Tarif-Zeitmaschine: coordinator state, persistence, and background runs."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .battery_sizing import SizingDataLoader
from .const import (
    CONF_FEED_IN_PRICE,
    CONF_FIXED_BUY_PRICE,
    CONF_PRICE_SENSOR,
    CONF_TARIFF_MODE,
    DEFAULT_FIXED_BUY_PRICE,
    DOMAIN,
    TARIFF_MODE_DYNAMIC,
)
from .control_engine import reserve_floor_soc
from .grid_charge_strategy import plan_tuning
from .modul3 import Modul3Profile, parse_modul3_profile
from .octopus_germany_prices import includes_grid_fee
from .price_plan_runner import PV_SAFETY_FACTOR
from .spot_history import (
    async_ensure_range,
    async_load_cached,
    async_price_sensor_history,
    bidding_zone_for_country,
    missing_days,
)
from .tariff_replay import (
    KIND_DYNAMIC,
    KIND_FIXED,
    BatterySpec,
    TariffSpec,
    run_comparison,
)

_LOGGER = logging.getLogger(__name__)

STATUS_SPOT_NEEDED = "spot_needed"
_PROGRESS_LOAD = "loading_data"
_PROGRESS_SPOT = "fetching_spot"
_PROGRESS_COMPARE = "comparing"
_MIN_ACTUAL_PRICE_RATIO = 0.5
_DEFAULT_VAT_PERCENT = 19.0
_REPLAY_DAYS = 365
UTC = timezone.utc

class TariffReplayValidationError(ValueError):
    """Invalid tariff replay websocket payload."""


def _finite_float(value: Any, label: str, low: float, high: float) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as err:
        raise TariffReplayValidationError(f"{label} must be a number") from err
    if not low <= out <= high:
        raise TariffReplayValidationError(f"{label} out of range")
    return out


def _validate_candidate(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise TariffReplayValidationError("candidate must be an object")
    key = str(raw.get("key") or "").strip()
    name = str(raw.get("name") or "").strip()
    if not key or len(key) > 32:
        raise TariffReplayValidationError("invalid candidate key")
    if not name:
        name = key
    if len(name) > 40:
        raise TariffReplayValidationError("invalid candidate name")
    kind = str(raw.get("kind") or KIND_FIXED)
    if kind not in (KIND_FIXED, KIND_DYNAMIC):
        raise TariffReplayValidationError("invalid candidate kind")
    out: dict[str, Any] = {
        "key": key,
        "name": name,
        "kind": kind,
        "base_fee_eur_month": _finite_float(raw.get("base_fee_eur_month", 0.0), "base_fee_eur_month", 0.0, 100.0),
        "modul3": bool(raw.get("modul3")),
    }
    if kind == KIND_FIXED:
        out["energy_price_eur_kwh"] = _finite_float(
            raw.get("energy_price_eur_kwh", 0.0), "energy_price_eur_kwh", 0.0, 2.0
        )
    else:
        out["markup_eur_kwh"] = _finite_float(
            raw.get("markup_eur_kwh", 0.0), "markup_eur_kwh", 0.0, 2.0
        )
    if raw.get("feed_in_price_eur_kwh") is not None:
        out["feed_in_price_eur_kwh"] = _finite_float(
            raw.get("feed_in_price_eur_kwh"), "feed_in_price_eur_kwh", 0.0, 2.0
        )
    return out


def validate_tariff_replay_run(msg: dict[str, Any]) -> dict[str, Any]:
    """Validate websocket ``tariff_replay_run`` payload."""
    data = dict(msg)
    raw = data.get("candidates", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise TariffReplayValidationError("candidates must be a list")
    if len(raw) > 3:
        raise TariffReplayValidationError("at most 3 candidates")
    candidates = [_validate_candidate(item) for item in raw]
    return {
        "candidates": candidates,
        "base_fee_current": _finite_float(data.get("base_fee_current", 0.0), "base_fee_current", 0.0, 100.0),
        "markup_current_eur_kwh": _finite_float(
            data.get("markup_current_eur_kwh", 0.0), "markup_current_eur_kwh", 0.0, 2.0
        ),
        "fetch_spot": bool(data.get("fetch_spot", False)),
    }


def _vat_percent_from_options(options: dict[str, Any]) -> float:
    profile = parse_modul3_profile(options)
    mode = profile.vat
    if mode == "de":
        return _DEFAULT_VAT_PERCENT
    if mode == "custom":
        return max(0.0, float(profile.vat_percent))
    return _DEFAULT_VAT_PERCENT


def spot_cache_coverage_days(cached: dict[datetime, float], tz: ZoneInfo) -> float:
    """Approximate span of cached spot data in local calendar days."""
    if not cached:
        return 0.0
    local_days = {h.astimezone(tz).date() for h in cached}
    return float(len(local_days))


def needs_spot_fetch(
    cached: dict[datetime, float],
    start: date,
    end: date,
    tz: ZoneInfo,
) -> bool:
    """True when any day in the range lacks enough hourly spot values."""
    return bool(missing_days(cached, start, end, tz))


def actual_prices_sufficient(
    actual: dict[datetime, float],
    hours: list[datetime],
) -> bool:
    if not hours:
        return False
    present = sum(1 for h in hours if actual.get(h.astimezone(UTC).replace(minute=0, second=0, microsecond=0)) is not None)
    return present >= len(hours) * _MIN_ACTUAL_PRICE_RATIO


def candidate_to_spec(raw: dict[str, Any], feed_in_default: float, vat_percent: float) -> TariffSpec:
    feed_in = raw.get("feed_in_price_eur_kwh")
    if feed_in is None:
        feed_in = feed_in_default
    return TariffSpec(
        key=str(raw["key"]),
        name=str(raw["name"]),
        kind=str(raw["kind"]),
        energy_price_eur_kwh=float(raw.get("energy_price_eur_kwh") or 0.0),
        markup_eur_kwh=float(raw.get("markup_eur_kwh") or 0.0),
        vat_percent=vat_percent,
        base_fee_eur_month=float(raw.get("base_fee_eur_month") or 0.0),
        feed_in_price_eur_kwh=float(feed_in),
        modul3=bool(raw.get("modul3")),
        use_actual_prices=False,
    )


def current_tariff_summary(
    options: dict[str, Any],
    *,
    base_fee: float,
    markup_fallback: float,
) -> dict[str, Any]:
    """Read-only summary for the panel."""
    mode = str(options.get(CONF_TARIFF_MODE) or TARIFF_MODE_DYNAMIC)
    profile = parse_modul3_profile(options)
    modul3_on = profile.enabled
    feed_in = float(options.get(CONF_FEED_IN_PRICE, 0.08))
    sensor = options.get(CONF_PRICE_SENSOR)
    if mode != TARIFF_MODE_DYNAMIC:
        return {
            "key": "current",
            "name": "Aktuell",
            "kind": KIND_FIXED,
            "energy_price_eur_kwh": float(options.get(CONF_FIXED_BUY_PRICE, DEFAULT_FIXED_BUY_PRICE)),
            "base_fee_eur_month": base_fee,
            "feed_in_price_eur_kwh": feed_in,
            "modul3": modul3_on,
            "price_sensor": sensor,
            "use_actual_prices": False,
        }
    return {
        "key": "current",
        "name": "Aktuell",
        "kind": KIND_DYNAMIC,
        "markup_eur_kwh": markup_fallback,
        "base_fee_eur_month": base_fee,
        "feed_in_price_eur_kwh": feed_in,
        "modul3": modul3_on,
        "price_sensor": sensor,
        "use_actual_prices": True,
    }


def build_current_spec(
    options: dict[str, Any],
    *,
    base_fee: float,
    markup_fallback: float,
    use_actual: bool,
    vat_percent: float,
    actual_includes_grid_fee: bool = False,
) -> TariffSpec:
    summary = current_tariff_summary(
        options, base_fee=base_fee, markup_fallback=markup_fallback
    )
    feed_in = float(summary["feed_in_price_eur_kwh"])
    modul3 = bool(summary["modul3"])
    if summary["kind"] == KIND_FIXED:
        return TariffSpec(
            key="current",
            name="Aktuell",
            kind=KIND_FIXED,
            energy_price_eur_kwh=float(summary["energy_price_eur_kwh"]),
            base_fee_eur_month=base_fee,
            feed_in_price_eur_kwh=feed_in,
            modul3=modul3,
        )
    return TariffSpec(
        key="current",
        name="Aktuell",
        kind=KIND_DYNAMIC,
        markup_eur_kwh=markup_fallback,
        vat_percent=vat_percent,
        base_fee_eur_month=base_fee,
        feed_in_price_eur_kwh=feed_in,
        modul3=modul3 and not (use_actual and actual_includes_grid_fee),
        use_actual_prices=use_actual,
    )


class CoordinatorTariffReplayMixin:
    tariff_replay_result: dict[str, Any] | None = None
    tariff_replay_candidates: list[dict[str, Any]] = []
    tariff_replay_base_fee_current: float = 0.0
    tariff_replay_markup_current: float = 0.0
    tariff_replay_running: bool = False
    tariff_replay_progress: dict[str, Any] | None = None
    tariff_replay_error: str | None = None
    _tariff_replay_loaded: bool = False
    _tariff_replay_task: asyncio.Task[Any] | None = None

    def _init_tariff_replay(self, hass: Any, entry_id: str) -> None:
        self._tariff_replay_store: Store = Store(
            hass, version=1, key=f"{DOMAIN}.tariff_replay.{entry_id}"
        )

    def _tariff_replay_tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.hass.config.time_zone)
        except Exception:  # noqa: BLE001
            return ZoneInfo("Europe/Berlin")

    def _battery_spec_for_replay(self) -> BatterySpec:
        params = self._active_params
        data = getattr(self, "data", None) or {}
        state = data.get("state")
        now = dt_util.now()
        floor_pct = (
            reserve_floor_soc(state, params, now) if state is not None else float(params.charge_threshold)
        )
        tuning = plan_tuning(params)
        cap = max(float(params.battery_capacity_kwh), 0.1)
        if tuning.wear_eur_per_kwh is None:
            cycles = max(float(getattr(params, "battery_total_cycles", 5000.0)), 100.0)
            capex = max(float(getattr(params, "battery_capex_eur", 8000.0)), 0.0)
            wear = capex / (cycles * 2.0 * cap)
        else:
            wear = float(tuning.wear_eur_per_kwh)
        return BatterySpec(
            capacity_kwh=cap,
            floor_pct=float(floor_pct),
            ceiling_pct=float(params.price_plan_max_soc),
            max_charge_kw=max(float(params.max_charge_power), 100.0) / 1000.0,
            max_discharge_kw=max(float(params.inverter_power), 100.0) / 1000.0,
            efficiency=float(tuning.efficiency),
            wear_eur_per_kwh=float(wear),
            min_spread=float(tuning.min_spread),
            consumption_safety_factor=float(tuning.safety_factor),
            pv_factor=float(PV_SAFETY_FACTOR),
        )

    async def async_tariff_replay_get_payload(self) -> dict[str, Any]:
        opts = self.entry.options or {}
        tz = self._tariff_replay_tz()
        bzn = bidding_zone_for_country(self.hass.config.country)
        cached = await async_load_cached(self.hass, bzn)
        profile = parse_modul3_profile(opts)
        return {
            "result": self.tariff_replay_result,
            "candidates": list(self.tariff_replay_candidates),
            "current": current_tariff_summary(
                opts,
                base_fee=self.tariff_replay_base_fee_current,
                markup_fallback=self.tariff_replay_markup_current,
            ),
            "base_fee_current": self.tariff_replay_base_fee_current,
            "markup_current_eur_kwh": self.tariff_replay_markup_current,
            "running": self.tariff_replay_running,
            "progress": self.tariff_replay_progress,
            "error": self.tariff_replay_error,
            "spot_cache_days": spot_cache_coverage_days(cached, tz),
            "modul3_configured": profile.enabled,
        }

    async def async_tariff_replay_run(self, msg: dict[str, Any]) -> None:
        if self.tariff_replay_running:
            _LOGGER.warning("Tarif-Zeitmaschine: Lauf läuft bereits")
            return
        validated = validate_tariff_replay_run(msg)
        self.tariff_replay_candidates = list(validated["candidates"])
        self.tariff_replay_base_fee_current = float(validated["base_fee_current"])
        self.tariff_replay_markup_current = float(validated["markup_current_eur_kwh"])
        fetch_spot = bool(validated["fetch_spot"])
        await self._async_save_tariff_replay_prefs()
        self.tariff_replay_running = True
        self.tariff_replay_error = None
        self.tariff_replay_progress = {"phase": _PROGRESS_LOAD, "percent": 0}
        self.async_update_listeners()
        self._tariff_replay_task = self.hass.async_create_task(
            self._async_tariff_replay_worker(fetch_spot),
            name="e3dc_maestro_tariff_replay",
        )
        self._background_tasks.add(self._tariff_replay_task)
        self._tariff_replay_task.add_done_callback(self._background_tasks.discard)

    async def _async_tariff_replay_worker(self, fetch_spot: bool) -> None:
        try:
            result = await self._async_execute_tariff_replay(fetch_spot)
            if result is not None:
                self.tariff_replay_result = result
                await self._async_save_tariff_replay_prefs()
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Tarif-Zeitmaschine fehlgeschlagen: %s", err)
            self.tariff_replay_error = str(err)
        finally:
            self.tariff_replay_running = False
            self.tariff_replay_progress = None
            self._tariff_replay_task = None
            self.async_update_listeners()

    async def _async_execute_tariff_replay(self, fetch_spot: bool) -> dict[str, Any] | None:
        opts = self.entry.options or {}
        tz = self._tariff_replay_tz()
        bzn = bidding_zone_for_country(self.hass.config.country)
        vat = _vat_percent_from_options(opts)
        modul3: Modul3Profile | None = parse_modul3_profile(opts)
        feed_in_default = float(opts.get(CONF_FEED_IN_PRICE, 0.08))

        self.tariff_replay_progress = {"phase": _PROGRESS_LOAD, "percent": 5}
        self.async_update_listeners()
        loader = SizingDataLoader(self.hass, opts)
        records = await loader.load_hourly_records(_REPLAY_DAYS)
        if not records:
            self.tariff_replay_error = "no_history"
            return {"status": "too_little_data", "days_covered": 0.0}

        hours = sorted({r.timestamp for r in records})
        start_local = hours[0].astimezone(tz).date()
        end_local = hours[-1].astimezone(tz).date()

        sensor_id = opts.get(CONF_PRICE_SENSOR)
        actual_prices: dict[datetime, float] | None = None
        use_actual = False
        actual_includes_grid_fee = False
        if str(opts.get(CONF_TARIFF_MODE)) == TARIFF_MODE_DYNAMIC and isinstance(sensor_id, str) and sensor_id:
            start_utc = hours[0].astimezone(UTC)
            end_utc = hours[-1].astimezone(UTC) + timedelta(hours=1)
            actual = await async_price_sensor_history(self.hass, sensor_id, start_utc, end_utc)
            if actual_prices_sufficient(actual, hours):
                actual_prices = actual
                use_actual = True
                price_state = self.hass.states.get(sensor_id)
                actual_includes_grid_fee = price_state is not None and includes_grid_fee(
                    price_state.attributes
                )

        current = build_current_spec(
            opts,
            base_fee=self.tariff_replay_base_fee_current,
            markup_fallback=self.tariff_replay_markup_current,
            use_actual=use_actual,
            vat_percent=vat,
            actual_includes_grid_fee=actual_includes_grid_fee,
        )
        candidates = [
            candidate_to_spec(raw, feed_in_default, vat) for raw in self.tariff_replay_candidates
        ]
        tariffs = [current, *candidates]

        needs_spot = any(
            t.kind == KIND_DYNAMIC and not t.use_actual_prices for t in tariffs
        )
        spot_map: dict[datetime, float] = {}
        if needs_spot:
            cached = await async_load_cached(self.hass, bzn)
            if needs_spot_fetch(cached, start_local, end_local, tz):
                if not fetch_spot:
                    return {
                        "status": STATUS_SPOT_NEEDED,
                        "days_covered": len(records) / 24.0,
                    }
                def progress_cb(done: int, total: int) -> None:
                    pct = 10 + int(70 * min(done, total) / max(total, 1))
                    self.tariff_replay_progress = {
                        "phase": _PROGRESS_SPOT,
                        "percent": min(pct, 80),
                    }
                    self.hass.add_job(self.async_update_listeners)

                self.tariff_replay_progress = {"phase": _PROGRESS_SPOT, "percent": 10}
                self.async_update_listeners()
                spot_map = await async_ensure_range(
                    self.hass, bzn, start_local, end_local, progress_cb
                )
            else:
                spot_map = cached

        self.tariff_replay_progress = {"phase": _PROGRESS_COMPARE, "percent": 85}
        self.async_update_listeners()
        battery = self._battery_spec_for_replay()

        def _run() -> dict[str, Any]:
            comparison = run_comparison(
                records,
                tariffs,
                battery,
                spot_map,
                modul3,
                tz,
                actual_prices=actual_prices,
            )
            return comparison.to_dict()

        result = await self.hass.async_add_executor_job(_run)
        self.tariff_replay_progress = {"phase": _PROGRESS_COMPARE, "percent": 100}
        return result

    async def _async_load_tariff_replay(self) -> None:
        if self._tariff_replay_loaded:
            return
        self._tariff_replay_loaded = True
        try:
            data = await self._tariff_replay_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Tarif-Zeitmaschine: Laden fehlgeschlagen: %s", err)
            return
        if not isinstance(data, dict):
            return
        self.tariff_replay_result = data.get("result") if isinstance(data.get("result"), dict) else None
        raw_c = data.get("candidates")
        self.tariff_replay_candidates = list(raw_c) if isinstance(raw_c, list) else []
        try:
            self.tariff_replay_base_fee_current = float(data.get("base_fee_current") or 0.0)
        except (TypeError, ValueError):
            self.tariff_replay_base_fee_current = 0.0
        try:
            self.tariff_replay_markup_current = float(data.get("markup_current_eur_kwh") or 0.0)
        except (TypeError, ValueError):
            self.tariff_replay_markup_current = 0.0

    async def _async_save_tariff_replay_prefs(self) -> None:
        try:
            await self._tariff_replay_store.async_save(
                {
                    "result": self.tariff_replay_result,
                    "candidates": self.tariff_replay_candidates,
                    "base_fee_current": self.tariff_replay_base_fee_current,
                    "markup_current_eur_kwh": self.tariff_replay_markup_current,
                }
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Tarif-Zeitmaschine: Speichern fehlgeschlagen: %s", err)