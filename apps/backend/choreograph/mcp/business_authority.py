"""Scoped Business booking reviews using the existing booking commands and store."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field

from choreograph import service
from choreograph.contracts import BookingCommand, Contract, McpBusinessAction, McpBusinessReviewView
from choreograph.errors import DomainError
from choreograph.models import Enquiry, Idempotency, Reservation
from choreograph.persistence import repo_first, workspace_lock

from .configuration import BUSINESS_SCOPE
from .oauth import list_grants

ACTION_TOOLS = frozenset({"prepare_business_booking_action", "get_business_booking_action_status"})
STATE_KEY = "mcp-business-state-v1"
REVIEW_WINDOW = timedelta(minutes=10)
MAX_REVIEWS = 16
MAX_PENDING_PER_GRANT = 4
ACTION_STATES = {
    "approve": "awaiting_review", "decline": "awaiting_review",
    "reschedule": "confirmed", "cancel": "confirmed", "complete": "confirmed",
}
SCHEDULING_ACTIONS = {"approve", "reschedule"}


class PrepareBusinessAction(Contract):
    request_id: UUID
    request_revision: int = Field(ge=1, strict=True)
    action: McpBusinessAction
    preferred_at: AwareDatetime | None = None
    staff_id: Literal['ada', 'noah'] | None = None


class BusinessStatusInput(Contract):
    review_ref: UUID


def _record(db, workspace):
    return db.get(Idempotency, (workspace.id, STATE_KEY))


def _reviews(record):
    return record.result["reviews"] if record else []


def _get_review(record, ref, grant_id=None):
    review = next((row for row in _reviews(record) if row["ref"] == str(ref)), None)
    if review is None or (grant_id is not None and review["grant_id"] != str(grant_id)):
        raise DomainError("MCP_REVIEW_UNAVAILABLE", "That booking review is unavailable.", 404)
    return review


def _status(db, workspace, review, now, active_grants):
    if review["status"] != "pending_review":
        return review["status"]
    if datetime.fromisoformat(review["expires_at"]) <= now or review["grant_id"] not in active_grants:
        return "expired"
    enquiry = db.get(Enquiry, (workspace.id, UUID(review["request_id"])))
    if enquiry is None or enquiry.revision != review["request_revision"]:
        return "stale"
    return "pending_review"


def _public(db, workspace, review, now, active_grants):
    fields = {key: value for key, value in review.items() if key in McpBusinessReviewView.model_fields}
    fields["status"] = _status(db, workspace, review, now, active_grants)
    return McpBusinessReviewView.model_validate(fields).model_dump(mode="json")


def browser_review(db, workspace, now, grants, ref=None):
    record = _record(db, workspace)
    review = _get_review(record, ref) if ref is not None else next(reversed(_reviews(record)), None)
    return _public(db, workspace, review, now, {row["id"] for row in grants}) if review else None


def _reservation(db, workspace, request_id):
    return repo_first(db, Reservation, filters={"workspace_id": workspace.id, "enquiry_id": request_id}, lock=True)


def _terms(zone, start, end, staff):
    return {"start": start.astimezone(zone).isoformat(), "end": end.astimezone(zone).isoformat(), "staff_id": staff}


def _prepare(db, workspace, grant, fields, now, origin):
    options = PrepareBusinessAction.model_validate(fields)
    if options.action not in SCHEDULING_ACTIONS and (options.preferred_at is not None or options.staff_id is not None):
        raise DomainError("MCP_FIELDS_INVALID", "Time and cleaner choices apply to approvals and rescheduling.", 422)
    enquiry = service.owned_request(db, workspace, options.request_id)
    if enquiry.revision != options.request_revision or enquiry.status != ACTION_STATES[options.action]:
        raise DomainError("STALE_REQUEST", "This request changed. Ask for its current details before reviewing.")
    reservation = _reservation(db, workspace, enquiry.id)
    if options.action in {"reschedule", "cancel", "complete"} and reservation is None:
        raise DomainError("STATUS_CHANGED", "This request has no confirmed appointment.")
    zone = ZoneInfo(workspace.timezone)
    minutes = timedelta(minutes=enquiry.quote["minutes"])
    current = _terms(zone, reservation.starts_at, reservation.ends_at, reservation.staff_id) if reservation else _terms(
        zone, enquiry.preferred_at, enquiry.preferred_at + minutes, None,
    )
    proposed = None
    if options.action in SCHEDULING_ACTIONS:
        start, staff = service.booking_slot(
            db, workspace, enquiry, reservation, options.action, options.preferred_at, options.staff_id, now,
        )
        proposed = _terms(zone, start, start + minutes, staff)
        if options.action == "reschedule" and proposed == current:
            raise DomainError("NO_BOOKING_CHANGE", "Choose a different time or cleaner before opening a review.", 422)
    record = _record(db, workspace)
    reviews = _reviews(record)
    grant_id = str(grant.id)
    matching = {"grant_id": grant_id, "action": options.action, "request_id": str(enquiry.id),
                "request_revision": enquiry.revision, "proposed": proposed}
    grants = {row["id"] for row in list_grants(db, workspace, now, scope=BUSINESS_SCOPE)}
    pending = [row for row in reviews if _status(db, workspace, row, now, grants) == "pending_review"]
    review = next((row for row in pending if all(row[key] == value for key, value in matching.items())), None)
    if review is None:
        if sum(row["grant_id"] == grant_id for row in pending) >= MAX_PENDING_PER_GRANT or len(pending) >= MAX_REVIEWS:
            raise DomainError("MCP_REVIEW_LIMIT", "Finish or dismiss an open Business review first.", 429)
        review = {
            **matching, "ref": str(uuid4()), "command_key": str(uuid4()), "status": "pending_review",
            "expires_at": min(now + REVIEW_WINDOW, grant.expires_at, workspace.expires_at).isoformat(),
            "current": current, "service": enquiry.fields["service"], "quote": enquiry.quote,
        }
        if record is None:
            record = Idempotency(workspace_id=workspace.id, key=STATE_KEY, operation="mcp_business_state",
                                 request_hash=STATE_KEY, result={})
            db.add(record)
        keep_pending = {row["ref"] for row in pending}
        discard = next((row["ref"] for row in reviews if row["ref"] not in keep_pending), None)
        kept = [row for row in reviews if row["ref"] != discard] if len(reviews) >= MAX_REVIEWS else reviews
        record.result = {"reviews": [*kept, review]}
        workspace.revision += 1
    return {
        **_public(db, workspace, review, now, {grant_id}),
        "review_url": f"{origin}/demo/workspace?view=business&section=requests&mcp_business_review={review['ref']}",
    }


def call_business_tool(app, db, workspace, grant, call, now):
    origin = app.state.settings.origin
    if call.operation == "prepare_business_booking_action":
        return _prepare(db, workspace, grant, call.fields, now, origin)
    if call.operation == "get_business_booking_action_status":
        fields = BusinessStatusInput.model_validate(call.fields)
        review = _get_review(_record(db, workspace), fields.review_ref, grant.id)
        result = _public(db, workspace, review, now, {str(grant.id)})
        if result["status"] == "confirmed":
            result["receipt"] = review["receipt"]
        return result
    from .business_reads import business_read

    state = app.state.business_view(db, workspace, now)
    return business_read(db, workspace, grant, call.operation, call.fields, now, state, origin,
                         cursor_key=app.state.settings.bridge_secret)


def decide_business_review(db, workspace, body, now):
    workspace_lock(db, workspace)
    record = _record(db, workspace)
    review = _get_review(record, body.review_ref)
    active = {row["id"] for row in list_grants(db, workspace, now, scope=BUSINESS_SCOPE)}
    status = _status(db, workspace, review, now, active)
    if (status == "confirmed" and body.decision == "confirm") or (status == "dismissed" and body.decision == "dismiss"):
        return {"request_id": review["request_id"], "receipt": review.get("receipt"),
                "applied_revision": review["applied_revision"], "replayed": True}
    service.require_revision(workspace, body.revision)
    if body.decision == "dismiss":
        if status not in {"pending_review", "expired", "stale", "failed"}:
            raise DomainError("MCP_REVIEW_CLOSED", "That booking review is already closed.")
        return _finish(db, record, workspace, review, "dismissed")
    if status != "pending_review":
        raise DomainError("MCP_REVIEW_STALE", "This booking review changed. Ask your agent for a fresh review.")
    request_id = UUID(review["request_id"])
    action = "cancel" if review["action"] == "decline" else review["action"]
    proposed = review["proposed"]
    command = BookingCommand(generation=workspace.generation, revision=workspace.revision, confirm=True,
                             request_revision=review["request_revision"],
                             preferred_at=proposed["start"] if proposed else None,
                             staff_id=proposed["staff_id"] if proposed else None)
    if proposed:
        enquiry = service.owned_request(db, workspace, request_id)
        try:
            service.booking_slot(db, workspace, enquiry, _reservation(db, workspace, request_id), action,
                                 command.preferred_at, command.staff_id, now)
        except DomainError as error:
            if error.code not in {"TIME_OCCUPIED", "TIME_UNAVAILABLE", "QUOTE_CHANGED"}:
                raise
            return _finish(db, record, workspace, review, "failed", failure_message=error.message)
    result = service.idempotent(db, workspace, review["command_key"], action, {"mcp_business_review": review["ref"]},
                                lambda: service.booking_command(db, workspace, request_id, action, command, now))
    store = {**review, "status": "confirmed", "receipt": result["receipt"], "applied_revision": result["applied_revision"]}
    _replace(record, store)
    return result


def _replace(record, changed):
    record.result = {"reviews": [changed if row["ref"] == changed["ref"] else row for row in _reviews(record)]}


def _finish(db, record, workspace, review, status, *, failure_message=None):
    workspace.revision += 1
    _replace(record, {**review, "status": status, "failure_message": failure_message, "applied_revision": workspace.revision})
    db.flush()
    return {"request_id": review["request_id"], "applied_revision": workspace.revision, "replayed": False}
