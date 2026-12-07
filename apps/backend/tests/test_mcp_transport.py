import asyncio
import socket
import sys
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
import uvicorn
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.transport_security import TransportSecuritySettings

from choreograph.domain import STAFF_IDS, Busy
from choreograph.errors import DomainError
from choreograph.mcp.configuration import (
    BUSINESS_SCOPE,
    CUSTOMER_SCOPE,
    HOSTED_ORIGIN,
    configuration,
)
from choreograph.mcp.customer import catalogue, find_appointments, get_quote
from choreograph.mcp.gateway import WorkspaceGateway
from choreograph.mcp.guides import GuideIndex
from choreograph.mcp.server import ToolName, create_server
from choreograph.mcp.transport import http_app

APP = Path(__file__).resolve().parents[1]
NAMES = {
    "list_services", "search_service_guides", "get_quote", "book_appointment",
    "find_appointments", "prepare_booking", "get_booking_status", "list_my_bookings",
}
BUSINESS_NAMES = {
    "get_business_overview", "get_business_weekly_stats", "list_business_appointments", "list_business_requests",
    "prepare_business_booking_action", "get_business_booking_action_status",
}
ZONE = "Africa/Cairo"
OFFER = "8ec16389-de47-484b-b744-12474aeea99a"
REVIEW = "fixture-review-reference"


class FixtureWorkspace:
    def __init__(self):
        self.guides = GuideIndex.from_directory(APP.parents[1] / "assets" / "knowledge")
        self.offered = False
        self.pending = False

    async def __call__(
        self, tool: ToolName, fields: dict[str, object], _token: str | None
    ) -> dict[str, object]:
        if tool == "list_services":
            return dict(catalogue())
        if tool == "get_quote":
            return dict(get_quote(**fields))
        if tool == "search_service_guides":
            return {"passages": [asdict(item) for item in self.guides.search(fields["question"])]}
        if tool == "find_appointments":
            local = ZoneInfo(ZONE)
            now = datetime(2026, 12, 7, 12, tzinfo=local)
            morning = datetime(2026, 12, 11, 9, tzinfo=local)
            busy = [Busy(staff, morning, morning + timedelta(hours=9)) for staff in STAFF_IDS]
            result = find_appointments(
                **{key: value for key, value in fields.items() if value is not None},
                zone=ZONE,
                now=now,
                busy=busy,
            )
            for day in result["days"]:
                for slot in day["slots"]:
                    slot["offer_ref"] = OFFER
                    self.offered = True
            return dict(result)
        if tool == "prepare_booking" and self.offered and fields["offer_ref"] == OFFER:
            self.pending = True
            return {"status": "pending_review", "ref": REVIEW, "review_url": "http://localhost:45860/demo/workspace"}
        if tool == "book_appointment" and self.offered and fields["offer_ref"] == OFFER:
            return {"status": "confirmed", "receipt": {"action": "confirmed"}}
        if tool == "get_booking_status" and self.pending and fields["review_ref"] == REVIEW:
            return {"status": "pending_review"}
        if tool == "list_my_bookings":
            return {"bookings": [], "has_more": False, "customer_url": "http://localhost:45860/demo/workspace?view=customer"}
        raise DomainError("STALE_REVIEW", "Choose an offered appointment again.", 409)


async def exercise(client: Client):
    async with client:
        result = await client.list_tools()
        tools = {tool.name: tool for tool in result.tools}
        assert tools.keys() == NAMES
        assert tools["list_services"].annotations.read_only_hint is True
        assert tools["list_my_bookings"].annotations.read_only_hint is True
        assert tools["prepare_booking"].annotations.read_only_hint is False
        assert "offer_ref" in tools["prepare_booking"].input_schema["required"]
        booking = tools["book_appointment"]
        assert booking.annotations.read_only_hint is False and booking.annotations.idempotent_hint is True
        assert booking.annotations.open_world_hint is True
        assert booking.input_schema["required"] == ["offer_ref"]

        catalogue_result = await client.call_tool("list_services")
        assert {row["id"] for row in catalogue_result.structured_content["services"]} == {
            "regular", "deep", "move-out",
        }
        quote = await client.call_tool("get_quote", {"service": "regular", "bedrooms": 2, "oven": True})
        assert not quote.is_error
        assert quote.structured_content["quote"]["cents"] == 10_500
        assert quote.structured_content["quote"]["minutes"] == 150
        invalid = await client.call_tool("get_quote", {"service": "regular", "bedrooms": "2"})
        assert invalid.is_error

        guides = await client.call_tool("search_service_guides", {"question": "Do you shampoo carpets?"})
        assert any(row["page"] == 2 and row["slot"] == "service" for row in guides.structured_content["passages"])

        appointments = await client.call_tool(
            "find_appointments", {"start": "Friday", "service": "regular", "bedrooms": 2, "oven": True}
        )
        days = appointments.structured_content["days"]
        assert len(days) == 7
        assert days[0]["status"] == "busy" and not days[0]["slots"]
        slot = days[1]["slots"][0]
        assert slot["start"].endswith("+02:00") and "staff_ids" not in slot
        prepared = await client.call_tool("prepare_booking", {"offer_ref": slot["offer_ref"]})
        assert prepared.structured_content["status"] == "pending_review"
        assert prepared.structured_content["review_url"].startswith("http://localhost:45860/demo/workspace")
        status = await client.call_tool(
            "get_booking_status", {"review_ref": prepared.structured_content["ref"]}
        )
        assert status.structured_content == {"status": "pending_review"}
        listed = await client.call_tool("list_my_bookings")
        assert listed.structured_content["bookings"] == []
        missing = await client.call_tool("get_booking_status", {"review_ref": "other-demo-reference"})
        assert missing.is_error and "STALE_REVIEW" in missing.content[0].text
        booked = await client.call_tool("book_appointment", {"offer_ref": slot["offer_ref"]})
        assert booked.structured_content == {"status": "confirmed", "receipt": {"action": "confirmed"}}


async def exercise_http():
    adapter = create_server(FixtureWorkspace())
    app = adapter.streamable_http_app(json_response=True, stateless_http=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}/mcp"
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning", timeout_graceful_shutdown=2))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("MCP server stopped before readiness")
                    await asyncio.sleep(0.01)
            await exercise(Client(url, read_timeout_seconds=5))
        finally:
            server.should_exit = True
            async with asyncio.timeout(5):
                await task


@pytest.mark.parametrize("transport", ["stdio", "streamable-http"])
def test_customer_pipeline_over_both_transports(transport):
    if transport == "stdio":
        params = StdioServerParameters(
            command=sys.executable,
            args=["-B", str(Path(__file__).resolve())],
            cwd=APP,
            env={"PYTHONPATH": str(APP)},
        )
        asyncio.run(exercise(Client(params, read_timeout_seconds=5)))
    else:
        asyncio.run(exercise_http())


def test_hosted_mcp_uses_only_the_canonical_public_url():
    values = {"CHOREOGRAPH_API_URL": "https://private-api.run.app"}
    public_endpoint = "https://trychoreograph.com/mcp"
    config = configuration({**values, "CHOREOGRAPH_MCP_RESOURCE": public_endpoint}, HOSTED_ORIGIN)
    assert config.resource == public_endpoint
    assert config.mounted_business_resource == public_endpoint + "/business"
    assert config.scope_for_resource(config.mounted_business_resource) == BUSINESS_SCOPE
    assert config.verify_caller is None and config.transport_host == "private-api.run.app"
    for wrong in (
        "http://localhost:45863/mcp",
        "https://temporary-mcp.run.app/mcp",
        "https://mcp.trychoreograph.com/mcp",
    ):
        with pytest.raises(ValueError, match="MCP_RESOURCE_INVALID"):
            configuration({**values, "CHOREOGRAPH_MCP_RESOURCE": wrong}, HOSTED_ORIGIN)


def test_local_relay_is_optional_and_gives_each_role_an_exact_resource():
    origin = "http://localhost:45860"
    direct = "http://localhost:45863/mcp"
    relay = origin + "/mcp"
    values = {"CHOREOGRAPH_MCP_RESOURCE": direct, "CHOREOGRAPH_MCP_LOCAL_KEY": "a" * 43}
    direct_only = configuration(values, origin, local=True)
    assert direct_only.scope_for_resource(relay) is None
    assert direct_only.scope_for_resource(relay + "/business") is None

    values["CHOREOGRAPH_MCP_RELAY_ENDPOINT"] = relay
    config = configuration(values, origin, local=True)
    assert config.transport_host == "127.0.0.1:45861"
    assert config.scope_for_resource(relay) == config.scope_for_resource(direct) == CUSTOMER_SCOPE
    assert config.scope_for_resource(direct + "/business") == BUSINESS_SCOPE
    assert config.mounted_business_resource == relay + "/business"
    assert config.scope_for_resource(relay + "/business") == BUSINESS_SCOPE
    assert config.scope_for_resource(relay + "/business/") is None
    with pytest.raises(ValueError, match="MCP_LOCAL_RELAY_CONFIGURATION_INVALID"):
        configuration(values, HOSTED_ORIGIN)

    for invalid in (direct, relay + "/", "http://127.0.0.1:45860/mcp", "https://example.com/mcp"):
        with pytest.raises(ValueError, match="MCP_LOCAL_RELAY_CONFIGURATION_INVALID"):
            configuration({**values, "CHOREOGRAPH_MCP_RELAY_ENDPOINT": invalid}, origin, local=True)


@pytest.mark.parametrize("upstream", [
    "", "http://localhost:45861", "https://*.run.app", "https://user@private-api.run.app",
    "https://private-api.run.app:443", "https://private-api.run.app/elsewhere", "https://private-api.run.app.",
])
def test_hosted_api_url_must_target_the_exact_private_run_origin(upstream):
    values = {"CHOREOGRAPH_MCP_RESOURCE": f"{HOSTED_ORIGIN}/mcp", "CHOREOGRAPH_API_URL": upstream}
    with pytest.raises(ValueError, match="MCP_API_CONFIGURATION_INVALID"):
        configuration(values, HOSTED_ORIGIN)


def test_direct_and_relayed_mcp_have_independent_discovery_and_grants():
    origin = "http://localhost:45863"
    issuer = "http://localhost:45860"
    guides = FixtureWorkspace().guides
    direct, business = f"{origin}/mcp", f"{origin}/mcp/business"
    relay, relay_business = f"{issuer}/mcp", f"{issuer}/mcp/business"
    credentials = {direct: "c" * 64, business: "b" * 64, relay: "r" * 64, relay_business: "o" * 64}

    class Gateway(WorkspaceGateway):
        async def _post(self, operation, fields, token):
            if token != credentials[self.resource]:
                raise DomainError("MCP_CONNECT_REQUIRED", "Connect this assistant to your Juniper demo first.", 401)
            if operation == "verify_grant":
                return {"client_id": "role-fixture", "expires_at": 4102444800, "scope": self.scope}
            return {"fields": fields}

    gateways = [
        Gateway("http://localhost:45861", direct, guides, scope=CUSTOMER_SCOPE),
        Gateway("http://localhost:45861", business, guides, scope=BUSINESS_SCOPE),
    ]
    security = TransportSecuritySettings(allowed_hosts=["localhost:45863"], allowed_origins=[origin])
    app = http_app(issuer, security, *gateways)
    api_origin = "http://127.0.0.1:45861"
    api_security = TransportSecuritySettings(allowed_hosts=["127.0.0.1:45861"], allowed_origins=[issuer])
    api = http_app(
        issuer, api_security,
        Gateway(api_origin, relay, guides, scope=CUSTOMER_SCOPE),
        Gateway(api_origin, relay_business, guides, scope=BUSINESS_SCOPE),
    )

    async def exercise():
        async def request(client, path, token=None, method="tools/list", **params):
            headers = {"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-11-25"}
            if token:
                headers["authorization"] = f"Bearer {token}"
            return await client.post(path, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                     headers=headers)

        async with (
            app.router.lifespan_context(app), api.router.lifespan_context(api),
            httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url=origin) as direct_client,
            httpx.AsyncClient(transport=httpx.ASGITransport(api), base_url=api_origin) as api_client,
        ):
            for client, public_origin, path, scope, expected in (
                (direct_client, origin, "/mcp", CUSTOMER_SCOPE, NAMES),
                (direct_client, origin, "/mcp/business", BUSINESS_SCOPE, BUSINESS_NAMES),
                (api_client, issuer, "/mcp", CUSTOMER_SCOPE, NAMES),
                (api_client, issuer, "/mcp/business", BUSINESS_SCOPE, BUSINESS_NAMES),
            ):
                endpoint = public_origin + path
                metadata_path = f"/.well-known/oauth-protected-resource{path}"
                discovery = await client.get(metadata_path, headers={"origin": public_origin})
                assert discovery.json()["scopes_supported"] == [scope]
                assert discovery.json()["resource"] == endpoint
                challenge = await request(client, path)
                assert challenge.status_code == 401
                assert public_origin + metadata_path in challenge.headers["www-authenticate"]
                for other, credential in credentials.items():
                    if other != endpoint:
                        assert (await request(client, path, credential)).status_code == 401
                listed = await request(client, path, credentials[endpoint])
                assert listed.status_code == 200, listed.text
                assert {tool["name"] for tool in listed.json()["result"]["tools"]} == expected

            wrong_origin = await api_client.get(
                "/.well-known/oauth-protected-resource/mcp/business", headers={"origin": origin},
            )
            assert wrong_origin.status_code == 403
            details = await request(api_client, "/mcp/business", credentials[relay_business], "tools/call",
                                    name="get_business_weekly_stats",
                                    arguments={"week_start": "2026-12-07", "day": "2026-12-09"})
            assert details.json()["result"]["structuredContent"]["fields"] == {
                "week_start": "2026-12-07", "day": "2026-12-09",
            }

    asyncio.run(exercise())


if __name__ == "__main__":
    create_server(FixtureWorkspace()).run(transport="stdio")
