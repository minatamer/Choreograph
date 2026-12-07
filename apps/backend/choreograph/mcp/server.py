"""MCP tool registration. All workspace authority stays behind the dispatcher."""

import logging
from datetime import date
from typing import Annotated, Literal, Protocol, cast
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import AwareDatetime, Field

from choreograph.errors import DomainError

from .configuration import BUSINESS_SCOPE, CUSTOMER_SCOPE, McpScope
from .customer import START_TIME_PATTERN, AppointmentWindow, Catalogue, QuoteResult

logger = logging.getLogger(__name__)
ToolName = Literal[
    "list_services",
    "search_service_guides",
    "get_quote",
    "find_appointments",
    "book_appointment",
    "prepare_booking",
    "get_booking_status",
    "list_my_bookings",
    "get_business_overview",
    "get_business_weekly_stats",
    "list_business_appointments",
    "list_business_requests",
    "prepare_business_booking_action",
    "get_business_booking_action_status",
]
Service = Literal["regular", "deep", "move-out"]
Bedrooms = Annotated[int, Field(strict=True, ge=1, le=3)]
Question = Annotated[str, Field(min_length=1, max_length=400)]
DateRequest = Annotated[str, Field(min_length=1, max_length=24)]
StartTime = Annotated[str, Field(min_length=5, max_length=5, pattern=START_TIME_PATTERN)]
Reference = Annotated[str, Field(min_length=16, max_length=1600)]
Staff = Literal["ada", "noah"]
Period = Literal["morning", "afternoon"]
PageLimit = Annotated[int, Field(strict=True, ge=1, le=25)]
Revision = Annotated[int, Field(strict=True, ge=1)]


class ToolDispatcher(Protocol):
    async def __call__(
        self, tool: ToolName, fields: dict[str, object], token: str | None
    ) -> dict[str, object]: ...


READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
MIRROR = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
PREPARE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
BOOK = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True)


def create_server(
    dispatch: ToolDispatcher,
    *,
    auth: AuthSettings | None = None,
    token_verifier: TokenVerifier | None = None,
    scope: McpScope = CUSTOMER_SCOPE,
) -> MCPServer:
    business = scope == BUSINESS_SCOPE
    server = MCPServer(
        "Choreograph Business" if business else "Choreograph",
        instructions=(
            "Owner tools for the fictional Juniper Cleaning demo. Dashboard figures describe booked work, "
            "and only website approval can save a booking action." if business else
            "Customer tools for the fictional Juniper Cleaning demo. Use guide excerpts for policy answers "
            "and tool results for prices and times. When the visitor explicitly asks to book, use book_appointment "
            "for the offered slot matching their request. A visitor who did not allow direct booking can use "
            "prepare_booking and confirm in Choreograph. Report a booking as confirmed only with a committed receipt."
        ),
        auth=auth,
        token_verifier=token_verifier,
    )

    async def call(tool: ToolName, fields: dict[str, object]) -> dict[str, object]:
        access = get_access_token()
        try:
            return await dispatch(tool, fields, access.token if access else None)
        except DomainError as error:
            raise ToolError(f"{error.code}: {error.message}") from None
        except Exception as error:  # noqa: BLE001 — never return an internal exception through MCP
            logger.error("MCP tool %s failed with %s", tool, type(error).__name__)
            raise ToolError("MCP_TOOL_FAILED: Choreograph could not complete this action.") from None

    if business:
        _register_business_tools(server, call)
        return server

    @server.tool(annotations=READ)
    async def list_services() -> Catalogue:
        """List Juniper's cleaning services, supported bedroom counts and available add-ons."""
        return cast(Catalogue, await call("list_services", {}))

    @server.tool(annotations=MIRROR)
    async def search_service_guides(question: Question) -> dict[str, object]:
        """Find exact citations for Juniper's service, preparation or policy question and show them in the demo."""
        return await call("search_service_guides", {"question": question})

    @server.tool(annotations=MIRROR)
    async def get_quote(
        service: Service | None = None, bedrooms: Bedrooms | None = None, oven: bool = False
    ) -> QuoteResult:
        """Calculate and display the exact USD quote and duration for a Juniper clean. Missing details stay open."""
        return cast(QuoteResult, await call("get_quote", {"service": service, "bedrooms": bedrooms, "oven": oven}))

    @server.tool(annotations=MIRROR)
    async def find_appointments(
        service: Service | None = None,
        bedrooms: Bedrooms | None = None,
        oven: bool | None = None,
        start: DateRequest | None = None,
        period: Period | None = None,
        start_time: StartTime | None = None,
    ) -> AppointmentWindow:
        """Show seven days in the visitor's saved timezone. Use YYYY-MM-DD, today, tomorrow, or a weekday.

        Use start_time in 24-hour HH:MM format when the visitor asks for an exact start time.
        """
        return cast(AppointmentWindow, await call(
            "find_appointments",
            {
                "service": service, "bedrooms": bedrooms, "oven": oven,
                "start": start, "period": period, "start_time": start_time,
            },
        ))

    @server.tool(annotations=BOOK)
    async def book_appointment(offer_ref: UUID) -> dict[str, object]:
        """Book one slot from find_appointments after the visitor explicitly asks to book it.

        Requires a connection with booking permission. Use an exact offer matching the requested service, date,
        and time. The committed receipt confirms the booking. The workspace's existing CRM sharing settings apply.
        If the response is lost, retry with the same offer_ref to recover the receipt.
        """
        return await call("book_appointment", {"offer_ref": str(offer_ref)})

    @server.tool(annotations=PREPARE)
    async def prepare_booking(offer_ref: Reference) -> dict[str, object]:
        """Prepare a review for an offered slot. Send the visitor to review_url to confirm in Choreograph.

        The result's ref is the review_ref for get_booking_status. A pending review leaves the slot unreserved.
        """
        return await call("prepare_booking", {"offer_ref": offer_ref})

    @server.tool(annotations=READ)
    async def get_booking_status(review_ref: Reference) -> dict[str, object]:
        """Check the status using ref from prepare_booking or book_appointment. A confirmed result includes the receipt."""
        return await call("get_booking_status", {"review_ref": review_ref})

    @server.tool(annotations=READ)
    async def list_my_bookings(
        status: Literal["confirmed", "completed", "cancelled"] | None = None,
        start: date | None = None, end: date | None = None, booking_id: UUID | None = None,
    ) -> dict[str, object]:
        """Find your linked demo's bookings and their current dates, times and status.

        Filter by status or local date range, or look up one booking ID from a receipt. Use the booking's manage_url
        to review any website_actions in Customer view.
        """
        return await call("list_my_bookings", _options(status=status, start=start, end=end, booking_id=booking_id))

    return server


def _options(**values: object) -> dict[str, object]:
    fields = {}
    for key, value in values.items():
        if value is None:
            continue
        if isinstance(value, date):
            value = value.isoformat()
        if isinstance(value, UUID):
            value = str(value)
        fields[key] = value
    return fields


def _register_business_tools(server: MCPServer, call):
    @server.tool(annotations=READ)
    async def get_business_overview() -> dict[str, object]:
        """Get today's agenda, upcoming jobs, requests to review, booked value and demo readiness."""
        return await call("get_business_overview", {})

    @server.tool(annotations=READ)
    async def get_business_weekly_stats(
        week_start: date | None = None, day: date | None = None, compare_week_start: date | None = None,
    ) -> dict[str, object]:
        """Get the local week's service mix and scheduled minutes by day and cleaner.

        Use a Monday date to select or compare a week and a date inside the selected week for day details.
        """
        return await call("get_business_weekly_stats", _options(
            week_start=week_start, day=day, compare_week_start=compare_week_start,
        ))

    @server.tool(annotations=READ)
    async def list_business_appointments(
        start: date | None = None, end: date | None = None, staff_id: Staff | None = None,
        status: Literal["confirmed", "completed", "cancelled", "blocked"] | None = None,
        cursor: Reference | None = None, limit: PageLimit | None = None, appointment_id: UUID | None = None,
    ) -> dict[str, object]:
        """List scheduled jobs and calendar blocks in a local date range, or inspect one appointment."""
        return await call("list_business_appointments", _options(
            start=start, end=end, staff_id=staff_id, status=status, cursor=cursor, limit=limit,
            appointment_id=appointment_id,
        ))

    @server.tool(annotations=READ)
    async def list_business_requests(
        status: Literal["awaiting_review", "confirmed", "completed", "cancelled"] | None = None,
        service: Service | None = None, start: date | None = None, end: date | None = None,
        cursor: Reference | None = None, limit: PageLimit | None = None, request_id: UUID | None = None,
        availability_start: date | None = None, period: Period | None = None, staff_id: Staff | None = None,
    ) -> dict[str, object]:
        """List booking requests or inspect one request's quote, available actions and eligible times.

        Use request_id to inspect one request and availability_start to search its next local seven days.
        """
        return await call("list_business_requests", _options(
            status=status, service=service, start=start, end=end, cursor=cursor, limit=limit, request_id=request_id,
            availability_start=availability_start, period=period, staff_id=staff_id,
        ))

    @server.tool(annotations=PREPARE)
    async def prepare_business_booking_action(
        request_id: UUID, request_revision: Revision,
        action: Literal["approve", "decline", "reschedule", "cancel", "complete"],
        preferred_at: AwareDatetime | None = None, staff_id: Staff | None = None,
    ) -> dict[str, object]:
        """Prepare one request action and send the owner to review_url to confirm in Business view.

        Use the request ID and current revision from list_business_requests. Pass ref from this result as review_ref
        to get_business_booking_action_status.
        """
        return await call("prepare_business_booking_action", _options(
            request_id=request_id, request_revision=request_revision, action=action,
            preferred_at=preferred_at, staff_id=staff_id,
        ))

    @server.tool(annotations=READ)
    async def get_business_booking_action_status(review_ref: UUID) -> dict[str, object]:
        """Check the review using ref from prepare_business_booking_action and return any saved receipt."""
        return await call("get_business_booking_action_status", _options(review_ref=review_ref))
