"""Customer projections exercise the existing money, time and eligibility rules."""

from datetime import UTC, date, datetime, timedelta

import pytest

from choreograph import domain
from choreograph.errors import DomainError
from choreograph.mcp import customer

NOW = datetime(2026, 12, 7, 6, tzinfo=UTC)


def test_catalogue_exposes_every_service_and_quote_option():
    result = customer.catalogue()
    assert result["currency"] == "USD"
    assert {item["id"]: (item["name"], item["bedrooms"]) for item in result["services"]} == {
        "regular": ("Regular cleaning", [1, 2, 3]),
        "deep": ("Deep cleaning", [1, 2, 3]),
        "move-out": ("Move-out cleaning", [1, 2, 3]),
    }
    assert result["add_ons"] == [{"id": "oven", "name": "Inside oven", "cents": 2500, "minutes": 30}]
    assert result["required_quote_fields"] == ["service", "bedrooms"]


@pytest.mark.parametrize(
    "service,bedrooms", [(name, size) for name, rates in domain.RATES.items() for size in rates]
)
@pytest.mark.parametrize("oven", [False, True])
def test_tool_quote_matches_itemized_domain_quote(service, bedrooms, oven):
    result = customer.get_quote(service, bedrooms, oven, revision=7)
    assert result == {
        "status": "quoted",
        "missing": [],
        "quote": {
            "service": service,
            "bedrooms": bedrooms,
            "oven": oven,
            **domain.quote(service, bedrooms, oven, 7),
        },
    }


def test_quote_asks_for_missing_details_and_rejects_unsupported_values():
    assert customer.get_quote(bedrooms=2) == {
        "status": "details_needed",
        "quote": None,
        "missing": ["service"],
    }
    assert customer.get_quote("regular")["missing"] == ["bedrooms"]
    for args in [("carpet", None), (None, True), (None, 4), ("deep", 2, 1)]:
        with pytest.raises(DomainError, match="SERVICE_UNSUPPORTED"):
            customer.get_quote(*args)


def test_fully_booked_requested_day_stays_visible_and_alternatives_fit_the_full_quote():
    start = datetime(2026, 12, 11, 7, tzinfo=UTC)  # Friday at 09:00 UTC+02:00.
    busy = [domain.Busy(staff, start, start + timedelta(hours=9)) for staff in domain.STAFF_IDS]
    result = customer.find_appointments(
        zone="Africa/Cairo", now=NOW, busy=busy, start="Friday", service="regular", bedrooms=2, oven=True
    )
    assert result["week_start"] == "2026-12-11"
    assert result["quote"]["cents"] == 10500 and result["quote"]["minutes"] == 150
    assert result["days"][0] == {"date": "2026-12-11", "weekday": "Friday", "status": "busy", "slots": []}
    assert result["days"][2]["status"] == "closed"
    assert len(result["days"]) == 7
    slots = result["days"][1]["slots"]
    assert len(slots) == customer.SLOTS_PER_DAY
    assert slots[0] == {"start": "2026-12-12T09:00:00+02:00", "end": "2026-12-12T11:30:00+02:00"}
    assert all(set(slot) == {"start", "end"} for slot in slots)
    assert all(
        datetime.fromisoformat(slot["end"]) - datetime.fromisoformat(slot["start"]) == timedelta(minutes=150)
        for day in result["days"]
        for slot in day["slots"]
    )


def test_incomplete_quote_keeps_supplied_service_and_only_reports_day_possibilities():
    start = datetime(2026, 12, 7, 11, tzinfo=UTC)  # Two morning hours remain for an unspecified clean.
    busy = [domain.Busy(staff, start, start + timedelta(hours=7)) for staff in domain.STAFF_IDS]
    generic = customer.find_appointments(zone="UTC", now=NOW, busy=busy)
    move_out = customer.find_appointments(zone="UTC", now=NOW, busy=busy, service="move-out")
    assert generic["days"][0]["status"] == "available"
    assert move_out["days"][0]["status"] == "busy"
    assert move_out["missing"] == ["bedrooms"] and move_out["quote"] is None
    assert all(not day["slots"] for day in generic["days"] + move_out["days"])


def test_requested_period_applies_to_slot_local_time_for_both_exact_and_potential_openings():
    start = datetime(2026, 12, 7, 10, tzinfo=UTC)  # From noon UTC+02:00 only mornings are open.
    busy = [domain.Busy(staff, start, start + timedelta(hours=6)) for staff in domain.STAFF_IDS]
    afternoon = customer.find_appointments(
        zone="Africa/Cairo", now=NOW, busy=busy, service="regular", bedrooms=1, period="afternoon"
    )
    projected = customer.find_appointments(zone="Africa/Cairo", now=NOW, busy=busy, period="afternoon")
    morning = customer.find_appointments(
        zone="Africa/Cairo", now=NOW, busy=busy, service="regular", bedrooms=1, period="morning"
    )
    assert afternoon["days"][0]["status"] == projected["days"][0]["status"] == "busy"
    assert morning["days"][0]["slots"][0]["start"] == "2026-12-07T09:00:00+02:00"
    assert all(
        datetime.fromisoformat(slot["start"]).hour >= 12 for day in afternoon["days"] for slot in day["slots"]
    )


def test_exact_local_start_filters_before_daily_limit_and_respects_complete_cleaning_duration():
    conflict = datetime(2026, 12, 7, 15, tzinfo=UTC)  # 17:00 locally, during a 15:00 three-bedroom cleaning.
    busy = [domain.Busy(staff, conflict, conflict + timedelta(minutes=30)) for staff in domain.STAFF_IDS]
    inputs = {"zone": "Africa/Cairo", "now": NOW, "busy": busy, "service": "regular", "bedrooms": 3}
    afternoon = customer.find_appointments(**inputs, period="afternoon")
    exact = customer.find_appointments(**inputs, start_time="15:00")
    assert len(afternoon["days"][1]["slots"]) == customer.SLOTS_PER_DAY
    assert afternoon["days"][1]["slots"][-1]["start"] == "2026-12-08T13:00:00+02:00"
    assert exact["days"][0]["status"] == "busy" and exact["days"][0]["slots"] == []
    assert exact["days"][1]["slots"] == [
        {"start": "2026-12-08T15:00:00+02:00", "end": "2026-12-08T17:30:00+02:00"}
    ]
    assert exact["days"][6]["status"] == "closed" and exact["days"][6]["slots"] == []
    with pytest.raises(DomainError, match="TIME_UNCLEAR"):
        customer.find_appointments(**inputs, start_time="3 pm")


def test_relative_dates_use_local_today_and_slot_offsets_follow_dst():
    near_midnight = datetime(2026, 10, 25, 12, tzinfo=UTC)  # Monday in Auckland.
    tomorrow = customer.find_appointments(
        zone="Pacific/Auckland", now=near_midnight, busy=[], start="tomorrow"
    )
    assert tomorrow["week_start"] == "2026-10-27"
    dst_week = customer.find_appointments(
        zone="America/New_York",
        now=datetime(2026, 10, 31, 11, tzinfo=UTC),
        busy=[],
        start="today",
        service="deep",
        bedrooms=2,
    )
    assert dst_week["days"][0]["slots"][0]["start"] == "2026-10-31T09:00:00-04:00"
    assert dst_week["days"][1]["status"] == "closed"
    assert dst_week["days"][2]["slots"][0]["start"] == "2026-11-02T09:00:00-05:00"


def test_elapsed_today_is_visible_and_last_window_marks_days_outside_the_horizon():
    elapsed = customer.find_appointments(
        zone="UTC", now=NOW.replace(hour=19), busy=[], service="deep", bedrooms=2
    )
    assert elapsed["days"][0]["status"] == "past" and elapsed["days"][0]["slots"] == []
    last_day = NOW.date() + timedelta(days=29)
    final = customer.find_appointments(zone="UTC", now=NOW, busy=[], start=last_day.isoformat())
    assert final["can_previous"] and not final["can_next"]
    assert date.fromisoformat(final["days"][-1]["date"]) == last_day + timedelta(days=6)
    assert all(day["status"] == "outside" and not day["slots"] for day in final["days"][1:])


@pytest.mark.parametrize(
    ("start", "error"),
    [
        ("12/11", "DATE_UNCLEAR"),
        ("next week", "DATE_UNCLEAR"),
        ("2026-12-06", "WEEK_UNAVAILABLE"),
        ("2027-01-06", "WEEK_UNAVAILABLE"),
    ],
)
def test_ambiguous_past_or_outside_start_requires_a_clarification(start, error):
    with pytest.raises(DomainError, match=error):
        customer.find_appointments(zone="UTC", now=NOW, busy=[], start=start)
