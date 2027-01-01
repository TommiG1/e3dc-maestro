"""Druckseite der Servicefall-Mappe.

Die Companion-Apps können weder Blob-Adressen öffnen noch aus dem Panel drucken. Deshalb
liefert Home Assistant die fertige Seite über einen signierten Pfad, wie beim Debug-Download.
"""
from __future__ import annotations

from http import HTTPStatus

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView

from .const import DOMAIN


def service_case_path(doc_id: str) -> str:
    return f"/api/{DOMAIN}/service_case/{doc_id}"


class ServiceCaseView(HomeAssistantView):
    url = f"/api/{DOMAIN}/service_case/{{doc_id}}"
    name = f"api:{DOMAIN}:service_case"
    requires_auth = True

    async def get(self, request: web.Request, doc_id: str) -> web.Response:
        from .assist import loaded_coordinator

        if not request[KEY_HASS_USER].is_admin:
            return self.json_message("Admin required", HTTPStatus.UNAUTHORIZED)
        coordinator = loaded_coordinator(request.app[KEY_HASS])
        page = coordinator.service_case_page(doc_id) if coordinator is not None else None
        if page is None:
            return self.json_message("Document is gone", HTTPStatus.NOT_FOUND)
        return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-store"})
