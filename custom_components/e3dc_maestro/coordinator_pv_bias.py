"""PV forecast bias recording and correction (coordinator mixin)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from homeassistant.helpers.storage import Store

from .const import (
    CONF_PV_BIAS_CORRECTION_ENABLED,
    DEFAULT_PV_BIAS_CORRECTION_ENABLED,
    DOMAIN,
)
from .control_engine import _feed_in_limit_w
from .price_plan_runner import profile_w_at
from .pv_bias import (
    HourAccumulator,
    accuracy,
    add_sample,
    distinct_days,
    hour_sample_from_accumulator,
    hourly_factors,
    pooled_display_factor,
    prune,
    scale_profile,
    weighted_factor,
)
from .pv_snow import snow_active

if TYPE_CHECKING:
    pass

_LOGGER = logging.getLogger(__name__)


class CoordinatorPvBiasMixin:
    @property
    def pv_bias_factor_state(self) -> float | None:
        from homeassistant.util import dt as dt_util

        return self._pv_bias_sensor_state(dt_util.now())

    def _init_pv_bias(self, hass: Any, entry_id: str) -> None:
        self._pv_bias_store: Store = Store(
            hass, version=1, key=f"{DOMAIN}.pv_bias.{entry_id}"
        )
        self._pv_bias_samples: list[dict[str, Any]] = []
        self._pv_bias_factors: list[float] = [1.0] * 24
        self._pv_bias_acc: HourAccumulator | None = None
        self._pv_bias_loaded: bool = False
        self._pv_bias_dirty: bool = False

    def pv_bias_correction_enabled(self) -> bool:
        entry = getattr(self, "entry", None)
        if entry is None:
            return False
        return bool(
            entry.options.get(
                CONF_PV_BIAS_CORRECTION_ENABLED, DEFAULT_PV_BIAS_CORRECTION_ENABLED
            )
        )

    def pv_bias_correction_applied(self) -> bool:
        return self.pv_bias_correction_enabled() and not snow_active(self.entry.options)

    def _pv_bias_maybe_scale(
        self, profile: list[float] | None, *, raw: bool
    ) -> list[float] | None:
        if profile is None or raw:
            return profile
        if not self.pv_bias_correction_applied():
            return profile
        factors = getattr(self, "_pv_bias_factors", None)
        if not factors:
            return profile
        return scale_profile(profile, factors)

    async def _async_load_pv_bias(self) -> None:
        try:
            data = await self._pv_bias_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("PV-Bias konnte nicht geladen werden: %s", err)
            return
        if not isinstance(data, dict):
            return
        samples = data.get("samples")
        if isinstance(samples, list):
            self._pv_bias_samples = [s for s in samples if isinstance(s, dict)]
        now_utc = datetime.now(timezone.utc)
        self._pv_bias_samples = prune(self._pv_bias_samples, now_utc)
        self._pv_bias_factors = hourly_factors(self._pv_bias_samples, now_utc)

    async def _async_save_pv_bias(self) -> None:
        try:
            await self._pv_bias_store.async_save({"samples": self._pv_bias_samples})
            self._pv_bias_dirty = False
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("PV-Bias konnte nicht gesichert werden: %s", err)

    def _schedule_pv_bias_save(self) -> None:
        self._pv_bias_dirty = True
        self._create_background_task(self._async_save_pv_bias(), "e3dc_maestro_pv_bias_save")

    def _tick_pv_bias(self, state_data: Any, now: datetime) -> None:
        now_utc = now.astimezone(timezone.utc)
        profile = self._read_pv_forecast_profile(
            now, 0, ignore_enabled=True, raw=True
        )
        forecast_w = profile_w_at(profile, now)
        pv_w = (
            state_data.pv_power_instant
            if state_data.pv_power_instant is not None
            else state_data.pv_power
        )
        if pv_w is None:
            pv_w = 0.0
        excluded = snow_active(self.entry.options)
        if not excluded:
            limit = _feed_in_limit_w(self._params)
            grid = state_data.grid_power or 0.0
            if limit > 0 and grid >= 0.9 * limit:
                excluded = True
        interval = self.update_interval
        dt_s = interval.total_seconds() if interval is not None else 0.0
        finished, self._pv_bias_acc = add_sample(
            self._pv_bias_acc,
            now_utc=now_utc,
            dt_s=dt_s,
            pv_w=float(pv_w),
            forecast_w=float(forecast_w),
            excluded=excluded,
        )
        if finished is None:
            return
        sample = hour_sample_from_accumulator(finished)
        if sample is None:
            return
        self._pv_bias_samples.append(sample)
        self._pv_bias_samples = prune(self._pv_bias_samples, now_utc)
        self._pv_bias_factors = hourly_factors(self._pv_bias_samples, now_utc)
        self._schedule_pv_bias_save()

    def _pv_bias_sensor_state(self, now: datetime) -> float | None:
        return pooled_display_factor(
            getattr(self, "_pv_bias_samples", []),
            now.astimezone(timezone.utc),
        )

    def _pv_bias_sensor_attrs(self, now: datetime) -> dict[str, Any]:
        samples = getattr(self, "_pv_bias_samples", [])
        now_utc = now.astimezone(timezone.utc)
        factors = getattr(self, "_pv_bias_factors", [1.0] * 24)
        acc = accuracy(samples, now_utc)
        hourly = {f"{h:02d}": round(factors[h], 2) for h in range(24)}
        return {
            "hourly_factors": hourly,
            "samples": len(samples),
            "days": distinct_days(samples),
            "wape_raw": acc.get("wape_raw"),
            "wape_corrected": acc.get("wape_corrected"),
            "applied": self.pv_bias_correction_applied(),
        }

    def _apply_pv_bias_scalars(
        self,
        *,
        now: datetime,
        forecast: float | None,
        forecast_p10: float | None,
        tomorrow_pv: float | None,
        today_pv_kwh: float | None,
    ) -> tuple[float | None, float | None, float | None, float | None]:
        if not self.pv_bias_correction_applied():
            return forecast, forecast_p10, tomorrow_pv, today_pv_kwh
        factors = getattr(self, "_pv_bias_factors", None) or [1.0] * 24
        now_utc = now.astimezone(timezone.utc)
        today_raw = self._read_pv_forecast_profile(
            now, 0, ignore_enabled=True, raw=True
        )
        tom_raw = self._read_pv_forecast_profile(now, 1, ignore_enabled=True, raw=True)
        wf_rest = weighted_factor(today_raw, factors, from_utc=now_utc)
        wf_today = weighted_factor(today_raw, factors)
        wf_tom = weighted_factor(tom_raw, factors)
        if forecast is not None:
            forecast = forecast * wf_rest
        if forecast_p10 is not None:
            forecast_p10 = forecast_p10 * wf_rest
        if tomorrow_pv is not None:
            tomorrow_pv = tomorrow_pv * wf_tom
        if today_pv_kwh is not None:
            today_pv_kwh = today_pv_kwh * wf_today
        return forecast, forecast_p10, tomorrow_pv, today_pv_kwh