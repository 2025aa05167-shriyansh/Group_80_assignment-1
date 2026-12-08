from datetime import date, timedelta
import unittest

from appointment_assistant.tools import check_availability


class FakeBookingLookup:
    def __init__(self) -> None:
        self.booked_slots: set[tuple[str, str]] = set()

    def has_booking_at(self, appointment_date: str, appointment_time: str) -> bool:
        return (appointment_date, appointment_time) in self.booked_slots


def next_weekday(starting_after_days: int = 0) -> date:
    candidate = date.today() + timedelta(days=starting_after_days)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


def next_weekend_day() -> date:
    candidate = date.today()
    while candidate.weekday() < 5:
        candidate += timedelta(days=1)
    return candidate


def following_weekday(starting_from: date) -> date:
    candidate = starting_from
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


class AvailabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = FakeBookingLookup()

    def test_available_weekday_opening_slot_is_accepted(self) -> None:
        appointment_date = next_weekday(1).isoformat()

        result = check_availability(
            self.store, "consultation", appointment_date, "09:00"
        )

        self.assertTrue(result.available)
        self.assertEqual(result.reason, "slot is available")
        self.assertEqual(result.suggested_slots, ())

    def test_unsupported_service_and_invalid_date_or_time_are_rejected(self) -> None:
        appointment_date = next_weekday(1).isoformat()

        unsupported = check_availability(
            self.store, "massage", appointment_date, "10:00"
        )
        invalid_date = check_availability(
            self.store, "consultation", "not-a-date", "10:00"
        )
        invalid_time = check_availability(
            self.store, "consultation", appointment_date, "25:00"
        )

        self.assertEqual(unsupported.reason, "unsupported service")
        self.assertEqual(invalid_date.reason, "invalid date")
        self.assertEqual(invalid_time.reason, "invalid time")

    def test_past_date_is_rejected(self) -> None:
        result = check_availability(
            self.store,
            "consultation",
            (date.today() - timedelta(days=1)).isoformat(),
            "10:00",
        )

        self.assertFalse(result.available)
        self.assertEqual(result.reason, "date is in the past")

    def test_weekend_request_suggests_next_weekday_slots(self) -> None:
        weekend = next_weekend_day()

        result = check_availability(
            self.store, "check-up", weekend.isoformat(), "10:00"
        )

        first_weekday = following_weekday(weekend + timedelta(days=1))
        expected = tuple(
            (first_weekday.isoformat(), slot)
            for slot in ("09:00", "09:30", "10:00")
        )
        self.assertFalse(result.available)
        self.assertIn("Monday through Friday", result.reason)
        self.assertEqual(result.suggested_slots, expected)

    def test_closing_boundary_and_off_grid_times_are_rejected(self) -> None:
        appointment_date = next_weekday(1).isoformat()

        closing = check_availability(
            self.store, "consultation", appointment_date, "17:00"
        )
        off_grid = check_availability(
            self.store, "consultation", appointment_date, "09:15"
        )
        fractional = check_availability(
            self.store, "consultation", appointment_date, "09:00:00.5"
        )

        self.assertFalse(closing.available)
        self.assertFalse(off_grid.available)
        self.assertFalse(fractional.available)
        self.assertIn("outside opening hours", closing.reason)

    def test_alternatives_are_chronological_and_limited_to_three(self) -> None:
        appointment_date = next_weekday(1).isoformat()
        self.store.booked_slots.add((appointment_date, "09:00"))

        result = check_availability(
            self.store, "consultation", appointment_date, "08:30"
        )

        self.assertEqual(
            result.suggested_slots,
            (
                (appointment_date, "09:30"),
                (appointment_date, "10:00"),
                (appointment_date, "10:30"),
            ),
        )

    def test_alternatives_skip_booked_slots_and_advance_to_next_weekday(self) -> None:
        appointment_date = next_weekday(1)
        self.store.booked_slots.update(
            {
                (appointment_date.isoformat(), "09:00"),
                (appointment_date.isoformat(), "09:30"),
                (appointment_date.isoformat(), "10:00"),
                (appointment_date.isoformat(), "10:30"),
            }
        )

        result = check_availability(
            self.store, "haircut", appointment_date.isoformat(), "09:00"
        )

        self.assertEqual(
            result.suggested_slots,
            (
                (appointment_date.isoformat(), "11:00"),
                (appointment_date.isoformat(), "11:30"),
                (appointment_date.isoformat(), "12:00"),
            ),
        )

    def test_full_later_slots_roll_alternatives_forward(self) -> None:
        appointment_date = next_weekday(1)
        for hour in range(9, 17):
            for minute in (0, 30):
                self.store.booked_slots.add(
                    (
                        appointment_date.isoformat(),
                        f"{hour:02d}:{minute:02d}",
                    )
                )
        next_day = following_weekday(appointment_date + timedelta(days=1))

        result = check_availability(
            self.store, "consultation", appointment_date.isoformat(), "16:30"
        )

        self.assertEqual(
            result.suggested_slots,
            (
                (next_day.isoformat(), "09:00"),
                (next_day.isoformat(), "09:30"),
                (next_day.isoformat(), "10:00"),
            ),
        )


if __name__ == "__main__":
    unittest.main()