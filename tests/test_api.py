from dataclasses import dataclass
from datetime import date, timedelta
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from appointment_assistant.api import create_app
from appointment_assistant.main import create_application


@dataclass(frozen=True)
class FakeResult:
    reply: str
    status: str
    actions: tuple[str, ...]


class FakeAssistant:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def handle(self, conversation_id: str, message: str) -> FakeResult:
        self.calls.append((conversation_id, message))
        return FakeResult("Please choose a service.", "collecting_slots", ())


class ChatApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assistant = FakeAssistant()
        self.client = TestClient(create_app(self.assistant))

    def tearDown(self) -> None:
        self.client.close()

    def test_health_endpoint_reports_ok(self) -> None:
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_valid_request_is_delegated_to_assistant(self) -> None:
        response = self.client.post(
            "/chat",
            json={"conversation_id": "chat-1", "message": "Hello"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "conversation_id": "chat-1",
                "reply": "Please choose a service.",
                "status": "collecting_slots",
                "actions": [],
            },
        )
        self.assertEqual(self.assistant.calls, [("chat-1", "Hello")])

    def test_message_at_maximum_length_is_accepted(self) -> None:
        response = self.client.post(
            "/chat",
            json={"conversation_id": "max-length", "message": "x" * 1000},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.assistant.calls, [("max-length", "x" * 1000)])

    def test_message_over_maximum_length_is_rejected(self) -> None:
        response = self.client.post(
            "/chat",
            json={"conversation_id": "long-message", "message": "x" * 1001},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.assistant.calls, [])

    def test_invalid_conversation_id_is_rejected(self) -> None:
        response = self.client.post(
            "/chat",
            json={
                "conversation_id": "id with spaces",
                "message": "Hello",
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.assistant.calls, [])

    def test_blank_message_is_rejected(self) -> None:
        response = self.client.post(
            "/chat",
            json={"conversation_id": "blank-message", "message": "   "},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.assistant.calls, [])

    def test_application_factory_runs_real_booking_workflow(self) -> None:
        appointment_date = date.today() + timedelta(days=1)
        while appointment_date.weekday() >= 5:
            appointment_date += timedelta(days=1)

        with tempfile.TemporaryDirectory() as temp_dir:
            app = create_application(Path(temp_dir) / "application.sqlite3")
            with TestClient(app) as client:
                self.assertEqual(client.get("/health").json(), {"status": "ok"})
                offered = client.post(
                    "/chat",
                    json={
                        "conversation_id": "integrated-flow",
                        "message": (
                            "Book a consultation on "
                            f"{appointment_date.isoformat()} at 10:00"
                        ),
                    },
                )
                self.assertEqual(
                    offered.json()["status"], "awaiting_confirmation"
                )

                confirmed = client.post(
                    "/chat",
                    json={
                        "conversation_id": "integrated-flow",
                        "message": "yes",
                    },
                )
                self.assertEqual(confirmed.json()["status"], "booked")

                recalled = client.post(
                    "/chat",
                    json={
                        "conversation_id": "integrated-flow",
                        "message": "What did I book?",
                    },
                )
                self.assertEqual(recalled.json()["status"], "booking_recalled")
                self.assertIn(
                    appointment_date.isoformat(), recalled.json()["reply"]
                )


if __name__ == "__main__":
    unittest.main()
