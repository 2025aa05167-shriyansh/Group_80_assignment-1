from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Protocol


class BookingLookup(Protocol):
    def has_booking_at(self, appointment_date: str, appointment_time: str) -> bool: ...


SERVICES = {
    "consultation": "consultation",
    "check-up": "check-up",
    "haircut": "haircut",
}

OPENING_TIME = time(9, 0)
CLOSING_TIME = time(17, 0)
ALTERNATIVE_LIMIT = 3


@dataclass(frozen=True)
class AvailabilityResult:
    available: bool
    reason: str
    suggested_slots: tuple[tuple[str, str], ...] = ()


def _is_opening_slot(slot: time) -> bool:
    return (
        OPENING_TIME <= slot < CLOSING_TIME
        and slot.minute in (0, 30)
        and slot.second == 0
        and slot.microsecond == 0
    )


def _suggest_slots(
    store: BookingLookup, requested_date: date, requested_time: time
) -> tuple[tuple[str, str], ...]:
    suggestions: list[tuple[str, str]] = []
    for day_offset in range(6):
        candidate_date = requested_date + timedelta(days=day_offset)
        if candidate_date.weekday() >= 5:
            continue
        for minute_of_day in range(9 * 60, 17 * 60, 30):
            candidate_time = time(minute_of_day // 60, minute_of_day % 60)
            if day_offset == 0 and candidate_time <= requested_time:
                continue
            date_text = candidate_date.isoformat()
            time_text = candidate_time.strftime("%H:%M")
            if not store.has_booking_at(date_text, time_text):
                suggestions.append((date_text, time_text))
                if len(suggestions) == ALTERNATIVE_LIMIT:
                    return tuple(suggestions)
    return tuple(suggestions)


def check_availability(
    store: BookingLookup,
    service: str,
    appointment_date: str,
    appointment_time: str,
) -> AvailabilityResult:
    if service not in SERVICES.values():
        return AvailabilityResult(False, "unsupported service")

    try:
        requested_date = date.fromisoformat(appointment_date)
    except ValueError:
        return AvailabilityResult(False, "invalid date")

    try:
        requested_time = time.fromisoformat(appointment_time)
    except ValueError:
        return AvailabilityResult(False, "invalid time")

    if requested_date < date.today():
        return AvailabilityResult(False, "date is in the past")
    if requested_date.weekday() >= 5:
        return AvailabilityResult(
            False,
            "appointments are available Monday through Friday",
            _suggest_slots(
                store, requested_date + timedelta(days=1), time(8, 30)
            ),
        )
    if not _is_opening_slot(requested_time):
        return AvailabilityResult(
            False,
            "the time is outside opening hours or not on a 30-minute slot",
            _suggest_slots(store, requested_date, requested_time),
        )
    if store.has_booking_at(appointment_date, appointment_time):
        return AvailabilityResult(
            False,
            "the slot has already been booked",
            _suggest_slots(store, requested_date, requested_time),
        )
    return AvailabilityResult(True, "slot is available")