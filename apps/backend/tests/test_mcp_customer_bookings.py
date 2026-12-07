from datetime import date, datetime, time
from uuid import UUID

import pytest
from test_requests import NOW

from choreograph import domain, service
from choreograph.contracts import BookingCommand
from choreograph.errors import DomainError
from choreograph.mcp.customer_bookings import list_my_bookings
from choreograph.persistence import Session
from choreograph.sessions import create_workspace

pytestmark = pytest.mark.parametrize("database", ["objects"], indirect=True)
ORIGIN = "http://localhost:45860"


def test_customer_booking_lookup_reads_the_current_appointment_and_only_one_workspace(database):
    engine, _ = database
    with Session(engine) as db, db.begin():
        customer, _ = create_workspace(db, "Asia/Kathmandu", NOW)
        other, _ = create_workspace(db, "Asia/Kathmandu", NOW)
        service.ensure_seeded(db, customer, NOW)
        service.ensure_seeded(db, other, NOW)
        assert list_my_bookings(db, customer, {}, ORIGIN)["bookings"] == []

        day = date.fromisoformat(customer.scenario["alternative_date"])
        start = domain.local_to_utc(datetime.combine(day, time(9)), customer.timezone)
        moved = domain.local_to_utc(datetime.combine(day, time(14)), customer.timezone)
        service.update_draft(db, customer, {
            "service": "regular", "bedrooms": 2, "oven": True, "preferred_at": start.isoformat(),
        }, customer.revision, NOW)
        initial = service.book_from_chat(db, customer, customer.revision, NOW)
        booking_id = initial["receipt"]["booking_id"]
        request_id = UUID(initial["request_id"])
        manage_url = f"{ORIGIN}/demo/workspace?view=customer&booking={request_id}"
        revision = customer.revision
        dated = list_my_bookings(db, customer, {"start": day.isoformat(), "end": day.isoformat()}, ORIGIN)
        assert dated == {
            "bookings": [{
                "booking_id": booking_id, "service": "regular", "bedrooms": 2, "oven": True,
                "status": "confirmed", "start": f"{day}T09:00:00+05:45", "end": f"{day}T11:30:00+05:45",
                "quote": {"currency": "USD", "cents": 10500, "minutes": 150},
                "manage_url": manage_url, "website_actions": ["reschedule", "cancel"],
            }],
            "has_more": False, "customer_url": f"{ORIGIN}/demo/workspace?view=customer",
        }
        assert customer.revision == revision
        assert list_my_bookings(db, other, {"booking_id": booking_id}, ORIGIN)["bookings"] == []
        assert list_my_bookings(db, customer, {"status": "completed"}, ORIGIN)["bookings"] == []

        change = BookingCommand(generation=customer.generation, revision=customer.revision,
                                request_revision=initial["receipt"]["enquiry_revision"], confirm=True,
                                preferred_at=moved)
        updated = service.booking_command(db, customer, request_id, "reschedule", change, NOW)
        assert updated["receipt"]["booking_id"] == booking_id
        current = list_my_bookings(db, customer, {"booking_id": booking_id}, ORIGIN)["bookings"]
        assert current[0]["start"] == f"{day}T14:00:00+05:45"
        assert current[0]["manage_url"] == manage_url

        cancel = BookingCommand(generation=customer.generation, revision=customer.revision,
                                request_revision=updated["receipt"]["enquiry_revision"], confirm=True)
        service.booking_command(db, customer, request_id, "cancel", cancel, NOW)
        assert list_my_bookings(db, customer, {"status": "confirmed"}, ORIGIN)["bookings"] == []
        cancelled, = list_my_bookings(db, customer, {"status": "cancelled"}, ORIGIN)["bookings"]
        assert cancelled["status"] == "cancelled"
        assert cancelled["manage_url"] == manage_url and cancelled["website_actions"] == []
        with pytest.raises(DomainError, match="BOOKING_DATES_INVALID"):
            list_my_bookings(db, customer, {"start": "2026-11-01", "end": "2026-10-01"}, ORIGIN)
