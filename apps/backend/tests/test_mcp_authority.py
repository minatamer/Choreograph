"""The same guest owns assistant activity, browser approval and the reservation."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import anyio
import pytest
from fastapi.testclient import TestClient
from test_mcp_oauth import CALLBACK, LOCAL_CLIENT, RESOURCE, FixtureVerification, exchange, issue_code
from test_requests import NOW

from choreograph.api import create_app
from choreograph.errors import DomainError
from choreograph.mcp.admission import GrantAdmission
from choreograph.mcp.configuration import McpConfiguration
from choreograph.mcp.guides import GuideIndex
from choreograph.mcp.mounted import MountedGateway
from choreograph.mcp.oauth import OAuthClient
from choreograph.models import Reservation
from choreograph.persistence import Session

pytestmark = pytest.mark.parametrize("database", ["objects"], indirect=True)
SOURCE = Path(__file__).resolve().parents[3] / "assets" / "knowledge"
CALLER = "authorized-local-mcp-caller"


@pytest.fixture
def guest(database):
    engine, settings = database
    clock = [NOW]
    verification = FixtureVerification()
    config = McpConfiguration(
        RESOURCE,
        lambda proof: proof == CALLER,
        {LOCAL_CLIENT: OAuthClient("Local SDK fixture", (CALLBACK,))},
    )
    app = create_app(settings, engine, lambda: clock[0], verification_provider=verification, mcp_config=config)
    headers = {"x-choreograph-bridge": settings.bridge_secret, "origin": settings.origin}
    with TestClient(app) as client:
        started = start(client, headers, verification)
        yield app, engine, client, headers, started, verification, clock


@pytest.fixture(scope="module")
def guide_index():
    return GuideIndex.from_directory(SOURCE)


def start(client, bridge, verification, timezone="Asia/Kathmandu"):
    created = client.post(
        "/v1/session", headers={**bridge, **verification.proof("workspace")}, json={"timezone": timezone},
    )
    assert created.status_code == 200, created.json()
    return created.json()


def linked_token(guest, *, allow_direct_booking=None):
    response = exchange(guest, issue_code(guest, allow_direct_booking=allow_direct_booking))
    assert response.status_code == 200, response.json()
    return response.json()["access_token"]


def internal(client, bearer, operation, fields=None, *, caller=CALLER):
    return client.post(
        "/internal/mcp",
        headers={"authorization": f"Bearer {bearer}", "x-choreograph-mcp-caller": caller},
        json={"operation": operation, "fields": fields or {}},
    )


def snapshot(client, bridge):
    response = client.get("/v1/session", headers=bridge)
    assert response.status_code == 200, response.json()
    return response.json()


def state_command(client, bridge, state, path, **fields):
    return client.post(
        path,
        headers={**bridge, "x-csrf-token": state["csrf"], "idempotency-key": str(uuid4())},
        json={"generation": state["generation"], "revision": state["revision"], **fields},
    )


def preferred_offer(client, bearer):
    reply = internal(
        client, bearer, "find_appointments",
        {"service": "regular", "bedrooms": 2, "oven": True, "period": "morning"},
    )
    assert reply.status_code == 200, reply.json()
    result = reply.json()
    assert result["quote"]["cents"] == 10500 and result["quote"]["minutes"] == 150
    assert len(result["days"]) == 7
    slot = next(slot for day in result["days"] for slot in day["slots"])
    assert slot["start"].endswith("+05:45") and set(slot) == {"start", "end", "offer_ref"}
    assert all(set(day) == {"date", "weekday", "status", "slots"} for day in result["days"])
    return slot


def test_private_mcp_caller_is_rejected_before_storage(guest, monkeypatch):
    app, _, client, _, _, _, _ = guest

    def unopened_store():
        pytest.fail("MCP caller rejection opened the workspace store")

    monkeypatch.setattr(app.state, "unit_of_work", unopened_store)
    refused = internal(client, "fixture-bearer", "list_services", caller="different-service")
    assert refused.status_code == 403 and refused.json()["code"] == "MCP_SERVICE_REQUIRED"


def test_mounted_handshake_does_not_take_the_workspace_write_lease(guest, guide_index, monkeypatch):
    app, engine, client, bridge, _, _, _ = guest
    bearer = linked_token(guest, allow_direct_booking=True)
    slot = preferred_offer(client, bearer)
    gateway = MountedGateway(app, RESOURCE, guide_index)
    state = snapshot(client, bridge)
    lease_attempts = []

    def busy_workspace(name, **_options):
        lease_attempts.append(name)
        raise DomainError("WRITE_RETRY", "Another workspace command holds the lease.", 409)

    with monkeypatch.context() as patch:
        patch.setattr(engine, "acquire", busy_workspace)
        access = anyio.run(gateway.verify_token, bearer)
        assert access is not None and str(access.resource) == RESOURCE
        assert not lease_attempts

        booking = internal(client, bearer, "book_appointment", {"offer_ref": slot["offer_ref"]})
        assert booking.status_code == 409 and booking.json()["code"] == "WRITE_RETRY"
        assert lease_attempts == [f"workspace-{state['workspace_id']}"]
    assert snapshot(client, bridge)["requests"] == []
    disconnected = client.post(
        "/v1/mcp/disconnect", headers={**bridge, "x-csrf-token": state["csrf"]},
        json={"generation": state["generation"], "grant_id": state["mcp"]["grants"][0]["id"]},
    )
    assert disconnected.status_code == 200
    assert anyio.run(gateway.verify_token, bearer) is None


def test_verified_grant_budget_bounds_activity_and_recovers_without_a_session_write(guest, monkeypatch):
    app, _, client, bridge, _, _, _ = guest
    bearer = linked_token(guest)
    second = linked_token(guest)
    now = [0.0]
    monkeypatch.setattr(app.state, "mcp_admission", GrantAdmission(capacity=3, clock=lambda: now[0]))
    assert internal(client, bearer, "get_quote", {"service": "regular", "bedrooms": 2}).status_code == 200
    previous = snapshot(client, bridge)["revision"]
    refused = internal(client, bearer, "list_services")
    assert refused.status_code == 429 and refused.json()["code"] == "MCP_RATE_LIMITED"
    assert internal(client, bearer, "verify_grant").status_code == 200
    assert internal(client, second, "list_services").status_code == 200
    now[0] = 1.0
    assert internal(client, bearer, "list_services").status_code == 200
    assert snapshot(client, bridge)["revision"] == previous


def test_grant_counter_pressure_never_restores_an_active_burst(guest):
    now = [0.0]
    admission = GrantAdmission(capacity=3, max_grants=1, clock=lambda: now[0])
    assert admission.take("first-fixture", 3)
    assert not admission.take("second-fixture", 1)
    assert not admission.take("first-fixture", 1)
    now[0] = 3.0
    assert admission.take("second-fixture", 3)


def prepare(client, bearer):
    slot = preferred_offer(client, bearer)
    reply = internal(client, bearer, "prepare_booking", {"offer_ref": slot["offer_ref"]})
    assert reply.status_code == 200, reply.json()
    review = reply.json()
    assert review["start"] == slot["start"]
    assert review["status"] == "pending_review"
    assert (
        internal(client, bearer, "prepare_booking", {"offer_ref": slot["offer_ref"]}).json()["ref"]
        == review["ref"]
    )
    return review


@pytest.mark.parametrize("ending", ["expired", "disconnected"])
def test_matching_customer_review_stays_behind_confirmation_fence(guest, ending):
    _, _, client, bridge, _, _, clock = guest
    bearer = linked_token(guest)
    review = prepare(client, bearer)
    if ending == "expired":
        clock[0] += timedelta(minutes=11)
    else:
        state = snapshot(client, bridge)
        grant_id = state["mcp"]["grants"][0]["id"]
        revoked = state_command(client, bridge, state, "/v1/mcp/disconnect", grant_id=grant_id)
        assert revoked.status_code == 200
        assert internal(client, bearer, "list_services").status_code == 401
    state = snapshot(client, bridge)
    assert state["mcp"]["review"]["status"] == "expired"
    for path in ("/v1/bookings", "/v1/requests"):
        ordinary = state_command(client, bridge, state, path, accept_quote=True)
        assert ordinary.status_code == 409 and ordinary.json()["code"] == "MCP_REVIEW_REQUIRED"
    closed = state_command(client, bridge, state, "/v1/mcp/review", decision="dismiss", review_ref=review["ref"])
    assert closed.status_code == 200 and not closed.json()["state"]["requests"]


def test_real_customer_tools_share_the_booked_record_with_the_original_browser(guest, guide_index):
    app, _, client, bridge, initial, _, _ = guest
    assert client.get("/v1/mcp/status", headers=bridge).json()["connected"] is False
    bearer = linked_token(guest)

    verify = internal(client, bearer, "verify_grant")
    assert verify.status_code == 200
    assert verify.json()["client_id"] == LOCAL_CLIENT
    catalogue = internal(client, bearer, "list_services")
    assert catalogue.status_code == 200
    assert {service["id"] for service in catalogue.json()["services"]} == {"regular", "deep", "move-out"}
    assert "workspace_id" not in catalogue.json()

    matches = [asdict(hit) for hit in guide_index.search("Will you shampoo a stained rug?")]
    search = internal(client, bearer, "search_service_guides", {"passages": matches})
    assert search.status_code == 200, search.json()
    citation = next(item for item in search.json()["passages"] if "Carpet shampooing" in item["excerpt"])
    assert citation["page"] == 2
    assert citation["href"].endswith(f"/documents/{citation['version_id']}/source#page=2")
    assert snapshot(client, bridge)["mcp"]["result"]["kind"] == "guides"
    source = client.get(f"/v1/documents/{citation['version_id']}/source", headers=bridge)
    assert source.status_code == 200 and source.content.startswith(b"%PDF")
    forged = internal(
        client, bearer, "search_service_guides", {"passages": [{**matches[0], "excerpt": "Fabricated evidence"}]},
    )
    assert forged.status_code == 200 and forged.json() == {"status": "no_match", "passages": []}

    quote = internal(client, bearer, "get_quote", {"service": "regular", "bedrooms": 2, "oven": True})
    assert quote.status_code == 200, quote.json()
    assert quote.json()["quote"]["cents"] == 10500 and quote.json()["quote"]["minutes"] == 150
    assert snapshot(client, bridge)["mcp"]["result"]["quote"]["cents"] == 10500

    review = prepare(client, bearer)
    assert parse_qs(urlsplit(review["review_url"]).query) == {"mcp_review": [review["ref"]]}
    assert urlsplit(review["review_url"]).netloc == urlsplit(app.state.settings.origin).netloc
    pending = snapshot(client, bridge)
    check = client.get("/v1/mcp/status", headers=bridge)
    assert check.status_code == 200 and check.headers["cache-control"] == "no-store"
    assert check.json() == {
        "workspace_id": initial["workspace_id"], "generation": initial["generation"],
        "revision": pending["revision"], "connected": True,
    }
    assert pending["mcp"]["review"]["ref"] == review["ref"] and not pending["requests"]
    assert len(pending["calendar"]) == len(initial["calendar"])
    direct_book = state_command(client, bridge, pending, "/v1/bookings", accept_quote=True)
    assert direct_book.status_code == 409 and direct_book.json()["code"] == "MCP_REVIEW_REQUIRED"

    confirm = state_command(client, bridge, pending, "/v1/mcp/review", decision="confirm", review_ref=review["ref"])
    assert confirm.status_code == 200, confirm.json()
    receipt = confirm.json()["receipt"]
    assert receipt["action"] == "confirmed" and receipt["status"] == "accepted"
    assert receipt["crm_state"] == "not_connected"
    tool_status = internal(client, bearer, "get_booking_status", {"review_ref": review["ref"]})
    assert tool_status.status_code == 200
    assert tool_status.json()["status"] == "confirmed" and tool_status.json()["receipt"] == receipt
    replay = state_command(client, bridge, pending, "/v1/mcp/review", decision="confirm", review_ref=review["ref"])
    assert replay.status_code == 200 and replay.json()["receipt"] == receipt and replay.json()["replayed"] is True

    saved = snapshot(client, bridge)
    assert saved["mcp"]["review"]["status"] == "confirmed"
    assert len(saved["requests"]) == 1 and saved["requests"][0]["booking"]["id"] == receipt["booking_id"]
    confirmed = [booking for booking in saved["calendar"] if booking["id"] == receipt["booking_id"]]
    assert len(confirmed) == 1 and confirmed[0]["state"] == "confirmed"
    assert saved["requests"][0]["id"] == confirmed[0]["enquiry_id"]
    assert saved["workspace_id"] == initial["workspace_id"] and saved["timezone"] == initial["timezone"]


def test_service_proof_and_guest_grant_each_require_their_own_boundary(guest):
    _, _, client, bridge, state, _, _ = guest
    bearer = linked_token(guest)
    wrong_principal = internal(client, bearer, "list_services", caller="untrusted-service")
    assert wrong_principal.status_code == 403 and wrong_principal.json()["code"] == "MCP_SERVICE_REQUIRED"
    wrong_grant = internal(client, "x" * 48, "list_services")
    assert wrong_grant.status_code == 401 and wrong_grant.json()["code"] == "MCP_CONNECT_REQUIRED"
    browser_cookie = client.cookies.get("choreograph_guest")
    assert internal(client, browser_cookie, "list_services").status_code == 401
    client_as_service = client.post(
        "/v1/bookings", headers={"x-choreograph-mcp-caller": CALLER, "authorization": f"Bearer {bearer}"},
        json={"generation": state["generation"], "revision": state["revision"], "accept_quote": True},
    )
    assert client_as_service.status_code == 403 and client_as_service.json()["code"] == "BRIDGE_REQUIRED"
    forbidden_tool = internal(client, bearer, "cancel_booking")
    assert forbidden_tool.status_code == 422
    assert not snapshot(client, bridge)["requests"]


def test_direct_booking_commits_once_without_browser_approval(guest):
    app, _, original, bridge, _, _, _ = guest
    bearer = linked_token(guest, allow_direct_booking=True)
    fields = {"offer_ref": preferred_offer(original, bearer)["offer_ref"]}
    before = snapshot(original, bridge)
    assert not before["requests"] and before["mcp"]["review"] is None
    launch = Barrier(2, timeout=5)

    def book(client):
        launch.wait()
        return internal(client, bearer, "book_appointment", fields)

    with TestClient(app) as duplicate, ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(book, original)
        second = pool.submit(book, duplicate)
        responses = [first.result(timeout=15), second.result(timeout=15)]
    assert all(response.status_code in {200, 409} for response in responses)
    bookings = [response.json() for response in responses if response.status_code == 200]
    initial = next(booking for booking in bookings if not booking["replayed"])
    assert all(booking["receipt"] == initial["receipt"] for booking in bookings)
    assert initial["status"] == "confirmed" and initial["receipt"]["action"] == "confirmed"
    assert initial["quote"]["cents"] == 10500 and initial["start"].endswith("+05:45")
    assert parse_qs(urlsplit(initial["manage_url"]).query) == {
        "view": ["customer"], "booking": [initial["request_id"]],
    }

    replay = internal(original, bearer, "book_appointment", fields)
    assert replay.status_code == 200 and replay.json() == {**initial, "replayed": True}
    saved = snapshot(original, bridge)
    assert saved["mcp"]["review"]["status"] == "confirmed"
    assert len(saved["requests"]) == 1 and len(saved["calendar"]) == len(before["calendar"]) + 1
    customer = saved["requests"][0]["booking"]
    assert customer["id"] == initial["receipt"]["booking_id"]
    assert next(row for row in saved["calendar"] if row["id"] == customer["id"]) == customer
    status = internal(original, bearer, "get_booking_status", {"review_ref": initial["ref"]})
    assert status.json()["receipt"] == initial["receipt"]
    reviewed = internal(original, bearer, "prepare_booking", fields)
    assert reviewed.json()["ref"] == initial["ref"] and reviewed.json()["status"] == "confirmed"


def test_direct_booking_can_neither_use_another_grants_offer_nor_act_on_a_review_only_grant(guest):
    _, _, client, bridge, _, _, _ = guest
    basic = linked_token(guest)
    enabled = linked_token(guest, allow_direct_booking=True)
    fields = {"offer_ref": preferred_offer(client, basic)["offer_ref"]}
    pending = internal(client, basic, "prepare_booking", fields).json()
    assert pending["status"] == "pending_review"
    before = snapshot(client, bridge)

    refused = internal(client, basic, "book_appointment", fields)
    assert refused.status_code == 403 and refused.json()["code"] == "MCP_BOOKING_PERMISSION_REQUIRED"
    for offer_ref in (fields["offer_ref"], str(uuid4())):
        refused = internal(client, enabled, "book_appointment", {"offer_ref": offer_ref})
        assert refused.status_code == 409 and refused.json()["code"] == "MCP_OFFER_EXPIRED"
    after = snapshot(client, bridge)
    assert after["revision"] == before["revision"] and not after["requests"]
    assert after["mcp"]["review"]["ref"] == pending["ref"] and after["mcp"]["review"]["status"] == "pending_review"


def test_direct_booking_rejects_stale_or_disconnected_offers(guest):
    _, _, client, bridge, _, _, clock = guest
    enabled = linked_token(guest, allow_direct_booking=True)
    fields = {"offer_ref": preferred_offer(client, enabled)["offer_ref"]}
    clock[0] += timedelta(minutes=11)
    refused = internal(client, enabled, "book_appointment", fields)
    assert refused.status_code == 409 and refused.json()["code"] == "MCP_OFFER_EXPIRED"

    fields = {"offer_ref": preferred_offer(client, enabled)["offer_ref"]}
    before = snapshot(client, bridge)
    revoked = state_command(client, bridge, before, "/v1/mcp/disconnect", grant_id=before["mcp"]["grants"][0]["id"])
    assert revoked.status_code == 200
    refused = internal(client, enabled, "book_appointment", fields)
    assert refused.status_code == 401 and refused.json()["code"] == "MCP_CONNECT_REQUIRED"
    saved = snapshot(client, bridge)
    assert not saved["requests"] and saved["calendar"] == before["calendar"]


def test_direct_booking_rechecks_staff_and_leaves_the_draft_when_time_became_occupied(guest):
    _, engine, client, bridge, _, _, _ = guest
    enabled = linked_token(guest, allow_direct_booking=True)
    slot = preferred_offer(client, enabled)
    before = snapshot(client, bridge)
    with Session(engine) as db, db.begin():
        for staff in ("ada", "noah"):
            db.add(Reservation(
                workspace_id=UUID(before["workspace_id"]), staff_id=staff,
                starts_at=datetime.fromisoformat(slot["start"]), ends_at=datetime.fromisoformat(slot["end"]),
                state="blocked", label="Existing appointment",
            ))
    refused = internal(client, enabled, "book_appointment", {"offer_ref": slot["offer_ref"]})
    assert refused.status_code == 409 and refused.json()["code"] == "TIME_OCCUPIED"
    saved = snapshot(client, bridge)
    assert saved["revision"] == before["revision"] and saved["draft"] == before["draft"]
    assert saved["mcp"]["review"] is None and not saved["requests"]


def test_direct_booking_replay_survives_pruning_temporary_reviews(guest, monkeypatch):
    from choreograph.mcp import authority

    monkeypatch.setattr(authority, "MAX_REVIEWS", 2)
    _, _, client, bridge, _, _, _ = guest
    enabled = linked_token(guest, allow_direct_booking=True)
    fields = {"offer_ref": preferred_offer(client, enabled)["offer_ref"]}
    original = internal(client, enabled, "book_appointment", fields).json()
    assert original["status"] == "confirmed"
    for bedrooms in (1, 3):
        days = internal(client, enabled, "find_appointments", {"service": "regular", "bedrooms": bedrooms}).json()["days"]
        slot = next(slot for day in days for slot in day["slots"])
        review = internal(client, enabled, "prepare_booking", {"offer_ref": slot["offer_ref"]})
        assert review.status_code == 200 and review.json()["status"] == "pending_review"
    replay = internal(client, enabled, "book_appointment", fields)
    assert replay.status_code == 200 and replay.json() == {**original, "replayed": True}
    saved = snapshot(client, bridge)
    assert len(saved["requests"]) == 1
    assert saved["mcp"]["review"]["status"] == "pending_review"


def test_other_guest_and_other_grant_cannot_approve_or_read_the_review(guest):
    app, engine, client, bridge, _, verification, clock = guest
    bearer = linked_token(guest)
    review = prepare(client, bearer)
    with TestClient(app) as other:
        stranger = start(other, bridge, verification)
        denial = state_command(
            other, bridge, stranger, "/v1/mcp/review", decision="confirm", review_ref=review["ref"],
        )
        assert denial.status_code == 404
        assert not snapshot(other, bridge)["requests"]

        credentials = (app, engine, other, bridge, stranger, verification, clock)
        other_grant = linked_token(credentials)
        tool_status = internal(other, other_grant, "get_booking_status", {"review_ref": review["ref"]})
        assert tool_status.status_code == 404

    pending = snapshot(client, bridge)
    assert pending["mcp"]["review"]["status"] == "pending_review" and not pending["requests"]


def test_concurrent_browser_confirmations_converge_on_one_booking(guest):
    app, _, original, bridge, _, _, _ = guest
    bearer = linked_token(guest)
    review = prepare(original, bearer)
    state = snapshot(original, bridge)
    launch = Barrier(2, timeout=5)

    def confirm(tab):
        launch.wait()
        return state_command(tab, bridge, state, "/v1/mcp/review", decision="confirm", review_ref=review["ref"])

    with TestClient(app) as duplicate, ThreadPoolExecutor(max_workers=2) as pool:
        duplicate.cookies.update(original.cookies)
        first = pool.submit(confirm, original)
        second = pool.submit(confirm, duplicate)
        responses = [first.result(timeout=15), second.result(timeout=15)]
    assert all(response.status_code in {200, 409} for response in responses)
    completed = [response.json()["receipt"] for response in responses if response.status_code == 200]
    assert completed and all(receipt == completed[0] for receipt in completed)
    replay = state_command(original, bridge, state, "/v1/mcp/review", decision="confirm", review_ref=review["ref"])
    assert replay.status_code == 200 and replay.json()["receipt"] == completed[0]
    saved = snapshot(original, bridge)
    assert len(saved["requests"]) == 1
    assert saved["requests"][0]["booking"]["id"] == completed[0]["booking_id"]


def test_dismissed_stale_and_expired_reviews_do_not_book(guest):
    _, _, client, bridge, _, _, clock = guest
    bearer = linked_token(guest)
    first = prepare(client, bearer)
    pending = snapshot(client, bridge)
    dismiss = state_command(client, bridge, pending, "/v1/mcp/review", decision="dismiss", review_ref=first["ref"])
    assert dismiss.status_code == 200 and dismiss.json()["state"]["mcp"]["review"]["status"] == "dismissed"
    denied = state_command(
        client, bridge, dismiss.json()["state"], "/v1/mcp/review", decision="confirm", review_ref=first["ref"],
    )
    assert denied.status_code == 409

    clock[0] += timedelta(minutes=11)
    stale = prepare(client, bearer)
    pending = snapshot(client, bridge)
    saved = client.put(
        "/v1/draft",
        headers={**bridge, "x-csrf-token": pending["csrf"], "idempotency-key": str(uuid4())},
        json={"generation": pending["generation"], "revision": pending["revision"], "service": "deep"},
    )
    assert saved.status_code == 200, saved.json()
    assert internal(client, bearer, "get_booking_status", {"review_ref": stale["ref"]}).json()["status"] == "stale"
    denied = state_command(
        client, bridge, saved.json()["state"], "/v1/mcp/review", decision="confirm", review_ref=stale["ref"],
    )
    assert denied.status_code == 409 and denied.json()["code"] == "MCP_REVIEW_STALE"

    clock[0] += timedelta(minutes=11)
    expired = prepare(client, bearer)
    pending = snapshot(client, bridge)
    clock[0] += timedelta(minutes=11)
    denied = state_command(client, bridge, pending, "/v1/mcp/review", decision="confirm", review_ref=expired["ref"])
    assert denied.status_code == 409 and denied.json()["code"] == "MCP_REVIEW_STALE"
    saved = snapshot(client, bridge)
    assert saved["mcp"]["review"]["status"] == "expired" and not saved["requests"]
