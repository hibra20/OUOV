"""What stands between a browser and the application.

* With a key set, only who was handed the entry address gets in. It works once and is
  exchanged for two things, so that other users of the same machine cannot read the plan:
  a cookie, and a token the interface keeps for its own origin and sends as a header. The
  browser sends cookies to every port of an address; the token goes only where the
  interface sends it.
* Every answer forbids the page to load or contact anything but this program.
"""

from __future__ import annotations

import secrets
from typing import Optional
from urllib.parse import parse_qs

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import cookie_parser
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import peers

POLICY = "; ".join((
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
))
_HEADERS = {
    "Content-Security-Policy": POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_REFUSED = ("Diese Seite ist nicht mit dem laufenden GridHorizon verbunden (neu gestartet, anderer Tab oder "
            "nicht über die Startadresse geöffnet). GridHorizon beenden und über das Startprogramm neu öffnen.")
TOKEN_HEADER = "X-Outage-Visualisation-Session"


def _same(given: str, wanted: str) -> bool:
    return secrets.compare_digest(given.encode("utf-8", "replace"), wanted.encode("utf-8"))


class Guard:
    def __init__(self, app: ASGIApp, key: Optional[str] = None, port: int = 0) -> None:
        self.app = app
        self.entry = key  # spent with its first use
        self.session = secrets.token_urlsafe(32) if key else None
        self.token = secrets.token_urlsafe(32) if key else None
        self.cookie = f"ov_session_{port}"  # cookies are shared between the ports of a host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":  # there are no other connections; none gets in unchecked
            await receive()
            await send({"type": "websocket.close", "code": 1008})
            return
        path = scope["path"]

        async def reply(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    headers[name] = value
                # file names of the built interface change with their content
                headers["Cache-Control"] = ("public, max-age=31536000, immutable"
                                            if path.startswith("/assets/") and message["status"] == 200
                                            else "no-store")
            await send(message)

        headers = Headers(scope=scope)
        if self.session:
            refusal = self._admit(scope, headers)
            if refusal:
                await refusal(scope, receive, reply)
                return

        await self.app(scope, receive, reply)

    def _admit(self, scope: Scope, headers: Headers):
        """None if the request may pass, otherwise the answer it gets instead."""
        path = scope["path"]
        api = path == "/api" or path.startswith("/api/")
        refused = (JSONResponse({"detail": _REFUSED}, 401) if api else PlainTextResponse(_REFUSED, 401))
        given = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("key", [""])[0]
        if path == "/" and given and self.entry and _same(given, self.entry):
            if not peers.same_user(scope.get("client"), scope.get("server")):
                return refused  # the key stays good for its owner
            self.entry = None
            # what follows "#" is not sent to any server; the interface takes it from the address
            response = RedirectResponse(f"/#sitzung={self.token}", 303)
            response.set_cookie(self.cookie, self.session, max_age=7 * 24 * 3600, httponly=True, samesite="strict")
            return response
        held = cookie_parser(headers.get("cookie", "")).get(self.cookie, "")
        if not _same(held, self.session):
            return refused
        if api and not _same(headers.get(TOKEN_HEADER, ""), self.token):
            return refused
        return None
