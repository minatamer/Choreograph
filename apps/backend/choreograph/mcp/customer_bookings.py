"""Current reservation details for the customer who owns the linked demo."""

from datetime import date
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from choreograph.contracts import Contract
from choreograph.errors import DomainError
from choreograph.models import Enquiry, Reservation, Workspace
from choreograph.persistence import repo_rows

MAX_BOOKINGS = 10


class BookingFilters(Contract):
    status: Literal["confirmed", "completed", "cancelled"] | None = None
    start: date | None = None
    end: date | None = None
    booking_id: UUID | None = None


def list_my_bookings(db, workspace: Workspace, fields: dict[str, object], origin: str) -> dict:
    query = BookingFilters.model_validate(fields)
    if query.start and query.end and query.start > query.end:
        raise DomainError("BOOKING_DATES_INVALID", "Use an end date on or after the start date.", 422)
    zone = ZoneInfo(workspace.timezone)

    def matches(row: Reservation) -> bool:
        if row.enquiry_id is None or row.state not in {"confirmed", "completed", "cancelled"}:
            return False
        day = row.starts_at.astimezone(zone).date()
        return (query.start is None or day >= query.start) and (query.end is None or day <= query.end)

    filters: dict[str, object] = {"workspace_id": workspace.id}
    if query.booking_id:
        filters["id"] = query.booking_id
    if query.status:
        filters["state"] = query.status
    reservations = repo_rows(
        db, Reservation, filters=filters, predicate=matches,
        order=lambda row: (row.starts_at, row.id), limit=MAX_BOOKINGS + 1,
    )
    bookings = []
    for reservation in reservations[:MAX_BOOKINGS]:
        enquiry = db.get(Enquiry, (workspace.id, reservation.enquiry_id))
        if enquiry is None:
            continue
        bookings.append({
            "booking_id": str(reservation.id),
            "service": enquiry.fields["service"],
            "bedrooms": enquiry.fields["bedrooms"],
            "oven": enquiry.fields.get("oven", False),
            "status": reservation.state,
            "start": reservation.starts_at.astimezone(zone).isoformat(),
            "end": reservation.ends_at.astimezone(zone).isoformat(),
            "quote": {key: enquiry.quote[key] for key in ("currency", "cents", "minutes")},
            "manage_url": f"{origin}/demo/workspace?view=customer&booking={enquiry.id}",
            "website_actions": ["reschedule", "cancel"] if enquiry.status == "confirmed" else [],
        })
    return {
        "bookings": bookings, "has_more": len(reservations) > MAX_BOOKINGS,
        "customer_url": f"{origin}/demo/workspace?view=customer",
    }
