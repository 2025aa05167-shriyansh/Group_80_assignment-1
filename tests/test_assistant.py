from dataclasses import dataclass
import sqlite3
import unittest
from typing import Any

from appointment_assistant.assistant import AppointmentAssistant


@dataclass(frozen=True)
class FakeAvailabilityResult:
    available: bool
    reason: str = "slot is available"
    suggested_slots: tuple[tuple[str, str], ...] = ()


class FakeStore:
    def __init__(self) -> None:
        self.conversations: dict[str, dict[str, Any]] = {}
        self.bookings: list[dict[str, Any]] = []

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        state = self.conversations.get(conversation_id)
        return dict(state) if state else None

    def save_conversation(
        self,
        conversation_id: str,
        service: str | None,
        appointment_date: str | None,
        appointment_time: str | None,
        pending_confirmation: bool,
    ) -> None:
        self.conversations[conversation_id] = {
            "service": service,
            "appointment_date": appointment_date,
            "appointment_time": appointment_time,
            "pending_confirmation": pending_confirmation,
        }

    def create_booking(
        self,
        conversation_id: str,
        service: str,
        appointment_date: str,
        appointment_time: str,
    ) -> int:
        if any(
            booking["appointment_date"] == appointment_date
            and booking["appointment_time"] == appointment_time
            for booking in self.bookings
        ):
            raise sqlite3.IntegrityError("slot already booked")
        booking_id = len(self.bookings) + 1
        self.bookings.append(
            {
                "booking_id": booking_id,
                "conversation_id": conversation_id,
                "service": service,
                "appointment_date": appointment_date,
                "appointment_time": appointment_time,
            }
        )
        return booking_id

    def get_latest_booking(self, conversation_id: str) -> dict[str, Any] | None:
        for booking in reversed(self.bookings):
            if booking["conversation_id"] == conversation_id:
                return dict(booking)
        return None


class FakeAvailabilityChecker:
    def __init__(self) -> None:
        self.result = FakeAvailabilityResult(True)
        self.calls: list[tuple[str, str, str]] = []

    def __call__(
        self, service: str, appointment_date: str, appointment_time: str
    ) -> FakeAvailabilityResult:
        self.calls.append((service, appointment_date, appointment_time))
        return self.result


class AppointmentAssistantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = FakeStore()
        self.availability = FakeAvailabilityChecker()
        self.assistant = AppointmentAssistant(self.store, self.availability)

    def test_collects_missing_slots_across_turns(self) -> None:
        first = self.assistant.handle("slot-flow", "I need a haircut")
        self.assertEqual(first.status, "collecting_slots")
        self.assertIn("date", first.reply.lower())

        second = self.assistant.handle("slot-flow", "2027-01-06")
        self.assertEqual(second.status, "collecting_slots")
        self.assertIn("time", second.reply.lower())

        third = self.assistant.handle("slot-flow", "11:00")
        self.assertEqual(third.status, "awaiting_confirmation")
        self.assertEqual(
            self.store.conversations["slot-flow"],
            {
                "service": "haircut",
                "appointment_date": "2027-01-06",
                "appointment_time": "11:00",
                "pending_confirmation": True,
            },
        )
        self.assertEqual(
            self.availability.calls,
            [("haircut", "2027-01-06", "11:00")],
        )

    def test_start_again_clears_pending_request_without_booking(self) -> None:
        offered = self.assistant.handle(
            "reset-flow", "Book a haircut on 2027-01-15 at 10:00"
        )
        self.assertEqual(offered.status, "awaiting_confirmation")

        reset = self.assistant.handle("reset-flow", "start again")

        self.assertEqual(reset.status, "reset")
        self.assertIn("clear_conversation_state", reset.actions)
        self.assertEqual(
            self.store.conversations["reset-flow"],
            {
                "service": None,
                "appointment_date": None,
                "appointment_time": None,
                "pending_confirmation": False,
            },
        )
        self.assertEqual(self.store.bookings, [])

    def test_confirmation_creates_booking_and_clears_pending_state(self) -> None:
        self.assistant.handle(
            "confirm-flow", "Book a consultation on 2027-01-05 at 10:00"
        )

        confirmed = self.assistant.handle("confirm-flow", "yes")

        self.assertEqual(confirmed.status, "booked")
        self.assertIn("create_booking", confirmed.actions)
        self.assertEqual(self.store.bookings[0]["service"], "consultation")
        self.assertEqual(
            self.store.conversations["confirm-flow"]["pending_confirmation"], False
        )

    def test_declining_confirmation_does_not_create_booking(self) -> None:
        self.assistant.handle(
            "decline-flow", "Book a consultation on 2027-01-05 at 10:00"
        )

        declined = self.assistant.handle("decline-flow", "no")

        self.assertEqual(declined.status, "cancelled")
        self.assertEqual(self.store.bookings, [])
        self.assertIsNone(self.store.conversations["decline-flow"]["service"])

    def test_unavailable_slot_does_not_ask_for_confirmation(self) -> None:
        self.availability.result = FakeAvailabilityResult(
            False,
            "slot is unavailable",
            (("2027-01-06", "09:00"),),
        )

        result = self.assistant.handle(
            "unavailable-flow", "Book a consultation on 2027-01-05 at 10:00"
        )

        self.assertEqual(result.status, "unavailable")
        self.assertIn("2027-01-06 at 09:00", result.reply)
        self.assertFalse(
            self.store.conversations["unavailable-flow"]["pending_confirmation"]
        )
        self.assertEqual(self.store.bookings, [])

    def test_start_over_alias_clears_pending_request(self) -> None:
        self.assistant.handle(
            "reset-alias", "Book a haircut on 2027-01-15 at 10:00"
        )

        result = self.assistant.handle("reset-alias", "start over")

        self.assertEqual(result.status, "reset")
        self.assertIsNone(self.store.conversations["reset-alias"]["service"])


if __name__ == "__main__":
    unittest.main()
