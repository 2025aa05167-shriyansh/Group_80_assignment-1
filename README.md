# Group 80 Appointment Booking Assistant

A rule-based appointment assistant that collects a service, date, and time,
checks synthetic availability, and confirms bookings stored in SQLite. It
exposes a FastAPI chat API and retains conversation state between requests.

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m unittest discover -s tests -v
```

## Run the API

```powershell
py -m uvicorn appointment_assistant.main:create_application --factory --reload
```

Open `http://127.0.0.1:8000/docs` to try the API. Send `POST /chat` with a
stable conversation ID and a message:

```json
{
  "conversation_id": "demo-1",
  "message": "Book a consultation on 2027-01-05 at 10:00"
}
```

The assistant asks for missing details and only creates a booking after a
`yes` reply. Dates use `YYYY-MM-DD`; times accept 24-hour or AM/PM notation.
The synthetic calendar is Monday-Friday, 09:00-17:00, in 30-minute slots.
`GET /health` reports service health.

By default, SQLite data is stored in `data/appointments.sqlite3`. Set
`APPOINTMENT_DB_PATH` to choose another database file. Conversation IDs must
contain 1-64 letters, digits, dots, underscores, or hyphens; messages must be
non-blank and no longer than 1,000 characters.

Availability is synthetic and has no real-world timezone, staff, or
service-duration integration. The dialogue uses explicit rules and supports
consultation, check-up, and haircut bookings only.
