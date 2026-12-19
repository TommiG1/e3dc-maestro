"""Tests for Assist service, intent, and sentence installer."""
from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import yaml

from custom_components.e3dc_maestro.control_engine import decide
from custom_components.e3dc_maestro.warum import build_warum_payload
from test_decide_golden_master import _golden_cases


def _golden(case_id: str):
    return next(c for c in _golden_cases() if c.case_id == case_id)


class _IntentResponse:
    def __init__(self, language: str) -> None:
        self.language = language
        self.speech: dict = {}
        self.response_type = None
        self.error_code = None

    def async_set_speech(self, speech: str, speech_type: str = "plain", extra_data=None) -> None:
        self.speech[speech_type] = {"speech": speech, "extra_data": extra_data}

    def async_set_error(self, code, message: str) -> None:
        self.error_code = code
        self.async_set_speech(message)


class _Intent:
    def __init__(self, hass, *, language: str = "de", topic: str | None = None) -> None:
        self.hass = hass
        self.language = language
        self.slots = {"topic": {"value": topic}} if topic else {}

    def create_response(self) -> _IntentResponse:
        return _IntentResponse(self.language)


class _IntentResponseType:
    QUERY_ANSWER = "query_answer"


class _IntentResponseErrorCode:
    FAILED_TO_HANDLE = "failed_to_handle"


class _IntentHandler:
    intent_type: str = ""
    platforms = None
    description = None

    @property
    def slot_schema(self):
        return None

    async def async_handle(self, intent_obj):
        raise NotImplementedError


def _install_intent_stubs() -> None:
    intent_mod = sys.modules.setdefault("homeassistant.helpers.intent", sys.modules["homeassistant.helpers"])
    intent_mod.Intent = _Intent
    intent_mod.IntentHandler = _IntentHandler
    intent_mod.IntentResponse = _IntentResponse
    intent_mod.IntentResponseType = _IntentResponseType
    intent_mod.IntentResponseErrorCode = _IntentResponseErrorCode
    intent_mod.async_register = lambda hass, handler: hass._registered_intents.append(handler)
    intent_mod.async_remove = lambda hass, intent_type: None


_install_intent_stubs()

from custom_components.e3dc_maestro import assist  # noqa: E402


class _Services:
    def __init__(self) -> None:
        self._has: set[tuple[str, str]] = set()
        self.calls: list[tuple[str, str]] = []
        self.registered: list[tuple[str, str]] = {}

    def has_service(self, domain: str, service: str) -> bool:
        return (domain, service) in self._has

    def async_register(self, domain, service, handler, **kwargs) -> None:
        self.registered[(domain, service)] = handler

    def async_remove(self, domain: str, service: str) -> None:
        self.registered.pop((domain, service), None)

    async def async_call(self, domain: str, service: str) -> None:
        self.calls.append((domain, service))


def _coord_from_golden(case_id: str):
    c = _golden(case_id)
    decision = decide(c.state, c.params, c.now, **c.kwargs)
    payload = build_warum_payload(
        decision=decision,
        state=c.state,
        params=c.params,
        now=c.now,
        decide_kwargs=c.kwargs,
        short_explanation="Kurz aus Coordinator",
    )
    return SimpleNamespace(
        data={"state": c.state},
        _active_params=c.params,
        last_decision=decision,
        _action_history=[],
        _hp_last_explanation=None,
        _hp_history=[],
        price_plan=None,
        _last_decide_kwargs=c.kwargs,
        _params=c.params,
        _hp_last_change=None,
        regelung_aktiv=True,
        grid_outage_active=False,
        stats={},
    ), payload


def _hass(coordinator=None, *, config_dir: str, language: str = "de"):
    entry = SimpleNamespace(entry_id="e1", state="loaded")
    domain_data = {"e1": coordinator} if coordinator is not None else {}
    return SimpleNamespace(
        config=SimpleNamespace(language=language, config_dir=config_dir),
        config_entries=SimpleNamespace(
            async_entries=lambda _domain: [entry],
        ),
        data={"e3dc_maestro": domain_data, assist._ASSIST_FLAG: False},
        services=_Services(),
        async_add_executor_job=lambda func, *a: asyncio.get_event_loop().run_until_complete(
            asyncio.to_thread(func, *a)
        )
        if False
        else None,
        _registered_intents=[],
    )


@pytest.fixture
def hass_with_coord(tmp_path):
    coord, _ = _coord_from_golden("emergency_below_threshold")
    hass = _hass(coord, config_dir=str(tmp_path))
    hass.async_add_executor_job = lambda func, *a: asyncio.to_thread(func, *a)
    return hass, coord


@pytest.mark.asyncio
async def test_explain_service_response(hass_with_coord):
    hass, _coord = hass_with_coord
    call = SimpleNamespace(data={"topic": "current", "lang": "de"})
    body = await assist.async_handle_explain(hass, call)
    assert "speech" in body
    assert body["topic"] == "current"
    assert body["headline"]
    assert isinstance(body["bullets"], list)
    assert body["phase"] == "emergency"


@pytest.mark.asyncio
async def test_explain_service_not_loaded(tmp_path):
    hass = _hass(None, config_dir=str(tmp_path))
    call = SimpleNamespace(data={})
    with pytest.raises(Exception):
        await assist.async_handle_explain(hass, call)


@pytest.mark.asyncio
async def test_intent_handler_sets_speech(hass_with_coord):
    hass, _coord = hass_with_coord
    handler = assist.E3dcMaestroWarumHandler()
    intent_obj = _Intent(hass, language="de", topic="no_grid_charge")
    response = await handler.async_handle(intent_obj)
    assert response.speech["plain"]["speech"]
    from homeassistant.helpers import intent as ha_intent

    assert response.response_type == ha_intent.IntentResponseType.QUERY_ANSWER


def test_sentences_document_parses():
    doc = assist.sentences_document("de")
    parsed = yaml.safe_load(yaml.safe_dump(doc, allow_unicode=True))
    assert parsed["language"] == "de"
    assert assist.INTENT_TYPE in parsed["intents"]
    data = parsed["intents"][assist.INTENT_TYPE]["data"]
    topics = {item["slots"]["topic"] for item in data}
    assert "no_grid_charge" in topics
    assert "current" in topics


@pytest.mark.asyncio
async def test_install_sentences_writes_files(hass_with_coord, tmp_path):
    hass, _ = hass_with_coord
    hass.services._has.add(("conversation", "reload"))
    result = await assist.async_install_sentences(hass)
    assert result["installed"]["de"] is True
    assert result["installed"]["en"] is True
    de_path = tmp_path / "custom_sentences" / "de" / "e3dc_maestro.yaml"
    assert de_path.is_file()
    assert "E3DC Maestro" in de_path.read_text(encoding="utf-8")
    assert hass.services.calls == [("conversation", "reload")]
    parsed = yaml.safe_load(de_path.read_text(encoding="utf-8").split("\n", 1)[1])
    assert assist.INTENT_TYPE in parsed["intents"]


def test_sentences_status(hass_with_coord, tmp_path):
    hass, _ = hass_with_coord
    status = assist.async_sentences_status(hass)
    assert status["installed"]["de"] is False
    (tmp_path / "custom_sentences" / "de").mkdir(parents=True)
    (tmp_path / "custom_sentences" / "de" / "e3dc_maestro.yaml").write_text("x", encoding="utf-8")
    status = assist.async_sentences_status(hass)
    assert status["installed"]["de"] is True


@pytest.mark.asyncio
async def test_ws_assist_sentences_status_after_install(hass_with_coord):
    from custom_components.e3dc_maestro import panel

    hass, _ = hass_with_coord
    hass.services._has.add(("conversation", "reload"))
    await assist.async_install_sentences(hass)
    sent: list = []

    class _Conn:
        def send_result(self, _id, result):
            sent.append(result)

    panel._ws_assist_sentences_status(hass, _Conn(), {"id": 1})
    assert sent[-1]["installed"]["de"] is True
    assert sent[-1]["paths"]["de"].endswith("custom_sentences/de/e3dc_maestro.yaml")