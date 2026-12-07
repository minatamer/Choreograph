"""Reject out-of-policy HTTP requests before the MCP SDK looks up a bearer."""

import re

import anyio
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from choreograph.errors import DomainError

MAX_CONCURRENT = 16
BODY_TIMEOUT = 5
_RESOURCE_METHODS = frozenset({"POST", "GET", "DELETE"})
_METADATA_METHODS = frozenset({"GET", "HEAD"})
_SINGLETON_HEADERS = frozenset({
    b"host", b"origin", b"authorization", b"content-length", b"content-type", b"transfer-encoding",
    b"mcp-protocol-version", b"mcp-session-id",
})
_BEARER = re.compile(rb"Bearer [A-Za-z0-9_-]{43,128}", re.ASCII | re.IGNORECASE)


def _failure(status: int, code: str, message: str, **headers: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status, headers={"cache-control": "no-store", **headers})


def _busy() -> JSONResponse:
    return _failure(429, "MCP_BUSY", "Choreograph is busy. Try again shortly.", **{"retry-after": "1"})


class McpIngress:
    """Keep slow or invalid requests away from grant storage and the private API."""

    def __init__(
        self, app: ASGIApp, *, hosts: list[str], origins: list[str], resources: set[str], metadata: set[str],
        max_body: int, concurrency: int = MAX_CONCURRENT, body_timeout: float = BODY_TIMEOUT,
    ):
        self.app = app
        self.hosts = {value.encode("ascii") for value in hosts}
        self.paths = resources | metadata
        self.origins = {value.encode("ascii") for value in origins}
        self.metadata = metadata
        self.max_body = max_body
        self.slots = anyio.CapacityLimiter(concurrency)
        self.body_timeout = body_timeout

    def _headers(self, scope: Scope) -> dict[bytes, bytes]:
        headers: dict[bytes, bytes] = {}
        for key, value in scope["headers"]:
            if key not in _SINGLETON_HEADERS:
                continue
            if key in headers:
                raise DomainError("MCP_HEADER_INVALID", "Send one value for each request header.", 400)
            headers[key] = value
        return headers

    def _declared_size(self, headers: dict[bytes, bytes]) -> int | None:
        length = headers.get(b"content-length")
        transfer = headers.get(b"transfer-encoding")
        if transfer is not None and (length is not None or transfer.lower() != b"chunked"):
            raise DomainError("MCP_HEADER_INVALID", "Send a valid request body length.", 400)
        if length is None:
            return None
        if not length.isdigit() or len(length) > 9:
            raise DomainError("MCP_HEADER_INVALID", "Send a valid request body length.", 400)
        declared = int(length)
        if declared > self.max_body:
            raise DomainError("MCP_BODY_LIMIT", "This MCP request is too large.", 413)
        return declared

    async def _read_body(self, receive: Receive, declared: int | None) -> bytes | None:
        body = bytearray()
        with anyio.fail_after(self.body_timeout):
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return None
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > self.max_body:
                    raise DomainError("MCP_BODY_LIMIT", "This MCP request is too large.", 413)
                body.extend(chunk)
                if not message.get("more_body"):
                    break
        if declared is not None and len(body) != declared:
            raise DomainError("MCP_HEADER_INVALID", "Send a valid request body length.", 400)
        return bytes(body)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] not in self.paths:
            await self.app(scope, receive, send)
            return
        metadata = scope["path"] in self.metadata
        methods = _METADATA_METHODS if metadata else _RESOURCE_METHODS
        if scope["method"] not in methods:
            response = _failure(405, "MCP_METHOD_INVALID", "This method is unavailable.", allow=", ".join(sorted(methods)))
            await response(scope, receive, send)
            return

        try:
            headers = self._headers(scope)
            if headers.get(b"host") not in self.hosts:
                raise DomainError("MCP_HOST_INVALID", "Use the configured MCP address.", 421)
            origin = headers.get(b"origin")
            if origin is not None and origin not in self.origins:
                raise DomainError("MCP_ORIGIN_INVALID", "This request origin is unavailable.", 403)
            authorization = headers.get(b"authorization")
            if authorization is not None and not _BEARER.fullmatch(authorization):
                raise DomainError("MCP_HEADER_INVALID", "Send a valid authorization header.", 400)
            size = self._declared_size(headers)
            if scope["method"] == "POST":
                content_type = headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
                if content_type != b"application/json":
                    raise DomainError("MCP_CONTENT_TYPE_INVALID", "Send JSON to this MCP resource.", 415)
        except DomainError as error:
            await _failure(error.status, error.code, error.message)(scope, receive, send)
            return

        try:
            self.slots.acquire_nowait()
        except anyio.WouldBlock:
            await _busy()(scope, receive, send)
            return
        try:
            if metadata and authorization is not None:
                # Discovery metadata is public and never needs a credential lookup.
                scope = {**scope, "headers": [(key, value) for key, value in scope["headers"] if key != b"authorization"]}
            if not metadata and authorization is not None:
                try:
                    body = await self._read_body(receive, size)
                    if body and scope["method"] != "POST":
                        raise DomainError("MCP_BODY_INVALID", "Only POST supports an MCP request body.", 400)
                except DomainError as error:
                    await _failure(error.status, error.code, error.message)(scope, receive, send)
                    return
                except TimeoutError:
                    await _failure(408, "MCP_BODY_TIMEOUT", "This request took too long to send.")(scope, receive, send)
                    return
                if body is None:
                    return
                await self.app(scope, _replay_body(body, receive), send)
            else:
                await self.app(scope, receive, send)
        finally:
            self.slots.release()


def _replay_body(body: bytes, receive: Receive) -> Receive:
    delivered = False

    async def receive_buffered():
        nonlocal delivered
        if delivered:
            return await receive()
        delivered = True
        return {"type": "http.request", "body": body, "more_body": False}

    return receive_buffered


class McpAuthFailure:
    """Return an actionable temporary failure if the private verifier is busy."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False

        async def observe(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, observe)
        except DomainError as error:
            if started or scope["type"] != "http":
                raise
            if error.status == 429:
                response = _busy()
            else:
                response = _failure(503, "MCP_API_UNAVAILABLE", "Choreograph is unavailable. Try again shortly.")
            await response(scope, receive, send)
