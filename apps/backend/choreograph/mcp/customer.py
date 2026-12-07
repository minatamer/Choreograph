"""Customer-facing catalogue, quote, and appointment projections for MCP."""

import re
from datetime import date, datetime, time, timedelta
from typing import Literal, NotRequired
from zoneinfo import ZoneInfo

from typing_extensions import TypedDict

from choreograph import domain
from choreograph.errors import DomainError

Period = Literal["morning", "afternoon"]
QuoteField = Literal["service", "bedrooms"]
DayStatus = Literal["available", "busy", "closed", "past", "outside"]
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SLOTS_PER_DAY = 3
START_TIME_PATTERN = r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"


class QuoteLine(TypedDict):
    name: str
    cents: int
    minutes: int


class ServiceOption(TypedDict):
    id: str
    name: str
    bedrooms: list[int]


class AddOn(TypedDict):
    id: str
    name: str
    cents: int
    minutes: int


class Catalogue(TypedDict):
    currency: str
    services: list[ServiceOption]
    add_ons: list[AddOn]
    required_quote_fields: list[QuoteField]


class CustomerQuote(TypedDict):
    service: str
    bedrooms: int
    oven: bool
    currency: str
    cents: int
    minutes: int
    revision: int
    items: list[QuoteLine]


class QuoteResult(TypedDict):
    status: Literal["quoted", "details_needed"]
    quote: CustomerQuote | None
    missing: list[QuoteField]


class AppointmentSlot(TypedDict):
    start: str
    end: str
    offer_ref: NotRequired[str]


class AppointmentDay(TypedDict):
    date: str
    weekday: str
    status: DayStatus
    slots: list[AppointmentSlot]


class AppointmentWindow(TypedDict):
    week_start: str
    period: Period | None
    can_previous: bool
    can_next: bool
    quote: CustomerQuote | None
    missing: list[QuoteField]
    days: list[AppointmentDay]


def catalogue() -> Catalogue:
    """Project the demo catalogue using the same names and options as booking."""
    anchor_service, anchor_rates = next(iter(domain.RATES.items()))
    sample = domain.quote(anchor_service, min(anchor_rates), True)
    oven_item = sample["items"][1]
    return {
        "currency": sample["currency"],
        "services": [
            {"id": name, "name": domain.NAMES[name], "bedrooms": sorted(rates)}
            for name, rates in domain.RATES.items()
        ],
        "add_ons": [{"id": "oven", **oven_item}],
        "required_quote_fields": ["service", "bedrooms"],
    }


def get_quote(
    service: str | None = None, bedrooms: int | None = None, oven: bool = False, *, revision: int = 1
) -> QuoteResult:
    """Return an exact quote or the specific details needed to calculate one."""
    if (
        type(oven) is not bool
        or (service is not None and service not in domain.RATES)
        or (
            bedrooms is not None
            and (type(bedrooms) is not int or not any(bedrooms in rates for rates in domain.RATES.values()))
        )
    ):
        raise DomainError("SERVICE_UNSUPPORTED", "Choose a listed service and one to three bedrooms.", 422)
    missing: list[QuoteField] = []
    if service is None:
        missing.append("service")
    if bedrooms is None:
        missing.append("bedrooms")
    if service is None or bedrooms is None:
        return {"status": "details_needed", "quote": None, "missing": missing}
    quote: CustomerQuote = {
        "service": service,
        "bedrooms": bedrooms,
        "oven": oven,
        **domain.quote(service, bedrooms, oven, revision),
    }
    return {"status": "quoted", "quote": quote, "missing": []}


def _start_date(value: str | None, today: date) -> date:
    if value is None:
        return today
    relative = value.strip().lower()
    if relative == "today":
        return today
    if relative == "tomorrow":
        return today + timedelta(days=1)
    for weekday, name in enumerate(WEEKDAYS):
        if relative == name.lower():
            return today + timedelta(days=(weekday - today.weekday()) % len(WEEKDAYS))
    try:
        absolute = date.fromisoformat(relative)
    except ValueError:
        absolute = None
    if absolute and relative == absolute.isoformat():
        return absolute
    raise DomainError(
        "DATE_UNCLEAR", "Choose a date in YYYY-MM-DD or say today, tomorrow, or a weekday.", 422
    )


def find_appointments(
    *,
    zone: str,
    now: datetime,
    busy: list[domain.Busy],
    start: str | None = None,
    period: Period | None = None,
    start_time: str | None = None,
    service: str | None = None,
    bedrooms: int | None = None,
    oven: bool = False,
    revision: int = 1,
) -> AppointmentWindow:
    """Return a bounded seven-day calendar in the guest's saved local time."""
    if period not in (None, "morning", "afternoon"):
        raise DomainError("PERIOD_UNSUPPORTED", "Choose morning or afternoon.", 422)
    exact_time = None
    if start_time is not None:
        if not re.fullmatch(START_TIME_PATTERN, start_time):
            raise DomainError("TIME_UNCLEAR", "Choose a local start time in 24-hour HH:MM format.", 422)
        exact_time = time.fromisoformat(start_time)
    timezone = ZoneInfo(zone)
    quote_result = get_quote(service, bedrooms, oven, revision=revision)
    quote = quote_result["quote"]
    if quote:
        minutes = quote["minutes"]
    else:
        minutes = min(
            domain.quote(name, size, oven)["minutes"]
            for name, rates in domain.RATES.items()
            if service in (None, name)
            for size in rates
            if bedrooms in (None, size)
        )
    start_day = _start_date(start, now.astimezone(timezone).date())
    window = domain.availability(start_day, minutes, zone, now, busy, rolling=True)
    days: list[AppointmentDay] = []
    for source in window["days"]:
        openings: list[AppointmentSlot] = []
        for slot in source["slots"]:
            local = slot["start"].astimezone(timezone)
            if exact_time is not None and local.time() != exact_time:
                continue
            if period is not None and (local.hour < 12) != (period == "morning"):
                continue
            openings.append({"start": local.isoformat(), "end": slot["end"].astimezone(timezone).isoformat()})
            if len(openings) == SLOTS_PER_DAY:
                break
        status = source["status"]
        if status == "available" and not openings:
            status = "busy"
        day = source["date"]
        days.append(
            {
                "date": day.isoformat(),
                "weekday": WEEKDAYS[day.weekday()],
                "status": status,
                "slots": openings if quote else [],
            }
        )
    return {
        "week_start": start_day.isoformat(),
        "period": period,
        "can_previous": window["can_previous"],
        "can_next": window["can_next"],
        "quote": quote,
        "missing": quote_result["missing"],
        "days": days,
    }
