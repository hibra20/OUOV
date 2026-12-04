"""What stands between a browser and the application.

* Nothing larger than the largest file the tool accepts is taken in.
* With a key set, only who was handed the entry address gets in. It works once and is
  exchanged for a cookie, so that other users of the same machine cannot read the plan.
* Every answer forbids the page to load or contact anything but this program.
"""

from __future__ import annotations

import secrets
from http.cookies import SimpleCookie
from typing import Optional
from urllib.parse import parse_qs

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse, RedirectResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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
_REFUSED = "Bitte die Anwendung über ihr Startprogramm öffnen."


class _TooLarge(Exception):
    pass


class Guard:
    def __init__(self, app: ASGIApp, max_body: int, key: Optional[str] = None, port: int = 0) -> None:
        self.app, self.max_body = app, max_body
        self.entry = key  # spent with its first use
        self.session = secrets.token_urlsafe(32) if key else None
        self.cookie = f"ov_session_{port}"  # cookies are shared between the ports of a host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        started = False

        async def reply(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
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

        too_large = PlainTextResponse("Die Anfrage ist zu groß.", 413)
        length = headers.get("content-length", "")
        if length.isdigit() and int(length) > self.max_body:
            await too_large(scope, receive, reply)
            return
        taken = 0

        async def limited() -> Message:
            nonlocal taken
            message = await receive()
            taken += len(message.get("body", b""))
            if taken > self.max_body:
                raise _TooLarge
            return message

        try:
            await self.app(scope, limited, reply)
        except _TooLarge:
            if started:
                raise
            await too_large(scope, receive, reply)

    def _admit(self, scope: Scope, headers: Headers):
        """None if the request may pass, otherwise the answer it gets instead."""
        given = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("key", [""])[0]
        if scope["path"] == "/" and given and self.entry and secrets.compare_digest(given.encode(), self.entry.encode()):
            self.entry = None
            response = RedirectResponse("/", 303)
            response.set_cookie(self.cookie, self.session, max_age=7 * 24 * 3600, httponly=True, samesite="strict")
            return response
        cookies = SimpleCookie()
        cookies.load(headers.get("cookie", ""))
        held = cookies[self.cookie].value if self.cookie in cookies else ""
        if secrets.compare_digest(held.encode(), self.session.encode()):
            return None
        return PlainTextResponse(_REFUSED, 401)
