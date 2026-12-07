"""Both customer and Business credentials traverse real protected HTTP to one browser workspace."""

import asyncio
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from threading import Barrier
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.transport_security import TransportSecuritySettings
from test_mcp_authority import CALLER, SOURCE, prepare, snapshot, start, state_command
from test_mcp_oauth import (
    BUSINESS_RESOURCE,
    CALLBACK,
    LOCAL_CLIENT,
    RESOURCE,
    FixtureVerification,
    exchange,
    issue_code,
)
from test_mcp_oauth import request as oauth_request

from choreograph.api import create_app
from choreograph.mcp.__main__ import http_app
from choreograph.mcp.configuration import BUSINESS_SCOPE, CUSTOMER_SCOPE, McpConfiguration, business_resource
from choreograph.mcp.gateway import WorkspaceGateway
from choreograph.mcp.guides import GuideIndex
from choreograph.mcp.oauth import OAuthClient
from choreograph.models import Reservation, Workspace
from choreograph.persistence import Session, workspace_lock

pytestmark = pytest.mark.parametrize("database", ["objects"], indirect=True)


def _url(listener):
    listener.bind(("127.0.0.1", 0))
    return f"http://127.0.0.1:{listener.getsockname()[1]}"


@asynccontextmanager
async def _running(*apps):
    servers = [uvicorn.Server(uvicorn.Config(app, lifespan=lifespan, access_log=False, log_level="warning",
                                            timeout_graceful_shutdown=2)) for app, _, lifespan in apps]
    tasks = [asyncio.create_task(server.serve(sockets=[selected[1]]))
             for server, selected in zip(servers, apps, strict=True)]
    try:
        async with asyncio.timeout(5):
            while not all(server.started for server in servers):
                if any(task.done() for task in tasks):
                    raise RuntimeError("An isolated MCP listener stopped before readiness")
                await asyncio.sleep(.01)
        yield
    finally:
        for server in servers:
            server.should_exit = True
        async with asyncio.timeout(6):
            await asyncio.gather(*tasks)


async def _call(client, name, **fields):
    result = await client.call_tool(name, fields)
    assert not result.is_error, result.content
    return result.structured_content


def _token(guest, resource, scope):
    params = oauth_request(resource=resource, scope=scope)
    response = exchange(guest, issue_code(guest, params), resource=resource)
    assert response.status_code == 200
    return response.json()["access_token"]


def _owner_internal(browser, token, operation, **fields):
    return browser.post("/internal/mcp", headers={"authorization": f"Bearer {token}", "x-choreograph-mcp-caller": CALLER},
                        json={"resource": BUSINESS_RESOURCE, "operation": operation, "fields": fields})


@pytest.fixture
def existing_booking(database):
    engine, settings = database
    clock = [datetime.now(UTC)]
    verification = FixtureVerification()
    config = McpConfiguration(RESOURCE, lambda proof: proof == CALLER,
                              {LOCAL_CLIENT: OAuthClient("Local SDK fixture", (CALLBACK,))},
                              business_resource=BUSINESS_RESOURCE)
    app = create_app(settings, engine, lambda: clock[0], verification_provider=verification, mcp_config=config)
    bridge = {"x-choreograph-bridge": settings.bridge_secret, "origin": settings.origin}
    with TestClient(app) as browser:
        initial = start(browser, bridge, verification)
        guest = (app, engine, browser, bridge, initial, verification, clock)
        customer = _token(guest, RESOURCE, CUSTOMER_SCOPE)
        owner = _token(guest, BUSINESS_RESOURCE, BUSINESS_SCOPE)
        prepared = prepare(browser, customer)
        confirmed = state_command(browser, bridge, snapshot(browser, bridge), "/v1/mcp/review",
                                  decision="confirm", review_ref=prepared["ref"])
        assert confirmed.status_code == 200, confirmed.json()
        yield guest, owner, confirmed.json()["state"]["requests"][0]


def test_business_review_concurrent_confirmation_saves_one_receipt(existing_booking):
    guest, token, booking = existing_booking
    _, _, browser, bridge, *_ = guest
    payload = {"request_id": booking["id"], "request_revision": booking["revision"], "action": "complete"}
    review = _owner_internal(browser, token, "prepare_business_booking_action", **payload).json()
    before = snapshot(browser, bridge)
    start_together = Barrier(2, timeout=5)

    def confirm():
        start_together.wait()
        return state_command(browser, bridge, before, "/v1/mcp/business-review", decision="confirm", review_ref=review["ref"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        votes = [pool.submit(confirm) for _ in range(2)]
        replies = [vote.result(timeout=12) for vote in votes]
    assert all(reply.status_code in {200, 409} for reply in replies)
    receipts = [reply.json()["receipt"] for reply in replies if reply.status_code == 200]
    assert receipts and all(receipt == receipts[0] for receipt in receipts)
    for reply in replies:
        if reply.status_code == 409:
            assert reply.json()["code"] in {"STALE_REVISION", "WRITE_RETRY"}
    replay = state_command(browser, bridge, before, "/v1/mcp/business-review", decision="confirm", review_ref=review["ref"])
    assert replay.status_code == 200 and replay.json()["replayed"] and replay.json()["receipt"] == receipts[0]
    after = snapshot(browser, bridge)
    assert after["revision"] == before["revision"] + 1
    assert after["requests"][0]["revision"] == booking["revision"] + 1


def test_business_dismiss_requires_a_current_snapshot(existing_booking):
    guest, token, booking = existing_booking
    _, _, browser, bridge, *_ = guest
    before = snapshot(browser, bridge)
    payload = {"request_id": booking["id"], "request_revision": booking["revision"], "action": "complete"}
    review = _owner_internal(browser, token, "prepare_business_booking_action", **payload).json()
    stale = state_command(browser, bridge, before, "/v1/mcp/business-review", decision="dismiss", review_ref=review["ref"])
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_REVISION"
    assert _applied(browser, bridge, review, decision="dismiss")["state"]["mcp"]["business_review"]["status"] == "dismissed"


def test_business_review_cannot_follow_a_different_grant_or_workspace(existing_booking):
    guest, token, booking = existing_booking
    app, _, browser, bridge, _, verification, _ = guest
    payload = {"request_id": booking["id"], "request_revision": booking["revision"], "action": "complete"}
    review = _owner_internal(browser, token, "prepare_business_booking_action", **payload).json()
    first_owner = snapshot(browser, bridge)["mcp"]["business_grants"][0]
    other = _token(guest, BUSINESS_RESOURCE, BUSINESS_SCOPE)
    foreign = _owner_internal(browser, other, "get_business_booking_action_status", review_ref=review["ref"])
    assert foreign.status_code == 404
    with TestClient(app) as unrelated:
        start(unrelated, bridge, verification)
        assert unrelated.get(f"/v1/mcp/business-review/{review['ref']}", headers=bridge).status_code == 404
    state = snapshot(browser, bridge)
    revoked = state_command(browser, bridge, state, "/v1/mcp/disconnect", grant_id=first_owner["id"])
    assert revoked.status_code == 200
    assert _owner_internal(browser, token, "get_business_overview").status_code == 401
    assert _owner_internal(browser, other, "get_business_overview").status_code == 200
    refused = state_command(browser, bridge, revoked.json()["state"], "/v1/mcp/business-review",
                            decision="confirm", review_ref=review["ref"])
    assert refused.status_code == 409 and refused.json()["code"] == "MCP_REVIEW_STALE"
    assert snapshot(browser, bridge)["requests"][0] == booking


@pytest.mark.parametrize("end_review", ["expiry", "reset"])
def test_pending_business_review_loses_authority_after_expiry_or_reset(existing_booking, end_review):
    guest, token, booking = existing_booking
    _, _, browser, bridge, _, verification, clock = guest
    review = _owner_internal(browser, token, "prepare_business_booking_action", request_id=booking["id"],
                             request_revision=booking["revision"], action="complete").json()
    if end_review == "expiry":
        clock[0] += timedelta(minutes=11)
        published = _owner_internal(browser, token, "get_business_booking_action_status", review_ref=review["ref"])
        assert published.json()["status"] == "expired"
        state = snapshot(browser, bridge)
        reply = state_command(browser, bridge, state, "/v1/mcp/business-review", decision="confirm", review_ref=review["ref"])
        assert reply.status_code == 409 and reply.json()["code"] == "MCP_REVIEW_STALE"
        assert snapshot(browser, bridge)["requests"][0] == booking
    else:
        state = snapshot(browser, bridge)
        reset = browser.post("/v1/reset", json={"generation": state["generation"], "timezone": state["timezone"]},
                             headers={**bridge, "x-csrf-token": state["csrf"], **verification.proof("workspace")})
        assert reset.status_code == 200, reset.json()
        assert _owner_internal(browser, token, "get_business_overview").status_code == 401
        assert browser.get(f"/v1/mcp/business-review/{review['ref']}", headers=bridge).status_code == 404
        assert not snapshot(browser, bridge)["requests"]


def test_unavailable_new_time_keeps_the_old_booking(existing_booking):
    guest, token, booking = existing_booking
    _, engine, browser, bridge, initial, *_ = guest
    available = _owner_internal(browser, token, "list_business_requests", request_id=booking["id"]).json()["availability"]
    old_start = datetime.fromisoformat(booking["booking"]["starts_at"])
    slot = next(row for day in available["days"] for row in day["slots"]
                if abs(datetime.fromisoformat(row["preferred_at"]) - old_start) >= timedelta(hours=3))
    prepared = _owner_internal(browser, token, "prepare_business_booking_action", action="reschedule",
                               request_id=booking["id"], request_revision=booking["revision"],
                               preferred_at=slot["preferred_at"], staff_id=slot["staff_ids"][0])
    assert prepared.status_code == 200, prepared.json()
    review = prepared.json()
    with Session(engine, expire_on_commit=False) as db, db.begin():
        workspace = db.get(Workspace, UUID(initial["workspace_id"]), with_for_update=True)
        workspace_lock(db, workspace)
        db.add(Reservation(workspace_id=workspace.id, staff_id=slot["staff_ids"][0], state="blocked",
                           starts_at=datetime.fromisoformat(slot["preferred_at"]),
                           ends_at=datetime.fromisoformat(slot["ends_at"]), label="Conflict fixture"))
        workspace.revision += 1
    result = _applied(browser, bridge, review)
    assert result["receipt"] is None and result["state"]["requests"][0] == booking
    status = _owner_internal(browser, token, "get_business_booking_action_status", review_ref=review["ref"]).json()
    assert status["status"] == "failed" and status["failure_message"]


def _applied(browser, bridge, review, *, decision="confirm"):
    state = snapshot(browser, bridge)
    reply = state_command(browser, bridge, state, "/v1/mcp/business-review", decision=decision, review_ref=review["ref"])
    assert reply.status_code == 200, reply.json()
    return reply.json()


async def _customer_booking(customer, browser, bridge):
    catalogue = await _call(customer, "list_services")
    assert {item["id"] for item in catalogue["services"]} == {"regular", "deep", "move-out"}
    guide = await _call(customer, "search_service_guides", question="Do you shampoo carpets?")
    assert any(passage["page"] == 2 for passage in guide["passages"])
    choices = {"service": "regular", "bedrooms": 2, "oven": True}
    quote = await _call(customer, "get_quote", **choices)
    assert quote["quote"]["cents"] == 10500
    availability = await _call(customer, "find_appointments", **choices, period="morning")
    slot = next(slot for day in availability["days"] for slot in day["slots"])
    review = await _call(customer, "prepare_booking", offer_ref=slot["offer_ref"])
    assert review["status"] == "pending_review"
    pending = snapshot(browser, bridge)
    assert not pending["requests"]
    response = state_command(browser, bridge, pending, "/v1/mcp/review", decision="confirm", review_ref=review["ref"])
    assert response.status_code == 200
    status = await _call(customer, "get_booking_status", review_ref=review["ref"])
    assert status["receipt"] == response.json()["receipt"]
    return status["request_id"], status["receipt"]["booking_id"]


async def _owner_story(owner, customer, browser, bridge, request_id, booking_id):
    names = {tool.name for tool in (await owner.list_tools()).tools}
    assert names == {"get_business_overview", "get_business_weekly_stats", "list_business_appointments",
                     "list_business_requests", "prepare_business_booking_action", "get_business_booking_action_status"}
    state = snapshot(browser, bridge)
    overview = await _call(owner, "get_business_overview")
    assert overview["summary"] == state["summary"] == {
        "requests_count": 1, "awaiting_count": 0, "confirmed_count": 1, "booked_cents": 10500,
    }
    week = await _call(owner, "get_business_weekly_stats", week_start=state["calendar_week_start"])
    assert week["calendar_minutes"] == sum(row["calendar_minutes"] for row in week["days"])
    assert week["calendar_minutes"] == sum(row["calendar_minutes"] for row in week["staff_workload"])
    appointment = (await _call(owner, "list_business_appointments", appointment_id=booking_id))["appointment"]
    assert appointment["request_id"] == request_id and appointment["utc_offset"] == "UTC+05:45"
    listed = await _call(owner, "list_business_requests", service="regular", status="confirmed")
    assert [row["request_id"] for row in listed["requests"]] == [request_id]
    detail = await _call(owner, "list_business_requests", request_id=request_id, staff_id=appointment["staff_id"])
    alternative = next(slot for day in detail["availability"]["days"] for slot in day["slots"]
                       if slot["preferred_at"] != appointment["starts_at"])
    inputs = {"request_id": request_id, "request_revision": detail["request"]["request_revision"],
              "action": "reschedule", "preferred_at": alternative["preferred_at"], "staff_id": appointment["staff_id"]}
    review = await _call(owner, "prepare_business_booking_action", **inputs)
    assert (await _call(owner, "prepare_business_booking_action", **inputs))["ref"] == review["ref"]
    assert parse_qs(urlsplit(review["review_url"]).query)["mcp_business_review"] == [review["ref"]]
    pending = await _call(owner, "get_business_booking_action_status", review_ref=review["ref"])
    assert pending["status"] == "pending_review"
    assert snapshot(browser, bridge)["calendar"] == state["calendar"]
    assert snapshot(browser, bridge)["mcp"]["business_review"] == pending
    applied = _applied(browser, bridge, review)
    assert applied["receipt"]["action"] == "rescheduled" and applied["receipt"]["booking_id"] == booking_id
    assert applied["receipt"]["crm_state"] == "not_connected"
    replay = _applied(browser, bridge, review)
    assert replay["replayed"] and replay["receipt"] == applied["receipt"]
    receipt = await _call(owner, "get_business_booking_action_status", review_ref=review["ref"])
    assert receipt["status"] == "confirmed" and receipt["receipt"] == replay["receipt"]
    assert datetime.fromisoformat(receipt["proposed"]["start"]) == datetime.fromisoformat(alternative["preferred_at"])
    updated = snapshot(browser, bridge)
    assert len(updated["requests"]) == 1
    customer_view = updated["requests"][0]["booking"]
    business_calendar = next(row for row in updated["calendar"] if row["id"] == booking_id)
    assert customer_view == business_calendar
    assert datetime.fromisoformat(customer_view["starts_at"]) == datetime.fromisoformat(alternative["preferred_at"])
    my_bookings = await _call(customer, "list_my_bookings", booking_id=booking_id)
    assert datetime.fromisoformat(my_bookings["bookings"][0]["start"]) == datetime.fromisoformat(alternative["preferred_at"])
    complete_input = {"request_id": request_id, "action": "complete", "request_revision": updated["requests"][0]["revision"]}
    complete = await _call(owner, "prepare_business_booking_action", **complete_input)
    assert _applied(browser, bridge, complete)["receipt"]["action"] == "completed"
    history = browser.get(f"/v1/mcp/business-review/{review['ref']}", headers=bridge)
    assert history.status_code == 200 and history.json()["status"] == "confirmed"


async def _pending_request(owner, browser, bridge, next_action):
    state = snapshot(browser, bridge)
    last_week = state["calendar_last_week_start"]
    week = browser.get(f"/v1/availability?start={last_week}", headers=bridge)
    assert week.status_code == 200, week.json()
    slot = next(slot for day in week.json()["days"] for slot in day["slots"])
    saved = browser.put("/v1/draft", headers={**bridge, "x-csrf-token": state["csrf"],
                                            "idempotency-key": str(uuid4())}, json={
        "generation": state["generation"], "revision": state["revision"],
        "service": "regular", "bedrooms": 2, "oven": True, "preferred_at": slot["start"],
    })
    assert saved.status_code == 200, saved.json()
    queued = state_command(browser, bridge, saved.json()["state"], "/v1/requests", accept_quote=True)
    assert queued.status_code == 200, queued.json()
    request_id = queued.json()["request_id"]
    waiting = await _call(owner, "list_business_requests", status="awaiting_review")
    target = next(row for row in waiting["requests"] if row["request_id"] == request_id)
    options = {"request_id": request_id, "request_revision": target["request_revision"], "action": next_action}
    pending = await _call(owner, "prepare_business_booking_action", **options)
    if next_action == "decline":
        discarded = _applied(browser, bridge, pending, decision="dismiss")
        assert discarded["receipt"] is None
        assert (await _call(owner, "get_business_booking_action_status", review_ref=pending["ref"]))["status"] == "dismissed"
        pending = await _call(owner, "prepare_business_booking_action", **options)
    result = _applied(browser, bridge, pending)
    if next_action == "decline":
        assert result["receipt"]["action"] == "cancelled" and result["receipt"]["booking_id"] is None
    else:
        assert result["receipt"]["action"] == "confirmed"
        after = next(row for row in result["state"]["requests"] if row["id"] == request_id)
        cancel = await _call(owner, "prepare_business_booking_action", request_id=request_id,
                             request_revision=after["revision"], action="cancel")
        assert _applied(browser, bridge, cancel)["receipt"]["action"] == "cancelled"


def test_business_journey_over_protected_streamable_http(database):
    engine, settings = database
    guide_index = GuideIndex.from_directory(SOURCE)
    now = datetime.now(UTC)
    verification = FixtureVerification()
    with socket.socket() as api_listener, socket.socket() as mcp_listener:
        api_url, mcp_origin = _url(api_listener), _url(mcp_listener)
        customer_url = f"{mcp_origin}/mcp"
        owner_url = business_resource(customer_url)
        config = McpConfiguration(customer_url, lambda proof: proof == CALLER,
                                  {LOCAL_CLIENT: OAuthClient("Local SDK fixture", (CALLBACK,))}, business_resource=owner_url)
        api = create_app(settings, engine, lambda: now, verification_provider=verification, mcp_config=config)
        gateway = http_app(settings.origin, TransportSecuritySettings(allowed_hosts=[urlsplit(mcp_origin).netloc]),
                           WorkspaceGateway(api_url, customer_url, guide_index, local_key=CALLER),
                           WorkspaceGateway(api_url, owner_url, guide_index, local_key=CALLER, scope=BUSINESS_SCOPE))
        bridge = {"x-choreograph-bridge": settings.bridge_secret, "origin": settings.origin}
        with TestClient(api) as browser:
            initial = start(browser, bridge, verification)
            guest = (api, engine, browser, bridge, initial, verification, [now])
            customer_token = _token(guest, customer_url, CUSTOMER_SCOPE)
            owner_token = _token(guest, owner_url, BUSINESS_SCOPE)

            async def exercise():
                async with (
                    _running((api, api_listener, "off"), (gateway, mcp_listener, "on")),
                    httpx2.AsyncClient(headers={"authorization": f"Bearer {customer_token}"}, trust_env=False) as shopper,
                    httpx2.AsyncClient(headers={"authorization": f"Bearer {owner_token}"}, trust_env=False) as business,
                    Client(streamable_http_client(customer_url, http_client=shopper), mode="legacy") as customer,
                    Client(streamable_http_client(owner_url, http_client=business), mode="legacy") as owner,
                ):
                    request_id, booking_id = await _customer_booking(customer, browser, bridge)
                    await _owner_story(owner, customer, browser, bridge, request_id, booking_id)
                    await _pending_request(owner, browser, bridge, "approve")
                    await _pending_request(owner, browser, bridge, "decline")
                    overview = await _call(owner, "get_business_overview")
                    assert overview["summary"] == snapshot(browser, bridge)["summary"] == {
                        "requests_count": 3, "awaiting_count": 0, "confirmed_count": 0, "booked_cents": 10500,
                    }

            asyncio.run(exercise())
