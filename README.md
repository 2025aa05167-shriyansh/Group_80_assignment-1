# Group 80 Appointment Booking Assistant

A rule-based conversational application for booking one of three synthetic services: consultation, check-up, or haircut. It collects a service, date, and time across chat turns, checks a fixed weekday schedule, asks for explicit confirmation, and stores confirmed bookings in SQLite. This is a Phase I demonstration, not a connection to a real clinic or provider calendar.

## Architecture

The application separates the HTTP boundary, dialogue decisions, availability rules, and persistence:

1. `appointment_assistant.api` validates requests and exposes `GET /health` and `POST /chat`.
2. `appointment_assistant.assistant.AppointmentAssistant` reads the conversation state, extracts supported details, asks for missing slots, and decides whether to check, offer, confirm, decline, reset, or recall.
3. `appointment_assistant.tools.check_availability` applies the synthetic schedule and returns availability, a reason, and up to three later alternatives.
4. `appointment_assistant.store.BookingStore` persists conversation slots and booking records in SQLite.
5. `appointment_assistant.main.create_application` wires the API, assistant, availability tool, and store together.

The API is synchronous. The assistant uses explicit rules and response templates; no LLM, external model endpoint, hosted bot, API key, or separate database server is required.

## Prerequisites and dependencies

- Python 3.12 or newer.
- Windows PowerShell commands are shown below; the Python application itself uses FastAPI and SQLite.
- Package ranges are listed in [`requirements.txt`](requirements.txt): FastAPI `>=0.115,<0.120`, httpx `>=0.27,<0.29`, Pydantic `>=2.9,<3`, and Uvicorn `>=0.30,<1`.
- No model or external API credentials are required. No confidential or real appointment data is needed.

The safe [`.env.example`](.env.example) contains only an example local SQLite path and no secrets. The current application does not automatically load `.env` files; set `APPOINTMENT_DB_PATH` in the shell that starts the application. A real `.env` file is ignored by Git. Do not put credentials in `.env.example` or commit them.

## Setup and installation

Run these commands from the repository root. They create an isolated virtual environment, install the declared dependencies, and run the complete test suite:

```powershell
py --version
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests cover API validation and the integrated factory flow, dialogue state and confirmation, SQLite persistence and uniqueness, and availability rules and alternatives.

## Run the application

Use a dedicated local database for a clean, reproducible demonstration. Run the following in one PowerShell window from the repository root:

```powershell
New-Item -ItemType Directory -Force data | Out-Null
$env:APPOINTMENT_DB_PATH = 'data\demo-appointments.sqlite3'
.\.venv\Scripts\python.exe -m uvicorn appointment_assistant.main:create_application --factory --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs), call `GET /health`, and use `POST /chat`. The health response is:

```json
{"status":"ok"}
```

The chat request has a conversation ID and a message. Reuse the same ID across turns:

```json
{
  "conversation_id": "demo-1",
  "message": "Book a consultation on 2027-01-05 at 10:00"
}
```

If that example date is no longer in the future, replace it with a future weekday in `YYYY-MM-DD` format. On a clean database, the first response has status `awaiting_confirmation`, an `actions` entry of `check_availability`, and a reply offering the slot. Send this second request with the same conversation ID:

Example first response:

```json
{
  "conversation_id": "demo-1",
  "reply": "Consultation is available on 2027-01-05 at 10:00. Would you like me to confirm this booking?",
  "status": "awaiting_confirmation",
  "actions": ["check_availability"]
}
```

```json
{
  "conversation_id": "demo-1",
  "message": "yes"
}
```

On a fresh demo database, the confirmation response is:

```json
{
  "conversation_id": "demo-1",
  "reply": "Booking confirmed: consultation on 2027-01-05 at 10:00. Your booking number is 1.",
  "status": "booked",
  "actions": ["check_availability", "create_booking"]
}
```

Then send a recall request using the same ID:

```json
{
  "conversation_id": "demo-1",
  "message": "What did I book?"
}
```

It returns status `booking_recalled` and reads the saved booking. Booking numbers depend on the contents of the selected SQLite database; the example number `1` assumes a fresh database.

Request constraints: conversation IDs contain 1–64 letters, digits, dots, underscores, or hyphens; messages must be non-blank and at most 1,000 characters. Dates are ISO format; supported times are 24-hour or AM/PM. Invalid API request fields return HTTP 422.

## Safe test data and cleanup

Use only synthetic services, future test dates, and non-personal conversation IDs such as `demo-1`. The SQLite file selected above is local and ignored by Git (`data/*.sqlite3` and its sidecar files). Do not use real patient, provider, or customer data.

Stop the server with `Ctrl+C` before deleting the test database. If you want to remove only the demo file, run:

```powershell
Remove-Item -LiteralPath 'data\demo-appointments.sqlite3'
```

The default database path, if `APPOINTMENT_DB_PATH` is not set, is `data/appointments.sqlite3`.

## Team ownership and implementation commits

These are source and test responsibilities evidenced by the repository's non-merge commits. Each member should personally explain the listed code and run the related tests in the combined recording.

| Member | Technical responsibility and identifiable code | Tests | GitHub commit ID(s) |
|---|---|---|---|
| Shriyansh Dwivedi | API request/response models and routes in `api.py` (`ChatRequest`, `ChatResponse`, `create_app`); application wiring in `main.py` (`create_application`). | `tests/test_api.py` | [`e173eb0`](https://github.com/2025aa05167/Group_80_assignment-1/commit/e173eb09c0f82258fe3f1b887a507d667f86b36e), [`3574ae2`](https://github.com/2025aa05167/Group_80_assignment-1/commit/3574ae2beb83b835f4f997ffd67ee1e5f4ed0d3d) |
| Kamaraj S. | SQLite schema and persistence in `store.py` (`BookingStore`, conversation reads/writes, booking insertion and recall, unique date/time constraint). | `tests/test_store.py` | [`e8c0d66`](https://github.com/2025aa05167/Group_80_assignment-1/commit/e8c0d6685852e811596ccfab9647d04b9017b06b) |
| Prajapati Rutul | Synthetic schedule and alternatives in `tools.py` (`check_availability`, opening-slot checks, bounded suggestions). | `tests/test_tools.py` | [`2e21abf`](https://github.com/2025aa05167/Group_80_assignment-1/commit/2e21abf2c3f766e04229687557581fb43f1e1d73), [`1211487`](https://github.com/2025aa05167/Group_80_assignment-1/commit/1211487f970d7881b9a40bdc7d82e3d4523fbad6) |
| Ranjan Basak | Dialogue state and booking flow in `assistant.py` (`AppointmentAssistant.handle`, `_confirm`, slot extraction and confirmation/reset/recall rules). | `tests/test_assistant.py` | [`dbe9562`](https://github.com/2025aa05167/Group_80_assignment-1/commit/dbe956267b3e2ef1e09dba90a03c384791ba7662) |

## Limitations

- Availability is synthetic: Monday–Friday, 09:00 inclusive to 17:00 exclusive, with 30-minute start times. It does not consult a real calendar, provider, service duration, or timezone.
- Input understanding uses explicit patterns and a fixed service catalogue; relative dates such as “tomorrow”, unsupported services, and ambiguous requests are not general-purpose language understanding.
- SQLite is suitable for the local demonstration, not evidence of production-scale or multi-host reliability.
- “No” and “start over” clear a pending request; cancellation of a confirmed appointment is not implemented.
- Performance/load testing, real calendar integration, and production deployment are outside Phase I scope.
