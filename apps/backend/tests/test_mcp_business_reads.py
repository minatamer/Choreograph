"""The Business dashboard and connector agree on ordinary and DST calendar data."""

import json
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from choreograph import crm, domain, service
from choreograph.api import create_app
from choreograph.contracts import BookingView, DraftView, RequestView, Summary
from choreograph.errors import DomainError
from choreograph.mcp.business_reads import BusinessSnapshot, business_read, hubspot_readiness
from choreograph.models import Workspace
from choreograph.persistence import Session
from choreograph.sessions import create_workspace

ORIGIN = "http://localhost:45860"
FIXTURE = json.loads((Path(__file__).parent / "fixtures/business-mcp-dashboard.json").read_text(encoding="utf-8"))
NOW = datetime.fromisoformat(FIXTURE["as_of"])


@pytest.fixture
def business():
    workspace = Workspace(id=uuid4(), generation=1, revision=3, timezone=FIXTURE["timezone"])
    grant = SimpleNamespace(id="test-owner-grant")
    state = BusinessSnapshot(
        summary=Summary(requests_count=5, awaiting_count=2, confirmed_count=2, booked_cents=34_500), requests=[],
        calendar=[BookingView.model_validate(row) for row in FIXTURE["calendar"]],
        calendar_week_start=date(2026, 10, 26), calendar_first_week_start=date(2026, 10, 19),
        calendar_last_week_start=date(2026, 11, 23), ready_guides_count=6, hubspot_status="Needs attention",
    )

    def read(operation, fields=None):
        return business_read(None, workspace, grant, operation, fields or {}, NOW, state, ORIGIN,
                             cursor_key="fixture-signing-key")

    return state, workspace, grant, read


def test_overview_matches_business_ui_metrics_and_agenda(business):
    state, _, _, read = business
    result = read("get_business_overview")
    expected = FIXTURE["expected"]
    assert result["summary"] == state.summary.model_dump()
    assert result["today"] == FIXTURE["day"]
    assert [row["appointment_id"] for row in result["today_agenda"]] == expected["today_agenda"]
    assert [row["appointment_id"] for row in result["upcoming_appointments"]] == expected["upcoming"]
    assert result["hubspot_status"] == "Needs attention"
    assert result["booked_value_currency"] == "USD"
    assert "before payment" in result["booked_value_basis"]
    assert result["ready_guides_count"] == 6


@pytest.mark.parametrize(("state", "mode", "label"), (
    (None, "connected", "Not connected"),
    ("detached", "connected", "Not connected"),
    ("setup", "connected", "Finish setup"),
    ("ready", "connected", "Connected"),
    ("ready", "skipped", "Check connection"),
    ("finishing", "connected", "Finishing"),
    ("needs_attention", "connected", "Needs attention"),
))
def test_hubspot_readiness_preserves_dashboard_labels(state, mode, label):
    assert hubspot_readiness(state, mode) == label


@pytest.mark.parametrize("database", ["objects"], indirect=True)
def test_business_agent_snapshot_skips_browser_crm_projection_and_capacity(database, monkeypatch):
    engine, settings = database
    app = create_app(settings, engine, lambda: NOW)
    app.state.crm = SimpleNamespace(provider="hubspot", app_id="configured-app")
    connection = SimpleNamespace(provider="hubspot", app_id="configured-app", state="ready")
    calls = []

    def browser_connection(*_args, **_kwargs):
        calls.append("public_view")
        return {"id": uuid4(), "label": "First-party account label", "provider": "hubspot", "state": "ready",
                "consented": True, "can_uninstall": True, "contact_name": "Demo Guest", "contact_email": "",
                "destination_label": "First-party destination label"}

    def availability(*_args):
        calls.append("available")
        return False

    monkeypatch.setattr(crm, "latest_connection", lambda *_: connection)
    monkeypatch.setattr(crm, "public_view", browser_connection)
    monkeypatch.setattr(crm, "available", availability)
    monkeypatch.setattr(crm, "apply_receipts", lambda *_, **_kwargs: calls.append("apply_receipts"))
    with Session(engine) as db, db.begin():
        workspace, token = create_workspace(db, FIXTURE["timezone"], NOW)
        workspace.crm_mode = "connected"
        service.ensure_seeded(db, workspace, NOW)
        browser = app.state.full_view(db, workspace, token)
        assert calls == ["public_view", "available", "apply_receipts"]
        assert browser.connection.destination_label == "First-party destination label"
        assert browser.crm_available is False

        calls.clear()
        isolated = app.state.business_view(db, workspace, NOW)
        assert calls == []
        assert not hasattr(isolated, "connection") and not hasattr(isolated, "csrf")
        assert isolated.hubspot_status == "Connected"
        assert isolated.ready_guides_count == len(browser.documents)
        assert isolated.calendar == browser.calendar and isolated.summary == browser.summary

        connection.app_id = "older-app"
        assert app.state.business_view(db, workspace, NOW).hubspot_status == "Needs attention"
        assert calls == []


def test_weekly_and_day_stats_match_dashboard_across_dst(business):
    _, _, _, read = business
    result = read("get_business_weekly_stats", {
        "week_start": FIXTURE["week_start"], "day": FIXTURE["day"], "compare_week_start": "2026-11-02",
    })
    expected = FIXTURE["expected"]
    assert result["calendar_minutes"] == expected["calendar_minutes"]
    assert result["service_mix"] == expected["services"]
    assert [day["calendar_minutes"] for day in result["days"]] == expected["daily_minutes"]
    assert {row["staff_id"]: row["calendar_minutes"] for row in result["staff_workload"]} == expected["staff_minutes"]
    assert result["utc_offsets"] == expected["utc_offsets"]
    assert result["comparison"]["calendar_minutes"] == 0
    assert result["comparison"]["service_mix"] == []
    detail = result["day_detail"]
    assert detail["appointments"] == expected["day_detail"]["appointments"]
    assert detail["cancelled"] == expected["day_detail"]["cancelled"]
    assert detail["unavailable"] == expected["day_detail"]["blocked"]
    assert detail["entries"][0]["starts_in_day_at"] == "2026-11-01T00:00:00-04:00"
    assert detail["entries"][0]["ends_in_day_at"] == "2026-11-01T03:00:00-05:00"
    assert detail["entries"][0]["continues_before"]


@pytest.mark.parametrize(("operation", "fields", "code"), (
    ("get_business_overview", {"workspace_id": "other"}, "MCP_FIELDS_INVALID"),
    ("get_business_weekly_stats", {"week_start": "2026-02-31"}, "MCP_FIELDS_INVALID"),
    ("get_business_weekly_stats", {"week_start": "2026-10-24"}, "MCP_WEEK_UNAVAILABLE"),
    ("get_business_weekly_stats", {"week_start": "2026-10-12"}, "MCP_WEEK_UNAVAILABLE"),
    ("get_business_weekly_stats", {"day": "2026-11-02"}, "MCP_DAY_UNAVAILABLE"),
    ("list_business_appointments", {"limit": True}, "MCP_FIELDS_INVALID"),
    ("list_business_appointments", {"limit": 26}, "MCP_FIELDS_INVALID"),
    ("list_business_appointments", {"start": "2026-10-19", "end": "2026-11-28"}, "MCP_RANGE_UNAVAILABLE"),
    ("list_business_requests", {"period": "afternoon"}, "MCP_FIELDS_INVALID"),
))
def test_reads_reject_invalid_or_unbounded_filters(business, operation, fields, code):
    _, _, _, read = business
    with pytest.raises(DomainError, match=code):
        read(operation, fields)


def test_appointments_use_exact_filters_and_cursor_scope(business):
    state, workspace, grant, read = business
    operation = "list_business_appointments"
    query = {"start": "2026-11-01", "end": "2026-11-01", "limit": 1}
    first = read(operation, query)
    cursor = first["next_cursor"]
    assert first["total"] == 4
    assert first["appointments"][0]["appointment_id"] == str(state.calendar[0].id)
    second = read(operation, {**query, "cursor": cursor})
    row = second["appointments"][0]
    assert row["title"] == "Cleaning appointment"
    assert row["status"] == "confirmed"
    assert row["sample"] is True
    assert row["url"].endswith(f"section=calendar&week=2026-10-26&appointment={state.calendar[1].id}")
    assert read(operation, {"appointment_id": str(state.calendar[1].id)})["appointment"] == row
    cancelled = read(operation, {**query, "staff_id": "noah", "status": "cancelled"})
    assert cancelled["appointments"][0]["appointment_id"] == str(state.calendar[3].id)
    for changed in ({"staff_id": "noah"}, {"cursor": ("A" if cursor[0] != "A" else "B") + cursor[1:]}):
        with pytest.raises(DomainError, match="MCP_CURSOR_STALE"):
            read(operation, {**query, "cursor": cursor, **changed})
    grant.id = "another-owner-grant"
    with pytest.raises(DomainError, match="MCP_CURSOR_STALE"):
        read(operation, {**query, "cursor": cursor})
    grant.id = "test-owner-grant"
    workspace.revision += 1
    with pytest.raises(DomainError, match="MCP_CURSOR_STALE"):
        read(operation, {**query, "cursor": cursor})
    with pytest.raises(DomainError, match="MCP_APPOINTMENT_UNAVAILABLE"):
        read(operation, {"appointment_id": str(uuid4())})


def test_request_details_include_reviewable_time_and_cleaner_options(business, monkeypatch):
    state, _, _, read = business
    request = RequestView(
        id=uuid4(), revision=4, status="confirmed", fields=DraftView(service="regular", bedrooms=2, oven=True),
        quote=domain.quote("regular", 2, True), preferred_at=datetime.fromisoformat("2026-11-02T14:00+00:00"),
        crm_state="synced", crm_links={"contact": "https://private.invalid"},
    )
    state.requests.append(request)
    enquiry = SimpleNamespace(id=request.id, quote=domain.quote("regular", 2, True))
    monkeypatch.setattr(service, "owned_request", lambda _db, _workspace, reference: enquiry if reference ==
                        request.id else pytest.fail("unexpected request"))
    monkeypatch.setattr(service, "busy_records", lambda *_args, **_kwargs: [])

    queue = read("list_business_requests", {"status": "confirmed", "service": "regular"})
    row = queue["requests"][0]
    assert row["request_id"] == str(request.id)
    assert row["request_revision"] == 4
    assert row["allowed_actions"] == ["reschedule", "cancel", "complete"]
    assert row["quote"]["cents"] == 10_500
    assert "private.invalid" not in json.dumps(queue)
    assert read("list_business_requests", {"status": "awaiting_review"})["total"] == 0
    detail = read("list_business_requests", {"request_id": str(request.id), "availability_start": "2026-11-02",
                                             "period": "afternoon", "staff_id": "noah"})
    assert detail["request"] == row
    assert len(detail["availability"]["days"]) == 7
    choice = detail["availability"]["days"][0]["slots"][0]
    assert choice == {"preferred_at": "2026-11-02T12:00:00-05:00", "ends_at": "2026-11-02T14:30:00-05:00",
                      "staff_ids": ["noah"]}
    with pytest.raises(DomainError, match="MCP_REQUEST_UNAVAILABLE"):
        read("list_business_requests", {"request_id": str(uuid4())})
