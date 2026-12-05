"""Debug dump as a plain HTTP download.

The companion apps cannot save blob URLs, so the panel opens this view through a
signed path instead of building the file in the browser.
"""
from __future__ import annotations

import json
from http import HTTPStatus

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.json import JSONEncoder
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .support_dump import build_support_dump

DEBUG_DUMP_URL = f"/api/{DOMAIN}/debug_dump"


def debug_dump_filename() -> str:
    return f"maestro-debug-{dt_util.utcnow().strftime('%Y-%m-%d-%H-%M-%S')}.json"


class DebugDumpView(HomeAssistantView):
    url = DEBUG_DUMP_URL
    name = f"api:{DOMAIN}:debug_dump"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            return self.json_message("Admin required", HTTPStatus.UNAUTHORIZED)
        hass = request.app[KEY_HASS]
        entries = hass.config_entries.async_entries(DOMAIN)
        entry = next((item for item in entries if item.state == ConfigEntryState.LOADED), None)
        if entry is None:
            return self.json_message("Maestro is not loaded", HTTPStatus.NOT_FOUND)
        coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
        dump = build_support_dump(hass, entry, coordinator)
        return web.Response(
            text=json.dumps(dump, indent=2, ensure_ascii=False, cls=JSONEncoder) + "\n",
            content_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{debug_dump_filename()}"'},
        )
