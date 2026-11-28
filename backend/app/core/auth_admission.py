"""Bound credential requests before JSON parsing or password hashing."""

from asyncio import timeout
from math import ceil
from threading import Lock
from time import monotonic

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

BODY_LIMIT = 16 * 1024
BODY_TIMEOUT = 5
WINDOW_SECONDS = 60
PEER_LIMIT = 12
TOTAL_LIMIT = 48
IN_FLIGHT_LIMIT = 2
AUTH_LIMIT_RESPONSES = {
    408: {"description": "认证请求体读取超时"},
    413: {"description": "认证请求体超过大小限制"},
    429: {"description": "生产认证入口暂时达到请求限额"},
}


class AuthAdmissionMiddleware:
    def __init__(self, app: ASGIApp, *, production: bool) -> None:
        self.app = app
        self.production = production
        self.lock = Lock()
        self.reset_at = 0.0
        self.attempts: dict[str, int] = {}
        self.total = 0
        self.in_flight = 0

    def admit(self, peer: str) -> int | None:
        """Return Retry-After on refusal. Only granted requests allocate a peer entry."""
        with self.lock:
            now = monotonic()
            if now >= self.reset_at:
                self.reset_at = now + WINDOW_SECONDS
                self.attempts.clear()
                self.total = 0
            count = self.attempts.get(peer, 0)
            if count >= PEER_LIMIT or self.total >= TOTAL_LIMIT:
                return max(1, ceil(self.reset_at - now))
            if self.in_flight >= IN_FLIGHT_LIMIT:
                return 1
            self.attempts[peer] = count + 1
            self.total += 1
            self.in_flight += 1
            return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if self.production and scope["scheme"] != "https":
            await JSONResponse({"detail": "生产服务仅接受 HTTPS"}, status_code=400)(scope, receive, send)
            return
        if scope["method"] != "POST" or scope["path"].rstrip("/") not in {
            "/api/auth/login", "/api/auth/register",
        }:
            await self.app(scope, receive, send)
            return

        length = Headers(scope=scope).get("content-length", "").lstrip("0")
        if length and length.isascii() and length.isdecimal() and (
            len(length) > len(str(BODY_LIMIT)) or int(length) > BODY_LIMIT
        ):
            await self.too_large(scope, receive, send)
            return

        if self.production:
            client = scope.get("client")
            retry = self.admit(client[0] if client else "")
            if retry is not None:
                await JSONResponse({"detail": "认证请求过多，请稍后重试"}, status_code=429,
                                   headers={"Retry-After": str(retry)})(scope, receive, send)
                return
        try:
            await self.read_credentials(scope, receive, send)
        finally:
            if self.production:
                with self.lock:
                    self.in_flight -= 1

    @staticmethod
    async def too_large(scope: Scope, receive: Receive, send: Send) -> None:
        await JSONResponse({"detail": "认证请求体超过大小限制"}, status_code=413)(scope, receive, send)

    async def read_credentials(self, scope: Scope, receive: Receive, send: Send) -> None:
        body = bytearray()
        try:
            async with timeout(BODY_TIMEOUT):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > BODY_LIMIT:
                        await self.too_large(scope, receive, send)
                        return
                    body.extend(chunk)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            await JSONResponse({"detail": "认证请求体读取超时"}, status_code=408)(scope, receive, send)
            return

        buffered: Message | None = {"type": "http.request", "body": bytes(body), "more_body": False}

        async def replay_body() -> Message:
            nonlocal buffered
            if buffered is None:
                return await receive()
            message, buffered = buffered, None
            return message

        await self.app(scope, replay_body, send)
