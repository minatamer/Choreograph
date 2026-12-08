"""MCP customer operations over the existing workspace transaction."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, ValidationError

from choreograph import domain, knowledge, service
from choreograph.contracts import (
    Command,
    Contract,
    McpBusinessReviewView,
    McpSyncView,
    MutationView,
    ServiceName,
)
from choreograph.errors import DomainError
from choreograph.models import Chunk, Idempotency
from choreograph.persistence import repo_rows, workspace_lock
from choreograph.sessions import COOKIE, find_workspace

from .admission import GrantAdmission
from .business_authority import ACTION_TOOLS, browser_review, call_business_tool, decide_business_review
from .business_reads import BUSINESS_READ_OPERATIONS
from .configuration import BUSINESS_SCOPE, CUSTOMER_SCOPE
from .customer import START_TIME_PATTERN, Period, catalogue, find_appointments, get_quote
from .oauth import list_grants, resolve_grant

STATE_KEY = "mcp-customer-state-v1"
REVIEW_WINDOW = timedelta(minutes=10)
OFFER_WINDOW = timedelta(minutes=10)
MAX_REVIEWS = 20
CUSTOMER_TOOLS = frozenset({
    "list_services", "search_service_guides", "get_quote", "find_appointments", "prepare_booking", "get_booking_status",
    "list_my_bookings", "book_appointment",
})
REVIEW_AND_ACTIVITY_TOOLS = frozenset({
    "search_service_guides", "get_quote", "find_appointments", "prepare_booking", "prepare_business_booking_action",
    "book_appointment",
})


class Call(Contract):
    operation: Literal[
        "verify_grant", "list_services", "search_service_guides", "get_quote",
        "find_appointments", "prepare_booking", "get_booking_status", "list_my_bookings", "book_appointment",
        "get_business_overview", "get_business_weekly_stats", "list_business_appointments", "list_business_requests",
        "prepare_business_booking_action", "get_business_booking_action_status",
    ]
    fields: dict = Field(default_factory=dict, max_length=10)
    resource: str | None = Field(default=None, max_length=256)


class QuoteInputs(Contract):
    service: ServiceName | None = None
    bedrooms: int | None = Field(default=None, ge=1, le=3, strict=True)
    oven: bool = Field(default=False, strict=True)


class AppointmentInputs(Contract):
    service: ServiceName | None = None
    bedrooms: int | None = Field(default=None, ge=1, le=3, strict=True)
    oven: bool | None = Field(default=None, strict=True)
    start: str | None = Field(default=None, max_length=24)
    period: Period | None = None
    start_time: str | None = Field(default=None, min_length=5, max_length=5, pattern=START_TIME_PATTERN)


class SourceMatch(Contract):
    slot: str = Field(max_length=24)
    title: str = Field(max_length=140)
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    page: int = Field(ge=1, le=16, strict=True)
    section: str = Field(max_length=120)
    excerpt: str = Field(min_length=1, max_length=1000)


class GuideInputs(Contract):
    passages: list[SourceMatch] = Field(max_length=3)


class OfferInput(Contract):
    offer_ref: UUID


class ReviewInput(Contract):
    review_ref: UUID


class ReviewCommand(Command):
    review_ref: UUID
    decision: Literal["confirm", "dismiss"]


def _record(db, workspace, *, create=False):
    record = db.get(Idempotency, (workspace.id, STATE_KEY))
    if record is None and create:
        record = Idempotency(
            workspace_id=workspace.id, key=STATE_KEY, operation="mcp_state",
            request_hash="mcp-customer-v1", result={},
        )
        db.add(record)
        db.flush()
    return record


def _mirror(db, workspace, result):
    record = _record(db, workspace, create=True)
    if record.result.get("result") != result:
        record.result = {**record.result, "result": result}
        workspace.revision += 1
    return record


def _draft_matches(workspace, review):
    return all(workspace.draft.get(key) == value for key, value in review["draft"].items())


def _review_status(workspace, review, now, grant_ids):
    if review["status"] != "pending_review":
        return review["status"]
    if datetime.fromisoformat(review["expires_at"]) <= now or review["grant_id"] not in grant_ids:
        return "expired"
    if workspace.revision != review["revision"] or not _draft_matches(workspace, review):
        return "stale"
    return "pending_review"


def _public_review(workspace, review, now, grant_ids):
    result = {key: review[key] for key in ("ref", "revision", "quote", "start", "end", "expires_at")}
    result["status"] = _review_status(workspace, review, now, grant_ids)
    result["request_id"] = review.get("request_id")
    return result


def browser_state(db, workspace, now, endpoint, business_endpoint=None):
    grants = list_grants(db, workspace, now)
    record = _record(db, workspace)
    data = record.result if record else {}
    latest = next(iter(reversed(data.get("reviews", []))), None)
    result = {
        "endpoint": endpoint,
        "grants": grants,
        "result": data.get("result"),
        "review": _public_review(workspace, latest, now, {grant["id"] for grant in grants}) if latest else None,
    }
    if business_endpoint:
        business_grants = list_grants(db, workspace, now, scope=BUSINESS_SCOPE)
        result.update(business_endpoint=business_endpoint, business_grants=business_grants,
                      business_review=browser_review(db, workspace, now, business_grants))
    return result


def require_mcp_review(db, workspace):
    record = _record(db, workspace)
    if record and any(
        review["status"] == "pending_review"
        and _draft_matches(workspace, review)
        for review in record.result.get("reviews", [])
    ):
        raise DomainError("MCP_REVIEW_REQUIRED", "Use the linked assistant's booking review to confirm this time.")


def _quotes(db, workspace, fields):
    result = get_quote(**QuoteInputs.model_validate(fields).model_dump())
    if result["quote"]:
        quote = {key: result["quote"][key] for key in ("currency", "cents", "minutes", "revision", "items")}
        _mirror(db, workspace, {"kind": "quote", "quote": quote})
    return result


def _search(db, workspace, fields, origin):
    matches = GuideInputs.model_validate(fields).passages
    approved = {item.slot: item for item in knowledge.authorized(db, workspace) if item.owner_id is None}
    passages = []
    for match in matches:
        source = approved.get(match.slot)
        if not source or source.sha256 != match.source_sha256 or match.page > source.page_count:
            continue
        # The MCP ingress has already verified the authored pack. Bind the excerpt to
        # actual ready canonical text for this workspace before publishing a link.
        chunks = repo_rows(db, Chunk, filters={"version_id": source.id, "page": match.page})
        needle = " ".join(match.excerpt.split())
        if not any(needle in " ".join(chunk.content.split()) for chunk in chunks):
            continue
        suffix = f"#page={match.page}" if source.media_type == "application/pdf" else ""
        passages.append({
            "title": source.title, "version_id": str(source.id), "page": match.page,
            "section": match.section, "excerpt": match.excerpt,
            "href": f"{origin}/api/demo/documents/{source.id}/source{suffix}",
        })
    if passages:
        _mirror(db, workspace, {"kind": "guides", "passages": passages})
    return {"status": "matched" if passages else "no_match", "passages": passages}


def _appointments(db, workspace, grant, fields, now):
    inputs = AppointmentInputs.model_validate(fields).model_dump()
    if all(inputs[key] is None for key in ("service", "bedrooms", "oven")):
        inputs.update({key: workspace.draft.get(key) for key in ("service", "bedrooms", "oven")})
    inputs["oven"] = bool(inputs["oven"])
    window = find_appointments(
        **inputs, zone=workspace.timezone, now=now, busy=service.busy_records(db, workspace),
    )
    record = _mirror(db, workspace, {"kind": "appointments", "window": window})
    draft = {key: workspace.draft.get(key) for key in ("service", "bedrooms", "oven", "preferred_at")}
    previous = {
        (offer["terms"]["preferred_at"], offer["terms"]["service"], offer["terms"]["bedrooms"], offer["terms"]["oven"]): offer
        for offer in record.result.get("offers", [])
        if offer["grant_id"] == str(grant.id) and offer.get("draft") == draft
        and datetime.fromisoformat(offer["expires_at"]) > now
    }
    expires = min(now + OFFER_WINDOW, workspace.expires_at, grant.expires_at).isoformat()
    offers = []
    days = []
    for day in window["days"]:
        slots = []
        for slot in day["slots"]:
            reference = (slot["start"], inputs["service"], inputs["bedrooms"], inputs["oven"])
            offer = previous.get(reference) or {
                "ref": str(uuid4()), "grant_id": str(grant.id), "expires_at": expires,
                "terms": {key: inputs[key] for key in ("service", "bedrooms", "oven")}
                | {"preferred_at": slot["start"]},
                "end": slot["end"], "quote": window["quote"], "draft": draft,
            }
            offers.append(offer)
            slots.append({**slot, "offer_ref": offer["ref"]})
        days.append({**day, "slots": slots})
    other = [
        offer for offer in record.result.get("offers", [])
        if offer["grant_id"] != str(grant.id) and datetime.fromisoformat(offer["expires_at"]) > now
    ]
    if record.result.get("offers") != [*other[-21:], *offers]:
        record.result = {**record.result, "offers": [*other[-21:], *offers]}
    return {**window, "days": days}


def _owned_review(record, review_id, grant_id=None):
    data = record.result if record else {}
    review = next((row for row in data.get("reviews", []) if row["ref"] == str(review_id)), None)
    if review is None or (grant_id is not None and review["grant_id"] != str(grant_id)):
        raise DomainError("MCP_REVIEW_UNAVAILABLE", "That booking review is unavailable.", 404)
    return review


def _review_result(workspace, review, now, grant_ids):
    result = _public_review(workspace, review, now, grant_ids)
    if result["status"] == "confirmed":
        result["receipt"] = review["receipt"]
    return result


def _prepare(db, workspace, grant, fields, now, origin):
    reference = str(OfferInput.model_validate(fields).offer_ref)
    record = _record(db, workspace)
    data = record.result if record else {}
    reviews = data.get("reviews", [])
    previous = next((item for item in reviews if item["offer_ref"] == reference), None)
    if previous:
        if previous["grant_id"] != str(grant.id):
            raise DomainError("MCP_OFFER_EXPIRED", "Ask for current appointments again.", 409)
        review = previous
    else:
        offer = next((row for row in data.get("offers", []) if row["ref"] == reference), None)
        if not offer or offer["grant_id"] != str(grant.id) or datetime.fromisoformat(offer["expires_at"]) <= now:
            raise DomainError("MCP_OFFER_EXPIRED", "Ask for current appointments again.", 409)
        if not _draft_matches(workspace, offer):
            raise DomainError("MCP_OFFER_EXPIRED", "The browser draft changed. Ask for current appointments again.", 409)
        terms = offer["terms"]
        quote = domain.quote(terms["service"], terms["bedrooms"], terms["oven"])
        if any(quote[key] != offer["quote"][key] for key in ("cents", "minutes", "items")):
            raise DomainError("QUOTE_CHANGED", "The price changed. Ask for a fresh quote before booking.")
        service.update_draft(db, workspace, terms, workspace.revision, now)
        review = {
            "ref": str(uuid4()), "offer_ref": reference, "grant_id": str(grant.id),
            "status": "pending_review", "revision": workspace.revision,
            "quote": service.current_quote(workspace), "start": terms["preferred_at"], "end": offer["end"],
            "expires_at": min(now + REVIEW_WINDOW, workspace.expires_at, grant.expires_at).isoformat(),
            "draft": {key: workspace.draft[key] for key in terms},
        }
        if len(reviews) >= MAX_REVIEWS:
            # Confirmed reviews keep their offer-to-receipt binding for replay.
            # The workspace allows at most ten booking requests.
            oldest_unconfirmed = next(index for index, row in enumerate(reviews) if row["status"] != "confirmed")
            reviews = reviews[:oldest_unconfirmed] + reviews[oldest_unconfirmed + 1:]
        record.result = {**data, "reviews": [*reviews, review]}
    return {
        **_review_result(workspace, review, now, {str(grant.id)}),
        "review_url": f"{origin}/demo/workspace?mcp_review={review['ref']}",
    }


def _call_customer_tool(app, db, workspace, grant, call, now):
    fields = call.fields
    match call.operation:
        case "list_services" if not fields:
            return catalogue()
        case "search_service_guides":
            return _search(db, workspace, fields, app.state.settings.origin)
        case "get_quote":
            return _quotes(db, workspace, fields)
        case "find_appointments":
            return _appointments(db, workspace, grant, fields, now)
        case "prepare_booking":
            return _prepare(db, workspace, grant, fields, now, app.state.settings.origin)
        case "book_appointment":
            return _book_appointment(db, workspace, grant, fields, now, app.state.settings.origin)
        case "get_booking_status":
            review_id = ReviewInput.model_validate(fields).review_ref
            review = _owned_review(_record(db, workspace), review_id, grant.id)
            return _review_result(workspace, review, now, {str(grant.id)})
        case "list_my_bookings":
            from .customer_bookings import list_my_bookings

            return list_my_bookings(db, workspace, fields, app.state.settings.origin)
    raise DomainError("MCP_FIELDS_INVALID", "Refresh the request with valid customer tool inputs.", 422)


def _call_scoped_tool(app, db, call, header, now):
    config = app.state.mcp_config
    resource = config.resource if call.resource is None else call.resource
    scope = config.scope_for_resource(resource)
    if scope is None:
        raise DomainError("MCP_CONNECT_REQUIRED", "Connect this assistant to your Juniper demo first.", 401)
    bearer = header.removeprefix("Bearer ") if header.startswith("Bearer ") else ""
    verification_only = call.operation == "verify_grant" and not call.fields
    # Transport authentication only reads the grant. Every tool reauthorizes
    # in its own transaction and keeps the existing workspace write fence.
    workspace, grant = resolve_grant(db, bearer, now, resource=resource, scope=scope, lock=not verification_only)
    if verification_only:
        return {"client_id": grant.client_id, "expires_at": int(grant.expires_at.timestamp()), "scope": scope}
    customer = scope == CUSTOMER_SCOPE and call.operation in CUSTOMER_TOOLS
    business = scope == BUSINESS_SCOPE and call.operation in BUSINESS_READ_OPERATIONS | ACTION_TOOLS
    if not customer and not business:
        raise DomainError("MCP_SCOPE_REQUIRED", "This connection does not allow that tool.", 403)
    cost = 3 if call.operation in REVIEW_AND_ACTIVITY_TOOLS else 1
    if not app.state.mcp_admission.take(str(grant.id), cost):
        raise DomainError("MCP_RATE_LIMITED", "This connection has made several requests. Wait briefly and try again.", 429)
    try:
        if customer:
            return _call_customer_tool(app, db, workspace, grant, call, now)
        return call_business_tool(app, db, workspace, grant, call, now)
    except ValidationError:
        raise DomainError("MCP_FIELDS_INVALID", "Refresh the request with valid tool inputs.", 422) from None


def _decide(db, workspace, body, now):
    workspace_lock(db, workspace)
    record = _record(db, workspace)
    review = _owned_review(record, body.review_ref)
    grants = {item["id"] for item in list_grants(db, workspace, now)}
    status = _review_status(workspace, review, now, grants)
    if status == "confirmed" and body.decision == "confirm":
        return {"request_id": review["request_id"], "receipt": review["receipt"],
                "applied_revision": review["applied_revision"], "replayed": True}
    if status == "dismissed" and body.decision == "dismiss":
        return {"request_id": None, "applied_revision": review["applied_revision"], "replayed": True}
    if body.decision == "confirm":
        if status != "pending_review" or body.revision != review["revision"]:
            raise DomainError("MCP_REVIEW_STALE", "This booking review changed. Ask for a fresh appointment.")
        result = service.idempotent(
            db, workspace, review["ref"], "book", {"mcp_review": review["ref"]},
            lambda: service.book_from_chat(db, workspace, review["revision"], now),
        )
        changed = {**review, "status": "confirmed", "request_id": result["request_id"], "receipt": result["receipt"],
                   "applied_revision": result["applied_revision"]}
    else:
        if status not in {"pending_review", "stale", "expired"}:
            raise DomainError("MCP_REVIEW_CLOSED", "That booking review is already closed.")
        if _draft_matches(workspace, review):
            service.update_draft(db, workspace, {"preferred_at": None}, workspace.revision, now)
        else:
            workspace.revision += 1
        changed = {**review, "status": "dismissed", "applied_revision": workspace.revision}
        result = {"request_id": None, "applied_revision": workspace.revision, "replayed": False}
    record.result = {
        **record.result,
        "reviews": [changed if item["ref"] == review["ref"] else item for item in record.result["reviews"]],
    }
    return result


def _book_appointment(db, workspace, grant, fields, now, origin):
    if not grant.allow_direct_booking:
        raise DomainError(
            "MCP_BOOKING_PERMISSION_REQUIRED",
            "Reconnect your assistant and allow booking, or prepare a booking for review in Choreograph.",
            403,
        )
    review = _prepare(db, workspace, grant, fields, now, origin)
    decision = ReviewCommand(generation=workspace.generation, revision=review["revision"],
                             review_ref=review["ref"], decision="confirm")
    result = _decide(db, workspace, decision, now)
    return {
        **{key: review[key] for key in ("ref", "start", "end", "quote")},
        **result,
        "status": "confirmed",
        "manage_url": f"{origin}/demo/workspace?view=customer&booking={result['request_id']}",
    }


def register(app):
    from fastapi import Depends, Request, Response

    app.state.mcp_admission = GrantAdmission()
    dependency = Depends(app.state.unit_of_work, scope="function")

    def authorized_mcp_storage(request: Request):
        proofs = request.headers.getlist("x-choreograph-mcp-caller")
        verify_caller = app.state.mcp_config.verify_caller
        if len(proofs) != 1 or not verify_caller or not verify_caller(proofs[0]):
            raise DomainError("MCP_SERVICE_REQUIRED", "This request could not be accepted.", 403)
        if len(request.headers.getlist("authorization")) != 1:
            raise DomainError("MCP_CONNECT_REQUIRED", "Connect this assistant to your Juniper demo first.", 401)
        yield from app.state.unit_of_work()

    if app.state.mcp_config.verify_caller is not None:
        @app.post("/internal/mcp", include_in_schema=False)
        def internal(body: Call, request: Request, db=Depends(authorized_mcp_storage, scope="function")):
            return _call_scoped_tool(app, db, body, request.headers.get("authorization", ""), app.state.clock())

    @app.get("/v1/mcp/status", response_model=McpSyncView, response_model_exclude_none=True)
    def sync(request: Request, response: Response, db=dependency):
        now = app.state.clock()
        workspace = find_workspace(db, request.cookies.get(COOKIE), now)
        response.headers["cache-control"] = "no-store"
        result = {
            "workspace_id": workspace.id, "generation": workspace.generation, "revision": workspace.revision,
            "connected": bool(list_grants(db, workspace, now)),
        }
        if app.state.mcp_config.business_resource:
            result["business_connected"] = bool(list_grants(db, workspace, now, scope=BUSINESS_SCOPE))
        return result

    @app.post("/v1/mcp/review", response_model=MutationView)
    def decide(body: ReviewCommand, request: Request, db=dependency):
        workspace, token = app.state.authorize(request, db, body)
        result = _decide(db, workspace, body, app.state.clock())
        return MutationView(state=app.state.full_view(db, workspace, token), **result)

    @app.get("/v1/mcp/business-review/{ref}", response_model=McpBusinessReviewView)
    def get_business_review(ref: UUID, request: Request, response: Response, db=dependency):
        if not app.state.mcp_config.business_resource:
            raise DomainError("MCP_REVIEW_UNAVAILABLE", "That booking review is unavailable.", 404)
        now = app.state.clock()
        workspace = find_workspace(db, request.cookies.get(COOKIE), now)
        response.headers["cache-control"] = "no-store"
        return browser_review(db, workspace, now, list_grants(db, workspace, now, scope=BUSINESS_SCOPE), ref)

    @app.post("/v1/mcp/business-review", response_model=MutationView)
    def business_decision(body: ReviewCommand, request: Request, db=dependency):
        if not app.state.mcp_config.business_resource:
            raise DomainError("MCP_REVIEW_UNAVAILABLE", "That booking review is unavailable.", 404)
        workspace, token = app.state.authorize(request, db, body)
        result = decide_business_review(db, workspace, body, app.state.clock())
        return MutationView(state=app.state.full_view(db, workspace, token), **result)
