"""Home Assistant Assist: Warum explanations via service and intent."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol
import yaml

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, intent
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .warum import (
    WARUM_LANGS,
    WARUM_TOPICS,
    build_warum_payload,
    decide_kwargs_from_coordinator,
    price_plan_info_from_snapshot,
    speech_text,
)

_LOGGER = logging.getLogger(__name__)

_ASSIST_FLAG = f"{DOMAIN}_assist_registered"
INTENT_TYPE = "E3dcMaestroWarum"

EXPLAIN_SCHEMA = vol.Schema(
    {
        vol.Optional("topic", default="current"): vol.In(WARUM_TOPICS),
        vol.Optional("lang"): vol.In(WARUM_LANGS),
    }
)

_SENTENCE_HEADER = (
    "# Created by E3DC Maestro. Reinstalled from the Maestro panel (overwritten on reinstall).\n"
)

_SENTENCE_SPECS: dict[str, list[dict[str, Any]]] = {
    "de": [
        {
            "topic": "current",
            "sentences": [
                "was macht Maestro [gerade]",
                "was macht [der] Akku [gerade]",
                "warum lädt [der] Akku [gerade]",
                "warum entlädt [der] Akku [gerade]",
                "was macht der Speicher gerade",
                "was macht die Batterie gerade",
            ],
        },
        {
            "topic": "no_discharge",
            "sentences": [
                "warum entlädt [der] Akku nicht",
                "warum entlädt der Speicher nicht",
                "warum entlädt die Batterie nicht",
            ],
        },
        {
            "topic": "no_charge",
            "sentences": [
                "warum lädt [der] Akku nicht",
                "warum lädt der Speicher nicht",
                "warum lädt die Batterie nicht",
            ],
        },
        {
            "topic": "no_grid_charge",
            "sentences": [
                "warum lädt [der|die] (Akku|Speicher|Batterie) aus dem Netz",
                "warum nimmt der Akku Strom aus dem Netz",
                "warum wird der Speicher aus dem Netz geladen",
            ],
        },
        {
            "topic": "feed_in",
            "sentences": [
                "warum speist [die Anlage] nicht ein",
                "warum wird nicht eingespeist",
                "warum ist das Einspeiselimit aktiv",
            ],
        },
        {
            "topic": "price_plan",
            "sentences": [
                "was plant [der] Preisplan",
                "was macht der Preisplan",
                "was plant Maestro mit dem Tarif",
            ],
        },
        {
            "topic": "wallbox",
            "sentences": [
                "warum lädt [das Auto|die Wallbox] nicht",
                "warum lädt die Wallbox nicht",
                "warum wird das Auto nicht geladen",
            ],
        },
        {
            "topic": "heat_pump",
            "sentences": [
                "warum läuft die Wärmepumpe nicht",
                "warum schaltet Maestro die Wärmepumpe nicht",
                "was macht die Wärmepumpe mit dem Überschuss",
            ],
        },
    ],
    "en": [
        {
            "topic": "current",
            "sentences": [
                "what is Maestro doing [now]",
                "what is the battery doing [now]",
                "why is the battery charging [now]",
                "why is the battery discharging [now]",
                "what is the storage doing now",
            ],
        },
        {
            "topic": "no_discharge",
            "sentences": [
                "why is the battery not discharging",
                "why is the storage not discharging",
            ],
        },
        {
            "topic": "no_charge",
            "sentences": [
                "why is the battery not charging",
                "why is the storage not charging",
            ],
        },
        {
            "topic": "no_grid_charge",
            "sentences": [
                "why is the battery charging from the grid",
                "why is the storage taking power from the grid",
                "why is the battery drawing from the grid",
            ],
        },
        {
            "topic": "feed_in",
            "sentences": [
                "why is the system not feeding in",
                "why is feed in limited",
                "why is export limited",
            ],
        },
        {
            "topic": "price_plan",
            "sentences": [
                "what is the price plan doing",
                "what does the tariff plan",
                "what is Maestro planning for the tariff",
            ],
        },
        {
            "topic": "wallbox",
            "sentences": [
                "why is the car not charging",
                "why is the wallbox not charging",
                "why is the ev not charging",
            ],
        },
        {
            "topic": "heat_pump",
            "sentences": [
                "why is the heat pump not running",
                "why is Maestro not switching the heat pump",
                "what is the heat pump doing with surplus",
            ],
        },
    ],
}


def _default_lang(hass: HomeAssistant) -> str:
    lang = getattr(hass.config, "language", None) or "de"
    base = str(lang).split("-", 1)[0].lower()
    return base if base in WARUM_LANGS else "de"


def loaded_coordinator(hass: HomeAssistant) -> Any | None:
    """Return the coordinator for the loaded Maestro config entry, if any."""
    entries = hass.config_entries.async_entries(DOMAIN)
    entry = next((item for item in entries if item.state == ConfigEntryState.LOADED), None)
    if entry is None:
        return None
    return hass.data.get(DOMAIN, {}).get(entry.entry_id)


def build_live_warum_payload(
    coordinator: Any,
    *,
    topic: str | None = None,
    lang: str = "de",
    why_not_phase: str | None = None,
    what_if_params: dict[str, Any] | None = None,
    what_if_state: dict[str, Any] | None = None,
    lookback_at: str | None = None,
) -> dict[str, Any]:
    """Collect coordinator state and build the Warum websocket payload."""
    from .explanation import decision_explanation

    data = getattr(coordinator, "data", None) or {}
    state = data.get("state") if isinstance(data, dict) else None
    params = None
    try:
        params = coordinator._active_params  # noqa: SLF001 — same mirror as panel websocket
    except Exception:  # noqa: BLE001
        params = getattr(coordinator, "_params", None)

    now = dt_util.now()
    log = getattr(coordinator, "decision_history", None)
    history = log() if callable(log) else list(getattr(coordinator, "_action_history", []) or [])
    hp_explanation = getattr(coordinator, "_hp_last_explanation", None)
    hp_history = list(getattr(coordinator, "_hp_history", []) or [])
    price_plan_info = price_plan_info_from_snapshot(
        getattr(coordinator, "price_plan", None),
        params,
    )
    short = decision_explanation(coordinator)

    return build_warum_payload(
        decision=getattr(coordinator, "last_decision", None),
        state=state,
        params=params,
        now=now,
        decide_kwargs=decide_kwargs_from_coordinator(coordinator),
        short_explanation=short,
        why_not_phase=why_not_phase,
        what_if_params=what_if_params,
        what_if_state=what_if_state,
        hp_explanation=hp_explanation if isinstance(hp_explanation, str) else None,
        hp_history=hp_history,
        price_plan_info=price_plan_info,
        lookback_at=lookback_at,
        action_history=history,
        topic=topic,
        lang=lang,
    )


def explain_from_payload(payload: dict[str, Any], lang: str) -> dict[str, Any]:
    """Service/intent response body from a Warum payload."""
    answer = payload.get("answer") or {}
    bullets = [
        str(item["text"])
        for item in answer.get("bullets") or []
        if isinstance(item, dict) and item.get("text")
    ]
    lang = lang if lang in WARUM_LANGS else "de"
    return {
        "speech": speech_text(answer, lang),
        "headline": str(answer.get("headline") or ""),
        "bullets": bullets,
        "phase": payload.get("phase"),
        "topic": str(answer.get("topic") or payload.get("topic") or "current"),
    }


async def async_handle_explain(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Service ``e3dc_maestro.explain``."""
    coordinator = loaded_coordinator(hass)
    if coordinator is None:
        raise HomeAssistantError("E3DC Maestro is not loaded")

    lang = call.data.get("lang") or _default_lang(hass)
    topic = call.data.get("topic", "current")
    payload = build_live_warum_payload(coordinator, topic=topic, lang=lang)
    return explain_from_payload(payload, lang)


class E3dcMaestroWarumHandler(intent.IntentHandler):
    """Answer why Maestro controls the battery or wallbox a certain way."""

    intent_type = INTENT_TYPE
    platforms = None
    description = (
        "Explain E3DC Maestro's current control decision in plain language: why the "
        "battery charges or discharges, uses grid power, limits feed-in, follows the "
        "price plan, or why the wallbox or heat pump is on or off. Use slot topic to "
        "narrow the question (current, no_grid_charge, no_charge, no_discharge, "
        "feed_in, price_plan, wallbox, heat_pump)."
    )

    @property
    def slot_schema(self) -> dict[str, Any]:
        return {"topic": cv.string}

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        hass = intent_obj.hass
        coordinator = loaded_coordinator(hass)
        response = intent_obj.create_response()
        if coordinator is None:
            lang = intent_obj.language if intent_obj.language in WARUM_LANGS else "de"
            msg = (
                "E3DC Maestro ist nicht geladen."
                if lang == "de"
                else "E3DC Maestro is not loaded."
            )
            response.async_set_error(intent.IntentResponseErrorCode.FAILED_TO_HANDLE, msg)
            return response

        raw_topic = (intent_obj.slots.get("topic") or {}).get("value")
        topic = raw_topic if raw_topic in WARUM_TOPICS else "current"
        lang = intent_obj.language if intent_obj.language in WARUM_LANGS else _default_lang(hass)

        payload = build_live_warum_payload(coordinator, topic=topic, lang=lang)
        body = explain_from_payload(payload, lang)
        response.response_type = intent.IntentResponseType.QUERY_ANSWER
        response.async_set_speech(body["speech"])
        return response


def sentences_document(lang: str) -> dict[str, Any]:
    """Build the custom_sentences YAML structure for ``lang``."""
    lang = lang if lang in _SENTENCE_SPECS else "de"
    data: list[dict[str, Any]] = []
    for spec in _SENTENCE_SPECS[lang]:
        data.append(
            {
                "sentences": spec["sentences"],
                "slots": {"topic": spec["topic"]},
            }
        )
    return {"language": lang, "intents": {INTENT_TYPE: {"data": data}}}


def _sentence_path(config_dir: str | Path, lang: str) -> Path:
    return Path(config_dir) / "custom_sentences" / lang / "e3dc_maestro.yaml"


def _write_sentence_file(config_dir: str, lang: str) -> Path:
    path = _sentence_path(config_dir, lang)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = sentences_document(lang)
    content = _SENTENCE_HEADER + yaml.safe_dump(
        doc, allow_unicode=True, sort_keys=False, width=120
    )
    path.write_text(content, encoding="utf-8")
    return path


def sentences_installed(config_dir: str | Path) -> dict[str, bool]:
    """Whether each language file exists on disk."""
    return {lang: _sentence_path(config_dir, lang).is_file() for lang in WARUM_LANGS}


@callback
def async_sentences_status(hass: HomeAssistant) -> dict[str, Any]:
    """Installed yes/no per language for the panel."""
    config_dir = hass.config.config_dir
    installed = sentences_installed(config_dir)
    return {
        "installed": installed,
        "languages": list(WARUM_LANGS),
        "paths": {lang: str(_sentence_path(config_dir, lang)) for lang in WARUM_LANGS},
    }


async def async_install_sentences(hass: HomeAssistant) -> dict[str, Any]:
    """Write custom sentence files and reload the conversation agent."""
    config_dir = hass.config.config_dir

    def _write_all() -> dict[str, str]:
        return {
            lang: str(_write_sentence_file(config_dir, lang)) for lang in WARUM_LANGS
        }

    paths = await hass.async_add_executor_job(_write_all)
    if hass.services.has_service("conversation", "reload"):
        await hass.services.async_call("conversation", "reload")
    return {"paths": paths, **async_sentences_status(hass)}


async def async_setup_assist(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Register explain service and Warum intent (once per Home Assistant)."""
    if hass.data.get(_ASSIST_FLAG):
        return

    async def explain_handler(call: ServiceCall) -> dict[str, Any]:
        return await async_handle_explain(hass, call)

    hass.services.async_register(
        DOMAIN,
        "explain",
        explain_handler,
        schema=EXPLAIN_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    intent.async_register(hass, E3dcMaestroWarumHandler())
    hass.data[_ASSIST_FLAG] = True

    def _unload_service() -> None:
        hass.services.async_remove(DOMAIN, "explain")
        remove_intent = getattr(intent, "async_remove", None)
        if callable(remove_intent):
            remove_intent(hass, INTENT_TYPE)
        hass.data.pop(_ASSIST_FLAG, None)

    entry.async_on_unload(_unload_service)


async def async_unload_assist(hass: HomeAssistant) -> None:
    """Remove Assist hooks when the last config entry is gone."""
    if not hass.data.get(_ASSIST_FLAG):
        return
    hass.services.async_remove(DOMAIN, "explain")
    remove_intent = getattr(intent, "async_remove", None)
    if callable(remove_intent):
        remove_intent(hass, INTENT_TYPE)
    hass.data.pop(_ASSIST_FLAG, None)