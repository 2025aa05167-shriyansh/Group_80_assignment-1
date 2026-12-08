from contextlib import closing
from pathlib import Path
import sqlite3
from typing import Any


class BookingStore:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS conversations (
                        conversation_id TEXT PRIMARY KEY,
                        service TEXT,
                        appointment_date TEXT,
                        appointment_time TEXT,
                        pending_confirmation INTEGER NOT NULL DEFAULT 0
                            CHECK (pending_confirmation IN (0, 1)),
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS bookings (
                        booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        conversation_id TEXT NOT NULL,
                        service TEXT NOT NULL,
                        appointment_date TEXT NOT NULL,
                        appointment_time TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE (appointment_date, appointment_time)
                    );
                    """
                )

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT conversation_id, service, appointment_date, appointment_time,
                       pending_confirmation, updated_at
                FROM conversations
                WHERE conversation_id = ?
                """,
                (conversation_id,),
            ).fetchone()
        if row is None:
            return None
        conversation = dict(row)
        conversation["pending_confirmation"] = bool(
            conversation["pending_confirmation"]
        )
        return conversation

    def save_conversation(
        self,
        conversation_id: str,
        service: str | None,
        appointment_date: str | None,
        appointment_time: str | None,
        pending_confirmation: bool,
    ) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO conversations (
                        conversation_id, service, appointment_date, appointment_time,
                        pending_confirmation, updated_at
                    ) VALUES (?, ?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(conversation_id) DO UPDATE SET
                        service = excluded.service,
                        appointment_date = excluded.appointment_date,
                        appointment_time = excluded.appointment_time,
                        pending_confirmation = excluded.pending_confirmation,
                        updated_at = excluded.updated_at
                    """,
                    (
                        conversation_id,
                        service,
                        appointment_date,
                        appointment_time,
                        int(pending_confirmation),
                    ),
                )

    def has_booking_at(self, appointment_date: str, appointment_time: str) -> bool:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM bookings
                WHERE appointment_date = ? AND appointment_time = ?
                """,
                (appointment_date, appointment_time),
            ).fetchone()
        return row is not None

    def create_booking(
        self,
        conversation_id: str,
        service: str,
        appointment_date: str,
        appointment_time: str,
    ) -> int:
        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute(
                    """
                    INSERT INTO bookings (
                        conversation_id, service, appointment_date, appointment_time,
                        created_at
                    ) VALUES (?, ?, ?, ?, datetime('now'))
                    """,
                    (conversation_id, service, appointment_date, appointment_time),
                )
                return int(cursor.lastrowid)

    def get_latest_booking(self, conversation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT booking_id, conversation_id, service, appointment_date,
                       appointment_time, created_at
                FROM bookings
                WHERE conversation_id = ?
                ORDER BY booking_id DESC
                LIMIT 1
                """,
                (conversation_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_bookings(self, conversation_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT booking_id, conversation_id, service, appointment_date,
                       appointment_time, created_at
                FROM bookings
                WHERE conversation_id = ?
                ORDER BY booking_id ASC
                """,
                (conversation_id,),
            ).fetchall()
        return [dict(row) for row in rows]
