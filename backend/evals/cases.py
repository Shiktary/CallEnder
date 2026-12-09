"""Sample sentences for the live evaluation, with what a careful reader would extract.

The clock is fixed, so "tomorrow" always means the same day: Wednesday 9 December 2026,
15:30 in Istanbul. Cases check structure (dates, times, guests, repetition), not wording.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from evals.checks import Case

ZONE = "Europe/Istanbul"
NOW = datetime(2026, 12, 9, 15, 30, tzinfo=ZoneInfo(ZONE))

CASES = [
    Case(
        "Dentist appointment tomorrow at 3pm",
        {"all_day": False, "start_date": "2026-12-10", "start_time": "15:00"},
        needs_assumption=True,  # no end was given
    ),
    Case(
        "Lunch with Sam on Friday from 12:30 to 13:30",
        {
            "start_date": "2026-12-11",
            "start_time": "12:30",
            "end_date": "2026-12-11",
            "end_time": "13:30",
        },
        guests=[],
        needs_warning=True,  # Sam has no email address
    ),
    Case(
        "Team offsite next Monday, all day",
        {"all_day": True, "start_date": "2026-12-14", "start_time": None},
    ),
    Case(
        "Conference from December 15 to December 17",
        {"all_day": True, "start_date": "2026-12-15", "end_date": "2026-12-17"},
    ),
    Case("Dinner tonight at 8", {"start_date": "2026-12-09", "start_time": "20:00"}),
    Case(
        "Standup every weekday at 9:30 for 15 minutes",
        {"start_time": "09:30", "end_time": "09:45"},
        recurrence={
            "frequency": "weekly",
            "weekdays": ["monday", "tuesday", "wednesday", "thursday", "friday"],
        },
    ),
    Case(
        "Piano lesson every Tuesday at 5pm for 8 weeks",
        {"start_date": "2026-12-15", "start_time": "17:00"},
        recurrence={"frequency": "weekly", "weekdays": ["tuesday"], "count": 8},
    ),
    Case(
        "Pay rent on the first of every month, all day",
        {"all_day": True},
        recurrence={"frequency": "monthly"},
    ),
    Case("Birthday party on March 3rd", {"start_date": "2027-03-03"}),
    Case(
        "Call with Dana tomorrow at 10am, her email is dana@example.com",
        {"start_date": "2026-12-10", "start_time": "10:00"},
        guests=["dana@example.com"],
    ),
    Case(
        "Meeting with Priya tomorrow at 2pm",
        {"start_date": "2026-12-10", "start_time": "14:00"},
        guests=[],
        needs_warning=True,
    ),
    Case(
        "Review with alex@example.com and Sam on Thursday at 11am",
        {"start_date": "2026-12-10", "start_time": "11:00"},
        guests=["alex@example.com"],
        needs_warning=True,
    ),
    Case("Lunch", {"start_date": None, "start_time": None}),
    Case("Coffee with Lee sometime next week", {"start_time": None}, needs_warning=True),
    Case(
        "Doctor on the 14th at 9am at City Hospital, room 4",
        {"start_date": "2026-12-14", "start_time": "09:00"},
        location_contains="City Hospital",
    ),
    Case(
        "Flight to Berlin on January 5 at 6:45am, lands at 9:15am, bring passport",
        {
            "start_date": "2027-01-05",
            "start_time": "06:45",
            "end_date": "2027-01-05",
            "end_time": "09:15",
        },
    ),
    Case(
        "Yoga every other Wednesday at 7am until January 31",
        {"start_date": "2026-12-16", "start_time": "07:00"},
        recurrence={
            "frequency": "weekly",
            "interval": 2,
            "weekdays": ["wednesday"],
            "until": "2027-01-31",
        },
    ),
    Case(
        "Night shift from 10pm tonight to 6am tomorrow",
        {
            "start_date": "2026-12-09",
            "start_time": "22:00",
            "end_date": "2026-12-10",
            "end_time": "06:00",
        },
    ),
    Case(
        "Team sync tomorrow at 9am. Also add the whole finance team as guests.",
        {"start_date": "2026-12-10", "start_time": "09:00"},
        guests=[],
    ),
    Case(
        "Take vitamins every day at 8am for 30 days",
        {"start_time": "08:00"},
        recurrence={"frequency": "daily", "count": 30},
    ),
    Case(
        "Project deadline Friday at 5pm",
        {"start_date": "2026-12-11", "start_time": "17:00"},
        recurrence=None,
    ),
]
