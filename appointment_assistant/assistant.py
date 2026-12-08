from dataclasses import dataclass
from datetime import date, time
import re
import sqlite3
from typing import Any, Protocol


class ConversationStore(Protocol):
    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None: ...

    def save_conversation(
        self,
        conversation_id: str,
        service: str | None,
        appointment_date: str | None,
        appointment_time: str | None,
        pending_confirmation: bool,
    ) -> None: ...

    def create_booking(
        self,
        conversation_id: str,
        service: str,
        appointment_date: str,
        appointment_time: str,
    ) -> int: ...

    def get_latest_booking(self, conversation_id: str) -> dict[str, Any] | None: ...


class AvailabilityResult(Protocol):
    available: bool
    reason: str
    suggested_slots: tuple[tuple[str, str], ...]


class AvailabilityChecker(Protocol):
    def __call__(
        self, service: str, appointment_date: str, appointment_time: str
    ) -> AvailabilityResult: ...


@dataclass(frozen=True)
class ChatResult:
    reply: str
    status: str
    actions: tuple[str, ...] = ()


SERVICES = {
    "consultation": "consultation",
    "check-up": "check-up",
    "haircut": "haircut",
}

DATE_PATTERN = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
TIME_24_PATTERN = re.compile(r"\b\d{1,2}:\d{2}\b")
TIME_12_PATTERN = re.compile(
    r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b", re.IGNORECASE
)
YES_INPUTS = {"yes", "yes please", "confirm", "confirm it", "book it"}
NO_INPUTS = {"no", "no thanks", "cancel", "don't book", "do not book"}
RESET_INPUTS = {"start over", "start again", "restart booking"}


def _extract_service(message: str) -> str | None:
    normalized = message.lower().replace("check up", "check-up").replace(
        "checkup", "check-up"
    )
    for service in SERVICES:
        if re.search(rf"\b{re.escape(service)}\b", normalized):
            return SERVICES[service]
    return None


def _extract_date(message: str) -> tuple[str | None, str | None]:
    match = DATE_PATTERN.search(message)
    if not match:
        return None, None
    value = match.group()
    try:
        date.fromisoformat(value)
    except ValueError:
        return None, "That date is invalid. Please use YYYY-MM-DD."
    return value, None


def _extract_time(message: str) -> tuple[str | None, str | None]:
    match = TIME_12_PATTERN.search(message)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        meridiem = match.group(3).lower()
        if meridiem == "pm" and hour != 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}", None

    match = TIME_24_PATTERN.search(message)
    if not match:
        return None, None
    value = match.group()
    try:
        parsed = time.fromisoformat(value)
    except ValueError:
        return None, "That time is invalid. Please use a time such as 10:00 or 2:30 PM."
    return parsed.strftime("%H:%M"), None


class AppointmentAssistant:
    def __init__(
        self,
        store: ConversationStore,
        availability_checker: AvailabilityChecker,
    ) -> None:
        self.store = store
        self.availability_checker = availability_checker

    def handle(self, conversation_id: str, message: str) -> ChatResult:
        text = message.strip()
        if not text:
            return ChatResult("Please enter a message.", "invalid_input")

        normalized = text.lower()
        if self._asks_about_existing_booking(text):
            booking = self.store.get_latest_booking(conversation_id)
            if not booking:
                return ChatResult(
                    "I don't have a confirmed booking for this conversation yet.",
                    "no_booking",
                    ("read_booking_memory",),
                )
            return ChatResult(
                f"Your latest booking is {booking['service']} on "
                f"{booking['appointment_date']} at {booking['appointment_time']} "
                f"(booking #{booking['booking_id']}).",
                "booking_recalled",
                ("read_booking_memory",),
            )

        state = self.store.get_conversation(conversation_id) or {
            "service": None,
            "appointment_date": None,
            "appointment_time": None,
            "pending_confirmation": False,
        }
        service = state["service"]
        appointment_date = state["appointment_date"]
        appointment_time = state["appointment_time"]
        pending_confirmation = bool(state["pending_confirmation"])

        if normalized in RESET_INPUTS:
            self._save(conversation_id, None, None, None, False)
            return ChatResult(
                "Starting over. Which service would you like? I can book a "
                "consultation, check-up, or haircut.",
                "reset",
                ("clear_conversation_state",),
            )

        if pending_confirmation and normalized in YES_INPUTS:
            return self._confirm(
                conversation_id, service, appointment_date, appointment_time
            )
        if pending_confirmation and normalized in NO_INPUTS:
            self._save(conversation_id, None, None, None, False)
            return ChatResult(
                "Request cancelled. No booking was created.",
                "cancelled",
                ("clear_pending_booking",),
            )

        extracted_service = _extract_service(text)
        extracted_date, date_error = _extract_date(text)
        extracted_time, time_error = _extract_time(text)
        if date_error:
            return ChatResult(date_error, "invalid_input")
        if time_error:
            return ChatResult(time_error, "invalid_input")

        if extracted_service:
            service = extracted_service
        if extracted_date:
            appointment_date = extracted_date
        if extracted_time:
            appointment_time = extracted_time

        if pending_confirmation and (
            extracted_service or extracted_date or extracted_time
        ):
            pending_confirmation = False

        self._save(
            conversation_id,
            service,
            appointment_date,
            appointment_time,
            pending_confirmation,
        )

        missing = [
            label
            for label, value in (
                ("service", service),
                ("date", appointment_date),
                ("time", appointment_time),
            )
            if not value
        ]
        if missing:
            return self._ask_for_slot(missing[0], text)

        result = self.availability_checker(service, appointment_date, appointment_time)
        if not result.available:
            self._save(
                conversation_id, service, appointment_date, appointment_time, False
            )
            suggestions = self._format_suggestions(result.suggested_slots)
            reply = f"That slot is unavailable: {result.reason}."
            if suggestions:
                reply += f" Available alternatives: {suggestions}."
            reply += " Please send another date or time."
            return ChatResult(reply, "unavailable", ("check_availability",))

        self._save(conversation_id, service, appointment_date, appointment_time, True)
        return ChatResult(
            f"{service.title()} is available on {appointment_date} at "
            f"{appointment_time}. Would you like me to confirm this booking?",
            "awaiting_confirmation",
            ("check_availability",),
        )

    def _confirm(
        self,
        conversation_id: str,
        service: str | None,
        appointment_date: str | None,
        appointment_time: str | None,
    ) -> ChatResult:
        if not service or not appointment_date or not appointment_time:
            self._save(conversation_id, None, None, None, False)
            return ChatResult(
                "I lost the pending booking details. Please start the request again.",
                "state_error",
            )

        result = self.availability_checker(service, appointment_date, appointment_time)
        if not result.available:
            self._save(
                conversation_id, service, appointment_date, appointment_time, False
            )
            suggestions = self._format_suggestions(result.suggested_slots)
            reply = f"That slot is no longer available: {result.reason}."
            if suggestions:
                reply += f" Available alternatives: {suggestions}."
            return ChatResult(
                reply + " Please send another date or time.",
                "unavailable",
                ("check_availability",),
            )

        try:
            booking_id = self.store.create_booking(
                conversation_id, service, appointment_date, appointment_time
            )
        except sqlite3.IntegrityError:
            self._save(
                conversation_id, service, appointment_date, appointment_time, False
            )
            return ChatResult(
                "That slot was just booked by someone else. Please choose another "
                "date or time.",
                "unavailable",
                ("create_booking_conflict",),
            )

        self._save(conversation_id, None, None, None, False)
        return ChatResult(
            f"Booking confirmed: {service} on {appointment_date} at "
            f"{appointment_time}. Your booking number is {booking_id}.",
            "booked",
            ("check_availability", "create_booking"),
        )

    def _save(
        self,
        conversation_id: str,
        service: str | None,
        appointment_date: str | None,
        appointment_time: str | None,
        pending_confirmation: bool,
    ) -> None:
        self.store.save_conversation(
            conversation_id,
            service,
            appointment_date,
            appointment_time,
            pending_confirmation,
        )

    @staticmethod
    def _ask_for_slot(slot: str, message: str) -> ChatResult:
        if slot == "service":
            return ChatResult(
                "Which service would you like? I can book a consultation, "
                "check-up, or haircut.",
                "collecting_slots",
            )
        if slot == "date":
            service = _extract_service(message)
            if service:
                return ChatResult(
                    f"Sure, I can help with a {service}. What date would you like? "
                    "Please use YYYY-MM-DD.",
                    "collecting_slots",
                )
            return ChatResult(
                "What date would you like? Please use YYYY-MM-DD.",
                "collecting_slots",
            )
        return ChatResult(
            "What time would you prefer? Use a time such as 10:00 or 2:30 PM.",
            "collecting_slots",
        )

    @staticmethod
    def _asks_about_existing_booking(message: str) -> bool:
        normalized = message.lower()
        return bool(
            re.search(
                r"\b(what|which|show|tell me|check)\b.*\b(book|booked|booking)\b",
                normalized,
            )
            or re.search(r"\bmy (appointment|booking)\b", normalized)
        )

    @staticmethod
    def _format_suggestions(slots: tuple[tuple[str, str], ...]) -> str:
        return ", ".join(f"{day} at {slot}" for day, slot in slots)
