"""Bound request handling ahead of the local MCP authority."""

import asyncio
from threading import BoundedSemaphore, Event
from types import SimpleNamespace

import anyio
import httpx
import pytest
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from choreograph.errors import DomainError
from choreograph.mcp.__main__ import http_app
from choreograph.mcp.configuration import BUSINESS_SCOPE, CUSTOMER_SCOPE
from choreograph.mcp.gateway import MAX_BODY, WorkspaceGateway
from choreograph.mcp.ingress import McpIngress
from choreograph.mcp.mounted import MountedGateway

CONNECTOR = "http://localhost:45863"
ISSUER = "http://localhost:45860"
API = "http://localhost:45861"
HOST = "localhost:45863"
TEST_CREDENTIAL = "b" * 64
AUTHORIZATION = f"Bearer {TEST_CREDENTIAL}"
SECURITY = TransportSecuritySettings(allowed_hosts=[HOST], allowed_origins=[CONNECTOR])


class VerifierFixture(WorkspaceGateway):
    def __init__(self, error=None):
        super().__init__(API, f"{CONNECTOR}/mcp", None)
        self.checked = 0
        self.error = error

    async def _post(self, operation, fields, token):
        self.checked += 1
        if self.error:
            raise self.error
        return {"client_id": "ingress-fixture", "expires_at": 4102444800, "scope": self.scope}


def test_header_and_body_guards_run_before_the_verifier():
    gateway = VerifierFixture()
    with TestClient(http_app(ISSUER, SECURITY, gateway), base_url=CONNECTOR) as client:
        common = [("authorization", AUTHORIZATION), ("content-type", "application/json")]
        for headers, status in (
            ([*common, ("host", "different.invalid")], 421),
            ([*common, ("origin", "https://different.invalid")], 403),
            ([*common, ("origin", CONNECTOR), ("origin", CONNECTOR)], 400),
            ([*common, ("authorization", AUTHORIZATION)], 400),
            ([*common, ("host", HOST), ("host", HOST)], 400),
            ([*common, ("content-length", "2"), ("transfer-encoding", "chunked")], 400),
            ([*common, ("content-type", "application/json")], 400),
            ([("authorization", AUTHORIZATION), ("content-type", "text/plain")], 415),
            ([("authorization", "Bearer invalid"), ("content-type", "application/json")], 400),
        ):
            assert client.post("/mcp", headers=headers, content=b"{}").status_code == status
        assert client.put("/mcp", headers=common, content=b"{}").status_code == 405
        assert client.post("/mcp", headers=common, content=b" " * (MAX_BODY + 1)).status_code == 413
        metadata = client.get("/.well-known/oauth-protected-resource/mcp", headers=common)
        assert metadata.status_code == 200 and metadata.json()["scopes_supported"] == [CUSTOMER_SCOPE]
        challenge = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert challenge.status_code == 401 and "resource_metadata" in challenge.headers["www-authenticate"]
        assert gateway.checked == 0


@pytest.mark.parametrize(("upstream_status", "outcome"), [(429, "MCP_BUSY"), (503, "MCP_API_UNAVAILABLE")])
def test_private_verification_outage_has_a_stable_public_response(upstream_status, outcome):
    gateway = VerifierFixture(DomainError("PRIVATE_DETAIL", "Fixture-only private detail.", upstream_status))
    with TestClient(http_app(ISSUER, SECURITY, gateway), base_url=CONNECTOR) as client:
        response = client.post("/mcp", headers={"authorization": AUTHORIZATION},
                               json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert response.status_code == upstream_status and response.json()["code"] == outcome
        if upstream_status == 429:
            assert response.headers["retry-after"] == "1"
        assert "Fixture-only" not in response.text


def _ingress(app, **config):
    return McpIngress(app, hosts=[HOST], origins=[CONNECTOR], resources={"/mcp", "/mcp/business"},
                      metadata=set(), max_body=16, concurrency=1, **config)


async def _post(ingress, receive, path="/mcp"):
    responses = []
    scope = {
        "type": "http", "method": "POST", "path": path,
        "headers": [(b"host", HOST.encode()), (b"authorization", AUTHORIZATION.encode()),
                    (b"content-type", b"application/json")],
    }

    async def send(message):
        responses.append(message)

    await ingress(scope, receive, send)
    return responses


def test_chunked_body_is_bounded_and_releases_the_slot_on_timeout():
    entered = False

    async def fixture(scope, receive, send):
        nonlocal entered
        entered = True
        await JSONResponse({"body": (await receive())["body"].decode()})(scope, receive, send)

    chunks = iter([b"a" * 9, b"b" * 8])

    async def too_large():
        return {"type": "http.request", "body": next(chunks), "more_body": True}

    async def no_response():
        await anyio.sleep_forever()

    async def disconnected():
        return {"type": "http.disconnect"}

    async def valid():
        return {"type": "http.request", "body": b"{}"}

    async def exercise():
        ingress = _ingress(fixture, body_timeout=0.02)
        assert (await _post(ingress, too_large))[0]["status"] == 413
        assert (await _post(ingress, no_response))[0]["status"] == 408
        assert not await _post(ingress, disconnected)
        assert not entered
        assert (await _post(ingress, valid))[1]["body"] == b'{"body":"{}"}'

    anyio.run(exercise)


def test_concurrency_limit_is_shared_by_customer_and_business_and_recovers():
    async def exercise():
        active, release = anyio.Event(), anyio.Event()

        async def fixture(scope, receive, send):
            active.set()
            await release.wait()
            await JSONResponse({"path": scope["path"]})(scope, receive, send)

        async def body():
            return {"type": "http.request", "body": b"{}"}

        ingress = _ingress(fixture)
        first = asyncio.create_task(_post(ingress, body))
        try:
            await active.wait()
            busy = await _post(ingress, body, path="/mcp/business")
            assert busy[0]["status"] == 429
            assert (b"retry-after", b"1") in busy[0]["headers"]
        finally:
            release.set()
            assert (await first)[0]["status"] == 200
        assert (await _post(ingress, body, path="/mcp/business"))[0]["status"] == 200

    anyio.run(exercise)


def test_private_grant_verification_requires_the_returned_scope():
    gateway = VerifierFixture()

    async def wrong_scope(operation, fields, token):
        return {"client_id": "ingress-fixture", "expires_at": 4102444800, "scope": BUSINESS_SCOPE}

    async def exercise():
        token = await gateway.verify_token(TEST_CREDENTIAL)
        assert token is not None and token.scopes == [CUSTOMER_SCOPE]
        gateway._post = wrong_scope
        assert await gateway.verify_token(TEST_CREDENTIAL) is None

    anyio.run(exercise)


def test_private_gateway_deadline_covers_the_response_body(monkeypatch):
    async def exercise():
        closed = False

        class SlowlyProducedBody(httpx.AsyncByteStream):
            async def __aiter__(self):
                await anyio.sleep_forever()
                yield b"{}"

            async def aclose(self):
                nonlocal closed
                closed = True

        async def private_api(request):
            assert request.url == f"{API}/internal/mcp"
            return httpx.Response(200, stream=SlowlyProducedBody())

        client = httpx.AsyncClient
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(
            transport=httpx.MockTransport(private_api), **kwargs,
        ))
        gateway = WorkspaceGateway(API, f"{CONNECTOR}/mcp", None, local_key="fixture-service", dispatch_timeout=0.02)
        with pytest.raises(DomainError, match="MCP_API_UNAVAILABLE") as error:
            await gateway.verify_token(TEST_CREDENTIAL)
        assert error.value.status == 503 and closed

    anyio.run(exercise)


def test_direct_gateway_requires_its_scoped_local_caller_key(monkeypatch):
    async def exercise():
        async def endpoint(request):
            assert request.url == f"{API}/internal/mcp"
            assert request.headers["x-choreograph-mcp-caller"] == "fixture-service"
            assert request.headers["authorization"] == AUTHORIZATION
            assert "x-serverless-authorization" not in request.headers
            return httpx.Response(200, json={
                "client_id": "ingress-fixture", "expires_at": 4102444800, "scope": CUSTOMER_SCOPE,
            })

        client = httpx.AsyncClient
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(
            transport=httpx.MockTransport(endpoint), **kwargs,
        ))
        gateway = WorkspaceGateway(API, f"{CONNECTOR}/mcp", None)
        with pytest.raises(DomainError, match="MCP_API_UNAVAILABLE"):
            await gateway.verify_token(TEST_CREDENTIAL)
        gateway.local_key = "fixture-service"
        assert await gateway.verify_token(TEST_CREDENTIAL) is not None

    anyio.run(exercise)


def test_mounted_dispatch_timeout_keeps_its_worker_slot_until_rolled_back(monkeypatch):
    release, closed = Event(), Event()
    completed = []

    def unit_of_work():
        try:
            yield None
            completed.append("committed")
        finally:
            closed.set()

    def slow_dispatch(*_args):
        assert release.wait(timeout=2)
        return {"ok": True}

    monkeypatch.setattr("choreograph.mcp.mounted._call_scoped_tool", slow_dispatch)
    app = SimpleNamespace(state=SimpleNamespace(unit_of_work=unit_of_work, clock=lambda: None))
    gateway = MountedGateway(app, f"{ISSUER}/mcp", None, dispatch_timeout=0.05)
    gateway._workers = BoundedSemaphore(1)

    async def exercise():
        try:
            with pytest.raises(DomainError, match="MCP_API_UNAVAILABLE"):
                await gateway.verify_token(TEST_CREDENTIAL)
            assert not closed.is_set()
            with pytest.raises(DomainError, match="MCP_BUSY"):
                await gateway.verify_token(TEST_CREDENTIAL)
        finally:
            release.set()
        assert await anyio.to_thread.run_sync(closed.wait, 2)
        assert not completed

    anyio.run(exercise)
