"""Exercise the website MCP route in the private API and the direct local listener."""

import asyncio
import json
import os
import re
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx2
import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.transport_security import TransportSecuritySettings
from test_mcp_authority import SOURCE
from test_mcp_business_journey import _call, _running
from test_mcp_oauth import CALLBACK, VERIFIER, FixtureVerification
from test_mcp_oauth import request as oauth_request
from test_mcp_transport import BUSINESS_NAMES, NAMES

from choreograph.api import create_app
from choreograph.mcp import configuration as mcp_config
from choreograph.mcp.__main__ import http_app
from choreograph.mcp.gateway import WorkspaceGateway
from choreograph.mcp.guides import GuideIndex

ROOT = Path(__file__).resolve().parents[3]
METADATA = "/.well-known/oauth-protected-resource/mcp"
BUSINESS_METADATA = METADATA + "/business"
CALLER = "relay-fixture-" + "x" * 43
CODEX_CLIENT = "https://chatgpt.com/oauth/codex/client.json"
ROUTE_DIRS = (
    "app/mcp", "app/.well-known/oauth-protected-resource/mcp", "app/.well-known/oauth-authorization-server",
    "app/api/demo", "app/api/mcp", "lib",
)
NEXT = """
const {createServer} = require('node:http');
const {writeFileSync} = require('node:fs');
const next = require('next');
let handle;
const server = createServer((request, response) => {
  if (handle) return handle(request, response);
  response.writeHead(503).end();
});
server.listen(Number(process.env.CHOREOGRAPH_TEST_WEB_PORT), '127.0.0.1', async () => {
  const port = server.address().port;
  const issuer = 'http://localhost:' + port;
  process.env.CHOREOGRAPH_ORIGIN = issuer;
  process.env.CHOREOGRAPH_MCP_RELAY_ENDPOINT = issuer + '/mcp';
  const app = next({dev: true, webpack: true, dir: __dirname, hostname: 'localhost', port});
  await app.prepare();
  handle = app.getRequestHandler();
  writeFileSync(__dirname + '/ready', issuer);
  process.stdin.resume();
  process.stdin.once('end', async () => {
    server.closeAllConnections();
    server.close();
    await app.close();
    process.exit();
  });
});
"""
pytestmark = [
    pytest.mark.parametrize("database", ["objects"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("CHOREOGRAPH_TEST_MCP_RELAY") != "1",
        reason="Opt in to the isolated Next and TCP test with CHOREOGRAPH_TEST_MCP_RELAY=1.",
    ),
]


@contextmanager
def _frontend(api_url, mcp_url, secret, port):
    source = ROOT / "apps/frontend"
    runtime = ROOT / ".runtime"
    runtime.mkdir(exist_ok=True)
    assert runtime.resolve().parent == ROOT
    with TemporaryDirectory(prefix="mcp-relay-fixture-", dir=runtime) as folder:
        fixture = Path(folder)
        for name in ROUTE_DIRS:
            shutil.copytree(source / name, fixture / name)
        shutil.copy2(source / "tsconfig.json", fixture / "tsconfig.json")
        ready = fixture / "ready"
        launcher = fixture / "next-fixture.cjs"
        launcher.write_text(NEXT, encoding="utf-8")
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("CHOREOGRAPH_", "OPENAI_", "HUBSPOT_", "TURNSTILE_"))}
        env.update(
            CHOREOGRAPH_API_URL=api_url, CHOREOGRAPH_BRIDGE_SECRET=secret,
            CHOREOGRAPH_MCP_RESOURCE=mcp_url + "/mcp",
            CHOREOGRAPH_TEST_WEB_PORT=str(port),
            NEXT_TELEMETRY_DISABLED="1", NODE_ENV="development",
        )
        with (fixture / "next.log").open("w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                ["node", str(launcher)], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                deadline = time.monotonic() + 25
                while not ready.is_file():
                    if process.poll() is not None or time.monotonic() >= deadline:
                        log.seek(0)
                        pytest.fail(f"Isolated Next failed to start.\n{log.read()[-4000:]}")
                    time.sleep(.05)
                issuer = ready.read_text(encoding="utf-8")
                assert re.fullmatch(r"http://localhost:[1-9][0-9]{0,4}", issuer)
                yield issuer
            except Exception as error:
                log.seek(0)
                error.add_note(f"Isolated Next request log:\n{log.read()[-4000:]}")
                raise
            finally:
                process.stdin.close()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


async def _token(
    browser, meta, state, verification, resource, scope=mcp_config.CUSTOMER_SCOPE, *, allow_direct_booking=False,
):
    issuer = meta["issuer"]
    auth = oauth_request(client_id=CODEX_CLIENT, resource=resource, scope=scope, state=uuid4().hex)
    consent = await browser.post("/api/demo/mcp/consent", json={"request": auth})
    assert consent.status_code == 200
    assert consent.json()["assistant"] == "Codex"
    approval = await browser.post(
        "/api/demo/mcp/authorize", json={"generation": state["generation"], "request": auth,
                                          **({"allow_direct_booking": True} if allow_direct_booking else {})},
        headers={"x-csrf-token": state["csrf"], **verification.proof("mcp")},
    )
    assert approval.status_code == 200
    authorized = approval.json()
    receipt_path = f"/api/demo/mcp/authorization/{authorized['grant_id']}"
    receipt = await browser.get(receipt_path)
    assert receipt.status_code == 200 and receipt.json() == {"connected": False}
    callback = urlsplit(authorized["redirect_url"])
    assert callback._replace(query="").geturl() == CALLBACK
    query = parse_qs(callback.query)
    assert query["iss"] == [issuer] and query["state"] == [auth["state"]]
    result = await browser.post(meta["token_endpoint"], data={
        "grant_type": "authorization_code", "code": query["code"][0], "code_verifier": VERIFIER,
        "client_id": CODEX_CLIENT, "redirect_uri": CALLBACK, "resource": resource,
    })
    assert result.status_code == 200
    assert result.json()["scope"] == scope
    receipt = await browser.get(receipt_path)
    assert receipt.status_code == 200 and receipt.json() == {"connected": True}
    return result.json()["access_token"]


async def _check_private_api(api_url, issuer, secret):
    bridge = {"x-choreograph-bridge": secret, "origin": issuer}
    headers = {"accept": "application/json, text/event-stream"}
    rpc = {"id": 1, "jsonrpc": "2.0", "method": "tools/list"}
    async with httpx2.AsyncClient(base_url=api_url, headers=headers, trust_env=False) as client:
        for resource, metadata in (("/mcp", METADATA), ("/mcp/business", BUSINESS_METADATA)):
            denied_discovery = await client.get(metadata)
            denied_tools = await client.post(resource, json=rpc)
            for denied in (denied_discovery, denied_tools):
                assert denied.status_code == 403 and denied.json()["code"] == "BRIDGE_REQUIRED"
            challenge = await client.post(resource, json=rpc, headers=bridge)
            assert challenge.status_code == 401 and issuer + metadata in challenge.headers["www-authenticate"]
        duplicate = await client.get(METADATA, headers=[*bridge.items(), ("x-choreograph-bridge", secret)])
        assert duplicate.status_code == 403 and duplicate.json()["code"] == "BRIDGE_REQUIRED"
        wrong_origin = await client.post("/mcp", json=rpc, headers={**bridge, "origin": api_url})
        assert wrong_origin.status_code == 403 and wrong_origin.json()["code"] == "ORIGIN_REQUIRED"
        wrong_host = await client.get(METADATA, headers={**bridge, "host": "other.invalid"})
        assert wrong_host.status_code == 421 and wrong_host.json()["code"] == "MCP_HOST_INVALID"


async def _exercise_business_relay(website, resource, token, after, booking_id):
    async with (
        httpx2.AsyncClient(headers={"authorization": f"Bearer {token}"}, trust_env=False) as business_http,
        Client(streamable_http_client(resource, http_client=business_http), mode="legacy") as business_agent,
    ):
        assert {tool.name for tool in (await business_agent.list_tools()).tools} == BUSINESS_NAMES
        overview = await _call(business_agent, "get_business_overview")
        assert overview["summary"] == after["summary"]
        assert overview["summary"]["confirmed_count"] == 1

        appointment = (await _call(business_agent, "list_business_appointments", appointment_id=booking_id))["appointment"]
        local_day = datetime.fromisoformat(appointment["starts_at"]).date()
        week_start = local_day - timedelta(days=local_day.weekday())
        week = await _call(business_agent, "get_business_weekly_stats", week_start=str(week_start), day=str(local_day))
        assert appointment["utc_offset"] == "UTC+05:45"
        assert any(item["appointment_id"] == booking_id for item in week["day_detail"]["entries"])
        assert week["calendar_minutes"] == sum(item["calendar_minutes"] for item in week["staff_workload"])

        request_id = appointment["request_id"]
        detail = await _call(business_agent, "list_business_requests", request_id=request_id)
        alternative = next(
            slot for day in detail["availability"]["days"] for slot in day["slots"]
            if slot["preferred_at"] != appointment["starts_at"]
        )
        review = await _call(
            business_agent, "prepare_business_booking_action", action="reschedule",
            request_id=request_id, request_revision=detail["request"]["request_revision"],
            preferred_at=alternative["preferred_at"],
        )
        pending = await _call(business_agent, "get_business_booking_action_status", review_ref=review["ref"])
        before = (await website.get("/api/demo/session")).json()
        assert pending["status"] == "pending_review"
        assert before["mcp"]["business_review"] == pending and before["calendar"] == after["calendar"]
        confirmed = await website.post(
            "/api/demo/mcp/business-review",
            headers={"x-csrf-token": before["csrf"], "idempotency-key": str(uuid4())},
            json={"generation": before["generation"], "revision": before["revision"],
                  "decision": "confirm", "review_ref": review["ref"]},
        )
        assert confirmed.status_code == 200
        status = await _call(business_agent, "get_business_booking_action_status", review_ref=review["ref"])
        assert status["status"] == "confirmed" and status["receipt"] == confirmed.json()["receipt"]
        assert status["receipt"]["action"] == "rescheduled" and status["receipt"]["booking_id"] == booking_id
        state = (await website.get("/api/demo/session")).json()
        customer = next(row["booking"] for row in state["requests"] if row["id"] == request_id)
        calendar = next(row for row in state["calendar"] if row["id"] == booking_id)
        assert customer == calendar
        assert datetime.fromisoformat(customer["starts_at"]) == datetime.fromisoformat(alternative["preferred_at"])


async def _exercise_website(issuer, api_url, direct, verification, api_paths):
    relay = issuer + "/mcp"
    direct_business = direct + "/business"
    relay_business = relay + "/business"
    async with httpx2.AsyncClient(base_url=issuer, headers={"origin": issuer}, trust_env=False, timeout=35) as website:
        rpc = {"id": 1, "jsonrpc": "2.0", "method": "tools/list"}
        transport = {"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-11-25"}
        # Assistant traffic is independent of the browser's session and CSRF.
        async with httpx2.AsyncClient(trust_env=False, timeout=35, headers=transport) as assistant:
            for origin in (direct.removesuffix("/mcp"), issuer):
                for resource_path, metadata, scope in (
                    ("/mcp", METADATA, mcp_config.CUSTOMER_SCOPE),
                    ("/mcp/business", BUSINESS_METADATA, mcp_config.BUSINESS_SCOPE),
                ):
                    resource = origin + resource_path
                    discovery = origin + metadata
                    challenge = await assistant.post(resource, json=rpc)
                    assert challenge.status_code == 401
                    assert discovery in challenge.headers["www-authenticate"]
                    protected = (await assistant.get(discovery)).json()
                    assert protected["resource"] == resource and protected["authorization_servers"] == [issuer]
                    assert protected["scopes_supported"] == [scope]
            issuer_document = (await assistant.get(issuer + "/.well-known/oauth-authorization-server")).json()
            assert issuer_document["issuer"] == issuer
            assert issuer_document["authorization_endpoint"] == issuer + "/demo/mcp/authorize"
            assert issuer_document["token_endpoint"] == issuer + "/api/mcp/oauth/token"

            created = await website.post("/api/demo/session", json={"timezone": "Asia/Kathmandu"},
                                         headers=verification.proof("workspace"))
            assert created.status_code == 200
            state = created.json()
            assert state["mcp"]["endpoint"] == relay
            assert state["mcp"]["business_endpoint"] == relay_business
            relay_token = await _token(website, issuer_document, state, verification, relay)
            grants = (await website.get("/api/demo/session")).json()["mcp"]["grants"]
            assert len(grants) == 1
            relay_grant = grants[0]["id"]
            direct_token = await _token(website, issuer_document, state, verification, direct)
            direct_business_token = await _token(website, issuer_document, state, verification,
                                                 direct_business, mcp_config.BUSINESS_SCOPE)
            relay_business_token = await _token(website, issuer_document, state, verification,
                                                relay_business, mcp_config.BUSINESS_SCOPE)
            tokens = {relay: relay_token, direct: direct_token, relay_business: relay_business_token,
                      direct_business: direct_business_token}
            for resource in tokens:
                for source, other in tokens.items():
                    if source == resource:
                        continue
                    mismatch = await assistant.post(resource, json=rpc, headers={"authorization": f"Bearer {other}"})
                    assert mismatch.status_code == 401
            private = await assistant.post(api_url + "/mcp", json=rpc,
                                           headers={"authorization": f"Bearer {relay_token}"})
            assert private.status_code == 403 and private.json()["code"] == "BRIDGE_REQUIRED"

        async with (
            httpx2.AsyncClient(headers={"authorization": f"Bearer {direct_token}"}, trust_env=False) as direct_http,
            Client(streamable_http_client(direct, http_client=direct_http), mode="legacy") as direct_agent,
            httpx2.AsyncClient(headers={"authorization": f"Bearer {direct_business_token}"}, trust_env=False) as business_http,
            Client(streamable_http_client(direct_business, http_client=business_http), mode="legacy") as business_agent,
        ):
            assert {tool.name for tool in (await direct_agent.list_tools()).tools} == NAMES
            assert {tool.name for tool in (await business_agent.list_tools()).tools} == BUSINESS_NAMES
            direct_services = await _call(direct_agent, "list_services")

        before_relay = len(api_paths)
        async with (
            httpx2.AsyncClient(headers={"authorization": f"Bearer {relay_token}"}, trust_env=False) as relay_http,
            Client(streamable_http_client(relay, http_client=relay_http), mode="legacy") as relay_agent,
        ):
            assert {tool.name for tool in (await relay_agent.list_tools()).tools} == NAMES
            assert direct_services == (await _call(relay_agent, "list_services"))
            guidance = await _call(relay_agent, "search_service_guides", question="Do you shampoo carpets?")
            citation = next(item for item in guidance["passages"] if item["page"] == 2)
            assert citation["href"].startswith(issuer + "/api/demo/documents/")
            assert citation["href"].endswith("/source#page=2")
            selection = {"service": "regular", "bedrooms": 2, "oven": True}
            quote = (await _call(relay_agent, "get_quote", **selection))["quote"]
            assert (quote["cents"], quote["minutes"]) == (10500, 150)
            availability = await _call(relay_agent, "find_appointments", **selection, start_time="15:00")
            assert len(availability["days"]) == 7
            slot = next(slot for day in availability["days"] for slot in day["slots"])
            assert slot["start"].endswith("T15:00:00+05:45")
            denied = await relay_agent.call_tool("book_appointment", {"offer_ref": slot["offer_ref"]})
            assert denied.is_error and "MCP_BOOKING_PERMISSION_REQUIRED" in denied.content[0].text

            review = await _call(relay_agent, "prepare_booking", offer_ref=slot["offer_ref"])
            before = (await website.get("/api/demo/session")).json()
            assert before["mcp"]["review"]["ref"] == review["ref"] and not before["requests"]
            pending = await _call(relay_agent, "get_booking_status", review_ref=review["ref"])
            assert pending["status"] == "pending_review"
            confirmed = await website.post(
                "/api/demo/mcp/review",
                headers={"x-csrf-token": before["csrf"], "idempotency-key": str(uuid4())},
                json={"generation": before["generation"], "revision": before["revision"],
                      "decision": "confirm", "review_ref": review["ref"]},
            )
            assert confirmed.status_code == 200
            status = await _call(relay_agent, "get_booking_status", review_ref=review["ref"])
            assert status["status"] == "confirmed" and status["receipt"] == confirmed.json()["receipt"]
            booking_id = status["receipt"]["booking_id"]
            listed = await _call(relay_agent, "list_my_bookings", booking_id=booking_id)
            assert listed["bookings"][0]["booking_id"] == booking_id
            after = (await website.get("/api/demo/session")).json()
            customer = after["requests"][0]["booking"]
            business = next(row for row in after["calendar"] if row["id"] == booking_id)
            assert customer == business
            assert datetime.fromisoformat(customer["starts_at"]) == datetime.fromisoformat(slot["start"])

        await _exercise_business_relay(website, relay_business, relay_business_token, after, booking_id)
        relay_paths = api_paths[before_relay:]
        assert {"/mcp", "/mcp/business"} <= set(relay_paths) and "/internal/mcp" not in relay_paths
        disconnected = await website.post("/api/demo/mcp/disconnect", headers={"x-csrf-token": after["csrf"]},
                                          json={"generation": after["generation"], "grant_id": relay_grant})
        assert disconnected.status_code == 200
        async with httpx2.AsyncClient(trust_env=False, headers=transport) as assistant:
            for resource, bearer, expected in ((relay, relay_token, 401), (direct, direct_token, 200)):
                response = await assistant.post(resource, json=rpc, headers={"authorization": f"Bearer {bearer}"})
                assert response.status_code == expected


async def _exercise_direct_booking(issuer, verification, api_paths):
    relay = issuer + "/mcp"
    first_request_index = len(api_paths)
    async with httpx2.AsyncClient(base_url=issuer, headers={"origin": issuer}, trust_env=False, timeout=35) as website:
        issuer_document = (await website.get("/.well-known/oauth-authorization-server")).json()
        created = await website.post("/api/demo/session", json={"timezone": "Africa/Cairo"},
                                     headers=verification.proof("workspace"))
        assert created.status_code == 200
        token = await _token(website, issuer_document, created.json(), verification, relay, allow_direct_booking=True)
        before = (await website.get("/api/demo/session")).json()
        assert before["mcp"]["grants"][0]["allow_direct_booking"] and not before["requests"]
        async with (
            httpx2.AsyncClient(headers={"authorization": f"Bearer {token}"}, trust_env=False) as relay_http,
            Client(streamable_http_client(relay, http_client=relay_http), mode="legacy") as agent,
        ):
            window = await _call(agent, "find_appointments", service="regular", bedrooms=3,
                                 oven=False, start_time="15:00")
            slot = next(slot for day in window["days"] for slot in day["slots"])
            offered = (await website.get("/api/demo/session")).json()
            assert not offered["requests"] and offered["mcp"]["review"] is None
            booked = await _call(agent, "book_appointment", offer_ref=slot["offer_ref"])
            assert booked["status"] == "confirmed" and booked["quote"]["cents"] == 10000
            assert booked["start"] == slot["start"] and booked["end"] == slot["end"]
            replay = await _call(agent, "book_appointment", offer_ref=slot["offer_ref"])
            assert replay["receipt"] == booked["receipt"] and replay["replayed"]
            booking_id = booked["receipt"]["booking_id"]
            listing = await _call(agent, "list_my_bookings", booking_id=booking_id)
            assert listing["bookings"][0]["manage_url"] == booked["manage_url"]
            assert listing["bookings"][0]["status"] == "confirmed"
        after = (await website.get("/api/demo/session")).json()
        assert after["summary"]["confirmed_count"] == 1 and len(after["requests"]) == 1
        customer = after["requests"][0]["booking"]
        assert customer == next(item for item in after["calendar"] if item["id"] == booking_id)
        assert datetime.fromisoformat(customer["starts_at"]) == datetime.fromisoformat(slot["start"])
        assert any(message["request_id"] == booked["request_id"] and "booking" in message["cards"]
                   for message in after["messages"])
    assert "/mcp" in api_paths[first_request_index:] and "/v1/mcp/review" not in api_paths[first_request_index:]


def test_website_route_keeps_oauth_and_bookings_on_the_same_guest(database):
    engine, fixture = database
    ports = {}
    if os.environ.get("CHOREOGRAPH_TEST_MCP_DEFAULT_PORTS") == "1":
        ports = json.loads((ROOT / "config/local-services.json").read_text(encoding="utf-8"))["ports"]
    with socket.socket() as api_socket, socket.socket() as mcp_socket:
        api_socket.bind(("127.0.0.1", ports.get("api", 0)))
        mcp_socket.bind(("127.0.0.1", ports.get("mcp", 0)))
        api_url = f"http://127.0.0.1:{api_socket.getsockname()[1]}"
        mcp_url = f"http://127.0.0.1:{mcp_socket.getsockname()[1]}"
        direct = mcp_url + "/mcp"
        with _frontend(api_url, mcp_url, fixture.bridge_secret, ports.get("frontend", 0)) as issuer:
            relay = issuer + "/mcp"
            config = mcp_config.configuration({
                "CHOREOGRAPH_MCP_RESOURCE": direct, "CHOREOGRAPH_MCP_RELAY_ENDPOINT": relay,
                "CHOREOGRAPH_API_URL": api_url, "CHOREOGRAPH_MCP_LOCAL_KEY": CALLER,
            }, issuer, local=True)
            verification = FixtureVerification()
            settings = replace(fixture, origin=issuer, crm_provider="disabled")
            now = datetime.now(UTC)
            api = create_app(settings, engine, lambda: now, verification_provider=verification, mcp_config=config)
            guides = GuideIndex.from_directory(SOURCE)
            security = TransportSecuritySettings(
                allowed_hosts=[urlsplit(mcp_url).netloc], allowed_origins=[mcp_url, issuer],
            )
            mcp = http_app(
                issuer, security,
                WorkspaceGateway(api_url, direct, guides, local_key=CALLER),
                WorkspaceGateway(api_url, config.business_resource, guides, local_key=CALLER,
                                 scope=mcp_config.BUSINESS_SCOPE),
            )
            api_paths = []

            async def record_api_paths(scope, receive, send):
                if scope["type"] == "http":
                    api_paths.append(scope["path"])
                await api(scope, receive, send)

            async def exercise():
                async with _running((record_api_paths, api_socket, "on"), (mcp, mcp_socket, "on")):
                    await _check_private_api(api_url, issuer, settings.bridge_secret)
                    await _exercise_website(issuer, api_url, direct, verification, api_paths)
                    await _exercise_direct_booking(issuer, verification, api_paths)

            asyncio.run(exercise())
