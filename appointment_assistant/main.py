import os
from functools import partial
from pathlib import Path

from fastapi import FastAPI

from appointment_assistant.api import create_app
from appointment_assistant.assistant import AppointmentAssistant
from appointment_assistant.store import BookingStore
from appointment_assistant.tools import check_availability


def create_application(database_path: str | Path | None = None) -> FastAPI:
    path = database_path or os.environ.get(
        "APPOINTMENT_DB_PATH", "data/appointments.sqlite3"
    )
    store = BookingStore(path)
    assistant = AppointmentAssistant(
        store, partial(check_availability, store)
    )
    return create_app(assistant)
