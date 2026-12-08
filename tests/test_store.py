import sqlite3
import tempfile
import unittest
from pathlib import Path

from appointment_assistant.store import BookingStore


class BookingStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "appointments.sqlite3"
        self.store = BookingStore(self.database)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_conversation_state_persists_and_can_be_updated(self) -> None:
        self.store.save_conversation(
            "conversation-1",
            "consultation",
            "2027-01-05",
            "10:00",
            True,
        )
        reopened_store = BookingStore(self.database)
        reopened_store.save_conversation(
            "conversation-1",
            "haircut",
            "2027-01-06",
            "11:00",
            False,
        )

        state = self.store.get_conversation("conversation-1")

        self.assertIsNotNone(state)
        self.assertEqual(state["service"], "haircut")
        self.assertEqual(state["appointment_date"], "2027-01-06")
        self.assertEqual(state["appointment_time"], "11:00")
        self.assertFalse(state["pending_confirmation"])

    def test_get_conversation_returns_none_when_state_is_missing(self) -> None:
        self.assertIsNone(self.store.get_conversation("missing"))

    def test_booking_persists_and_slot_lookup_updates(self) -> None:
        self.assertFalse(self.store.has_booking_at("2027-01-05", "10:00"))

        booking_id = self.store.create_booking(
            "conversation-1",
            "consultation",
            "2027-01-05",
            "10:00",
        )
        reopened_store = BookingStore(self.database)

        self.assertGreater(booking_id, 0)
        self.assertTrue(reopened_store.has_booking_at("2027-01-05", "10:00"))
        self.assertEqual(
            reopened_store.get_latest_booking("conversation-1")["booking_id"],
            booking_id,
        )

    def test_duplicate_date_and_time_is_rejected(self) -> None:
        self.store.create_booking(
            "conversation-1",
            "consultation",
            "2027-01-05",
            "10:00",
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.create_booking(
                "conversation-2",
                "haircut",
                "2027-01-05",
                "10:00",
            )

    def test_booking_history_is_ordered_and_conversation_scoped(self) -> None:
        first_id = self.store.create_booking(
            "conversation-1",
            "consultation",
            "2027-01-05",
            "10:00",
        )
        second_id = self.store.create_booking(
            "conversation-1",
            "haircut",
            "2027-01-06",
            "11:00",
        )
        self.store.create_booking(
            "conversation-2",
            "check-up",
            "2027-01-07",
            "12:00",
        )

        history = self.store.list_bookings("conversation-1")

        self.assertEqual(
            [booking["booking_id"] for booking in history],
            [first_id, second_id],
        )
        self.assertEqual(
            [booking["service"] for booking in history],
            ["consultation", "haircut"],
        )
        self.assertTrue(
            all(
                booking["conversation_id"] == "conversation-1"
                for booking in history
            )
        )
        self.assertEqual(self.store.list_bookings("unknown"), [])


if __name__ == "__main__":
    unittest.main()
