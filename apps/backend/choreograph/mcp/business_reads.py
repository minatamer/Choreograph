"""Read-only Juniper owner views keyed to the same records as the Business dashboard."""

import base64
import hashlib
import hmac
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal, TypeVar
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, ValidationError

from choreograph import domain, service
from choreograph.contracts import BookingView, Contract, RequestView, ServiceName, Summary
from choreograph.errors import DomainError
from choreograph.models import Workspace

from .oauth import ActiveGrant

StaffID = Literal["ada", "noah"]
AppointmentStatus = Literal["blocked", "confirmed", "completed", "cancelled"]
RequestStatus = Literal["awaiting_review", "confirmed", "completed", "cancelled"]
ISODate = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
Period = Literal["morning", "afternoon"]
BUSINESS_READ_OPERATIONS = frozenset({
    "get_business_overview", "get_business_weekly_stats", "list_business_appointments", "list_business_requests",
})
REQUEST_ACTIONS = {"awaiting_review": ("approve", "decline"), "confirmed": ("reschedule", "cancel", "complete")}
T = TypeVar("T", BookingView, RequestView)


@dataclass(frozen=True, slots=True)
class BusinessSnapshot:
    calendar: list[BookingView]
    requests: list[RequestView]
    summary: Summary
    calendar_week_start: date | None
    calendar_first_week_start: date | None
    calendar_last_week_start: date | None
    ready_guides_count: int
    hubspot_status: str


def hubspot_readiness(connection_state: str | None, crm_mode: str) -> str:
    if connection_state is None or connection_state in {"finished", "detached"}:
        return "Not connected"
    if connection_state == "ready" and crm_mode == "connected":
        return "Connected"
    return {"setup": "Finish setup", "needs_attention": "Needs attention", "finishing": "Finishing"}.get(
        connection_state, "Check connection",
    )


class WeekInputs(Contract):
    week_start: ISODate | None = None
    day: ISODate | None = None
    compare_week_start: ISODate | None = None


class PageInputs(Contract):
    start: ISODate | None = None
    end: ISODate | None = None
    limit: int | None = Field(default=None, strict=True, ge=1, le=25)
    cursor: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{48}$")


class AppointmentInputs(PageInputs):
    staff_id: StaffID | None = None
    status: AppointmentStatus | None = None
    appointment_id: UUID | None = None


class RequestInputs(PageInputs):
    status: RequestStatus | None = None
    service: ServiceName | None = None
    request_id: UUID | None = None
    availability_start: ISODate | None = None
    period: Period | None = None
    staff_id: StaffID | None = None


def _day(value: str | None, fallback: date | None = None) -> date | None:
    return date.fromisoformat(value) if value is not None else fallback


def _day_start(day: date, zone: ZoneInfo) -> datetime:
    """Match calendarDayBounds on midnight transitions with the real UTC day boundary."""
    center = datetime.combine(day, time(), tzinfo=UTC)
    low, high = -129_600_000, 129_600_000  # UTC milliseconds, ±36 hours from the nominal day
    while high - low > 1:
        middle = (low + high) // 2
        if (center + timedelta(milliseconds=middle)).astimezone(zone).date() < day:
            low = middle
        else:
            high = middle
    return center + timedelta(milliseconds=high)


def _local(value: datetime, zone: ZoneInfo) -> str:
    return value.astimezone(zone).isoformat(timespec="seconds")


def _offset(value: datetime, zone: ZoneInfo) -> str:
    suffix = _local(value, zone)[19:]
    return "UTC" if suffix == "+00:00" else f"UTC{suffix}"


def _duration(start: datetime, end: datetime) -> float:
    return (end.astimezone(UTC) - start.astimezone(UTC)).total_seconds() / 60


def _link(origin: str, section: str | None = None, **filters: object) -> str:
    params: dict[str, object] = {"view": "business"}
    if section:
        params["section"] = section
    return f"{origin}/demo/workspace?{urlencode(params | filters)}"


def _cleaner(staff_id: str) -> str:
    # The same fictional identifiers and labels used by CalendarEventDialog.
    return {"ada": "Ada", "noah": "Noah"}.get(staff_id, "Cleaner")


def _sample(row: BookingView) -> bool:
    return row.state == "blocked" and row.enquiry_id is None and row.label == "Existing appointment"


def _status(row: BookingView) -> AppointmentStatus:
    return "confirmed" if _sample(row) else row.state


def _title(row: BookingView) -> str:
    return "Cleaning appointment" if _sample(row) else row.label


def _calendar(state: BusinessSnapshot) -> list[BookingView]:
    valid = (row for row in state.calendar if row.starts_at < row.ends_at)
    return sorted(valid, key=lambda row: (row.starts_at, row.id))


def _appointment(row: BookingView, zone: ZoneInfo, origin: str) -> dict:
    return {
        "appointment_id": str(row.id),
        "request_id": str(row.enquiry_id) if row.enquiry_id else None,
        "title": _title(row),
        "status": _status(row),
        "sample": _sample(row),
        "staff_id": row.staff_id,
        "cleaner": _cleaner(row.staff_id),
        "starts_at": _local(row.starts_at, zone),
        "ends_at": _local(row.ends_at, zone),
        "utc_offset": _offset(row.starts_at, zone),
        "minutes": _duration(row.starts_at, row.ends_at),
        "url": _link(origin, "calendar", week=domain.week_start(row.starts_at.astimezone(zone).date()),
                     appointment=row.id),
    }


def _request(row: RequestView, zone: ZoneInfo, origin: str) -> dict:
    return {
        "request_id": str(row.id),
        "request_revision": row.revision,
        "status": row.status,
        "service": row.fields.service,
        "bedrooms": row.fields.bedrooms,
        "oven": row.fields.oven,
        "preferred_at": _local(row.preferred_at, zone),
        "utc_offset": _offset(row.preferred_at, zone),
        "quote": {"currency": row.quote.currency, "cents": row.quote.cents, "minutes": row.quote.minutes,
                  "items": [item.model_dump() for item in row.quote.items]},
        "appointment": _appointment(row.booking, zone, origin) if row.booking else None,
        "allowed_actions": list(REQUEST_ACTIONS.get(row.status, ())),
        "url": _link(origin, "requests", request=row.id),
    }


def _week_range(state: BusinessSnapshot, today: date) -> tuple[date, date, date]:
    current = state.calendar_week_start or domain.week_start(today)
    first = state.calendar_first_week_start or current
    last = state.calendar_last_week_start or domain.week_start(today + timedelta(days=29))
    return first, current, last


def _overview(state: BusinessSnapshot, now: datetime, zone: ZoneInfo, origin: str) -> dict:
    today = now.astimezone(zone).date()
    bounds = _day_start(today, zone), _day_start(today + timedelta(days=1), zone)
    rows = _calendar(state)
    today_rows = [row for row in rows if row.state != "cancelled" and row.ends_at > bounds[0]
                  and row.starts_at < bounds[1]]
    upcoming = [row for row in rows if _status(row) == "confirmed" and row.ends_at > now]
    waiting = sorted((row for row in state.requests if row.status == "awaiting_review"),
                     key=lambda row: (row.preferred_at, row.id))
    return {
        "as_of": _local(now, zone),
        "today": str(today),
        "utc_offset": _offset(now, zone),
        "summary": state.summary.model_dump(),
        "booked_value_currency": "USD",
        "booked_value_basis": "Quotes for confirmed and completed requests, before payment.",
        "today_agenda": [_appointment(row, zone, origin) for row in today_rows[:3]],
        "today_count": len(today_rows),
        "upcoming_appointments": [_appointment(row, zone, origin) for row in upcoming[:3]],
        "upcoming_count": len(upcoming),
        "requests_to_review": [_request(row, zone, origin) for row in waiting[:2]],
        "ready_guides_count": state.ready_guides_count,
        "hubspot_status": state.hubspot_status,
        "links": {
            "overview": _link(origin), "calendar": _link(origin, "calendar", week=domain.week_start(today)),
            "requests": _link(origin, "requests"), "documents": _link(origin, "guides"),
            "connections": _link(origin, "connections"),
        },
    }


def _week(rows: list[BookingView], week: date, zone: ZoneInfo, origin: str) -> dict:
    dates = [week + timedelta(days=index) for index in range(8)]
    boundaries = [_day_start(day, zone) for day in dates]
    service_mix = Counter(_title(row) for row in rows if _status(row) not in {"blocked", "cancelled"}
                          and week <= row.starts_at.astimezone(zone).date() < dates[-1])
    staff = dict.fromkeys(sorted({row.staff_id for row in rows}), 0.0)
    days = []
    for index, (start, end) in enumerate(zip(boundaries, boundaries[1:], strict=False)):
        minutes = 0.0
        for row in rows:
            overlap_start = max(row.starts_at, start)
            overlap_end = min(row.ends_at, end)
            if row.state != "cancelled" and overlap_end > overlap_start:
                elapsed = _duration(overlap_start, overlap_end)
                staff[row.staff_id] += elapsed
                minutes += elapsed
        days.append({"date": str(dates[index]), "calendar_minutes": minutes})
    offsets = dict.fromkeys(_offset(datetime.combine(day, time(12), tzinfo=UTC), zone) for day in dates[:7])
    return {
        "week_start": str(week), "week_end": str(dates[6]), "utc_offsets": list(offsets),
        "calendar_minutes": sum(day["calendar_minutes"] for day in days),
        "service_mix": [{"name": name, "count": count} for name, count in sorted(
            service_mix.items(), key=lambda entry: (-entry[1], entry[0].casefold()))],
        "staff_workload": [{"staff_id": staff_id, "cleaner": _cleaner(staff_id), "calendar_minutes": minutes}
                           for staff_id, minutes in staff.items()],
        "days": days,
        "links": {"overview": _link(origin, week=week), "calendar": _link(origin, "calendar", week=week)},
    }


def _day_detail(rows: list[BookingView], day: date, zone: ZoneInfo, origin: str) -> dict:
    start, end = _day_start(day, zone), _day_start(day + timedelta(days=1), zone)
    overlapping = [row for row in rows if min(row.ends_at, end) > max(row.starts_at, start)]
    counts = Counter(_status(row) for row in overlapping)
    entries = []
    for row in overlapping[:25]:
        entry = _appointment(row, zone, origin)
        entry.update({
            "starts_in_day_at": _local(max(row.starts_at, start), zone),
            "ends_in_day_at": _local(min(row.ends_at, end), zone),
            "continues_before": row.starts_at < start,
            "continues_after": row.ends_at > end,
        })
        entries.append(entry)
    return {"date": str(day), "appointments": counts["confirmed"] + counts["completed"],
            "unavailable": counts["blocked"], "cancelled": counts["cancelled"], "entries": entries,
            "total_entries": len(overlapping)}


def _weekly_stats(state: BusinessSnapshot, query: WeekInputs, now: datetime, zone: ZoneInfo, origin: str) -> dict:
    first, current, last = _week_range(state, now.astimezone(zone).date())
    week = _day(query.week_start) or current
    comparison = _day(query.compare_week_start)
    for selected in (week, comparison):
        if selected is not None and (selected.weekday() != 0 or not first <= selected <= last):
            raise DomainError("MCP_WEEK_UNAVAILABLE", "Choose a Monday within the demo calendar.", 422)
    day = _day(query.day)
    if day is not None and not week <= day < week + timedelta(days=7):
        raise DomainError("MCP_DAY_UNAVAILABLE", "Choose a day in the selected week.", 422)
    rows = _calendar(state)
    result = _week(rows, week, zone, origin)
    result.update({
        "as_of": _local(now, zone),
        "coverage": {"first_week_start": str(first), "last_week_start": str(last),
                     "basis": "The saved Juniper demo calendar. Earlier business history is unavailable."},
        "calendar_minutes_basis": "Scheduled work and unavailable time, excluding cancelled time.",
    })
    if comparison is not None:
        result["comparison"] = _week(rows, comparison, zone, origin)
    if day is not None:
        result["day_detail"] = _day_detail(rows, day, zone, origin)
    return result


def _page(
    rows: list[T], query: PageInputs, selection: str, workspace: Workspace, grant: ActiveGrant, key: str,
) -> tuple[list[T], str | None]:
    context = f"mcp-business-page-v1:{workspace.id}:{workspace.generation}:{workspace.revision}:{grant.id}:{selection}"

    def signature(position: bytes) -> bytes:
        return hmac.digest(key.encode(), context.encode() + position, hashlib.sha256)

    offset = 0
    if query.cursor:
        value = base64.urlsafe_b64decode(query.cursor)
        position, mac = value[:4], value[4:]
        offset = int.from_bytes(position, byteorder="big")
        if not hmac.compare_digest(mac, signature(position)) or not 0 < offset < len(rows):
            raise DomainError("MCP_CURSOR_STALE", "Start a new list to see the current results.", 422)
    stop = offset + (query.limit or 10)
    if stop >= len(rows):
        return rows[offset:stop], None
    position = stop.to_bytes(4, byteorder="big")
    return rows[offset:stop], base64.urlsafe_b64encode(position + signature(position)).decode()


def _range(query: PageInputs, first: date, last: date, low: date | None, high: date | None):
    start = _day(query.start, low)
    end = _day(query.end, high)
    if query.start is not None and query.end is None and start is not None:
        end = min(last, start + timedelta(days=min(6, max(0, (last - start).days))))
    elif query.end is not None and query.start is None and end is not None:
        start = max(first, end - timedelta(days=min(6, max(0, (end - first).days))))
    if start is None and end is None:
        return None, None
    if start is None or end is None or not first <= start <= end <= last or (end - start).days > 30:
        raise DomainError("MCP_RANGE_UNAVAILABLE", "Choose up to 31 dates within the demo calendar.", 422)
    return start, end


def _appointments(
    state: BusinessSnapshot, query: AppointmentInputs, now: datetime, zone: ZoneInfo, origin: str,
    workspace: Workspace, grant: ActiveGrant, cursor_key: str,
) -> dict:
    rows = _calendar(state)
    if query.appointment_id is not None:
        if any((query.start, query.end, query.staff_id, query.status, query.cursor, query.limit)):
            raise DomainError("MCP_FIELDS_INVALID", "Look up an appointment by its reference alone.", 422)
        row = next((row for row in rows if row.id == query.appointment_id), None)
        if row is None:
            raise DomainError("MCP_APPOINTMENT_UNAVAILABLE", "That appointment is unavailable.", 404)
        return {"as_of": _local(now, zone), "appointment": _appointment(row, zone, origin)}
    first, current, last = _week_range(state, now.astimezone(zone).date())
    start, end = _range(query, first, last + timedelta(days=6), current, current + timedelta(days=6))
    assert start is not None and end is not None
    bounds = _day_start(start, zone), _day_start(end + timedelta(days=1), zone)
    rows = [row for row in rows if row.starts_at < bounds[1] and row.ends_at > bounds[0]
            and (query.staff_id is None or row.staff_id == query.staff_id)
            and (query.status is None or _status(row) == query.status)]
    selection = json.dumps(("appointments", str(start), str(end), query.staff_id, query.status))
    page, cursor = _page(rows, query, selection, workspace, grant, cursor_key)
    return {"as_of": _local(now, zone), "start": str(start), "end": str(end), "total": len(rows),
            "appointments": [_appointment(row, zone, origin) for row in page], "next_cursor": cursor,
            "url": _link(origin, "calendar", week=domain.week_start(start))}


def _availability(db, workspace: Workspace, row: RequestView, query: RequestInputs,
                  now: datetime, zone: ZoneInfo) -> dict:
    enquiry = service.owned_request(db, workspace, row.id)
    start = _day(query.availability_start) or now.astimezone(zone).date()
    result = service.request_week(db, workspace, enquiry, now, start=start)
    days = []
    for day in result["days"]:
        slots = []
        for slot in day["slots"]:
            local = slot["start"].astimezone(zone)
            period = "morning" if local.hour < 12 else "afternoon"
            staff = [staff for staff in slot["staff_ids"] if query.staff_id is None or staff == query.staff_id]
            if staff and (query.period is None or query.period == period):
                slots.append({"preferred_at": _local(slot["start"], zone), "ends_at": _local(slot["end"], zone),
                              "staff_ids": staff})
        status = "busy" if day["status"] == "available" and not slots else day["status"]
        days.append({"date": str(day["date"]), "weekday": day["weekday"], "status": status, "slots": slots})
    return {"start": str(result["week_start"]), "minutes": result["minutes"], "days": days,
            "can_previous": result["can_previous"], "can_next": result["can_next"]}


def _requests(
    db, state: BusinessSnapshot, query: RequestInputs, now: datetime, zone: ZoneInfo, origin: str,
    workspace: Workspace, grant: ActiveGrant, cursor_key: str,
) -> dict:
    if query.request_id is not None:
        if any((query.start, query.end, query.status, query.service, query.cursor, query.limit)):
            raise DomainError("MCP_FIELDS_INVALID", "Select a request reference and optional availability filters.",
                              422)
        row = next((row for row in state.requests if row.id == query.request_id), None)
        if row is None:
            raise DomainError("MCP_REQUEST_UNAVAILABLE", "That request is unavailable.", 404)
        availability = _availability(db, workspace, row, query, now, zone) if row.status in REQUEST_ACTIONS else None
        return {"as_of": _local(now, zone), "request": _request(row, zone, origin), "availability": availability}
    if any((query.availability_start, query.period, query.staff_id)):
        raise DomainError("MCP_FIELDS_INVALID", "Include a request reference to look up available times.", 422)
    first, _, last = _week_range(state, now.astimezone(zone).date())
    start, end = _range(query, first, last + timedelta(days=6), None, None)
    rows = sorted((row for row in state.requests if (query.status is None or row.status == query.status)
                   and (query.service is None or row.fields.service == query.service)
                   and (start is None or start <= row.preferred_at.astimezone(zone).date())
                   and (end is None or row.preferred_at.astimezone(zone).date() <= end)),
                  key=lambda row: (row.preferred_at, row.id))
    selection = json.dumps(("requests", str(start), str(end), query.status, query.service))
    page, cursor = _page(rows, query, selection, workspace, grant, cursor_key)
    return {"as_of": _local(now, zone), "start": str(start) if start else None, "end": str(end) if end else None,
            "date_basis": "Preferred appointment date", "total": len(rows),
            "requests": [_request(row, zone, origin) for row in page], "next_cursor": cursor,
            "url": _link(origin, "requests")}


def business_read(
    db, workspace: Workspace, grant: ActiveGrant, operation: str, fields: dict[str, object], now: datetime,
    state: BusinessSnapshot, origin: str, *, cursor_key: str,
) -> dict[str, object]:
    zone = ZoneInfo(workspace.timezone)
    try:
        match operation:
            case "get_business_overview" if not fields:
                return _overview(state, now, zone, origin)
            case "get_business_weekly_stats":
                return _weekly_stats(state, WeekInputs.model_validate(fields), now, zone, origin)
            case "list_business_appointments":
                return _appointments(state, AppointmentInputs.model_validate(fields), now, zone, origin,
                                     workspace, grant, cursor_key)
            case "list_business_requests":
                return _requests(db, state, RequestInputs.model_validate(fields), now, zone, origin,
                                 workspace, grant, cursor_key)
    except (ValidationError, ValueError, OverflowError):
        # Pydantic errors may contain submitted values. Keep the public error fixed and bounded.
        pass
    raise DomainError("MCP_FIELDS_INVALID", "Choose valid business tool inputs.", 422)
