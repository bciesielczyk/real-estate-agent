"""What the program remembers between runs: offers it has seen and calls it has made."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from househunt.listings import Listing


class Outcome(StrEnum):
    PENDING = "pending"  # dialled, result not known yet
    TALKED = "talked"
    HUNG_UP = "hung_up"  # picked up, but said nothing
    NOT_REACHED = "not_reached"  # no answer, busy or voicemail
    UNKNOWN = "unknown"  # the call may have happened, but we never got its result
    NOT_PLACED = "not_placed"  # refused before anybody's phone rang


@dataclass(frozen=True)
class Call:
    id: int
    listing_id: str
    phone: str
    started_at: datetime
    conversation_id: str | None
    outcome: Outcome
    note: str
    transcript: str
    do_not_call: bool


@dataclass(frozen=True)
class Sighting:
    first_seen: datetime
    previous_price: int | None


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Autocommit: a call must be on disk before the phone rings, even if we crash right after.
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                price INTEGER,
                previous_price INTEGER,
                first_seen TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS calls (
                id INTEGER PRIMARY KEY,
                listing_id TEXT NOT NULL,
                phone TEXT NOT NULL,
                started_at TEXT NOT NULL,
                conversation_id TEXT,
                outcome TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                transcript TEXT NOT NULL DEFAULT '',
                do_not_call INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS calls_by_phone ON calls (phone);
            CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """
        )

    def save_listing(self, listing: Listing, now: datetime) -> Sighting:
        """Remember an offer and tell when it was first seen and what it cost before."""
        row = self._db.execute(
            """
            INSERT INTO listings (id, data, price, first_seen) VALUES (:id, :data, :price, :now)
            ON CONFLICT (id) DO UPDATE SET
                data = excluded.data,
                previous_price = CASE WHEN price IS NOT excluded.price THEN price ELSE previous_price END,
                price = excluded.price
            RETURNING first_seen, previous_price
            """,
            {
                "id": listing.id,
                "data": listing.model_dump_json(),
                "price": listing.price,
                "now": _to_text(now),
            },
        ).fetchone()
        return Sighting(datetime.fromisoformat(row["first_seen"]), row["previous_price"])

    def listing(self, listing_id: str) -> Listing | None:
        row = self._db.execute("SELECT data FROM listings WHERE id = ?", (listing_id,)).fetchone()
        return Listing.model_validate_json(row["data"]) if row else None

    def add_call(self, listing_id: str, phone: str, now: datetime) -> int:
        cursor = self._db.execute(
            "INSERT INTO calls (listing_id, phone, started_at, outcome) VALUES (?, ?, ?, ?)",
            (listing_id, phone, _to_text(now), Outcome.PENDING),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def set_conversation(self, call_id: int, conversation_id: str) -> None:
        self._db.execute("UPDATE calls SET conversation_id = ? WHERE id = ?", (conversation_id, call_id))

    def finish_call(
        self,
        call_id: int,
        outcome: Outcome,
        *,
        note: str = "",
        transcript: str = "",
        do_not_call: bool = False,
    ) -> None:
        self._db.execute(
            "UPDATE calls SET outcome = ?, note = ?, transcript = ?, do_not_call = ? WHERE id = ?",
            (outcome, note, transcript, do_not_call, call_id),
        )

    def calls_to(self, phone: str) -> list[Call]:
        return self._calls("phone = ?", phone)

    def calls_about(self, listing_id: str) -> list[Call]:
        return self._calls("listing_id = ?", listing_id)

    def calls_since(self, moment: datetime) -> list[Call]:
        return self._calls("started_at >= ?", _to_text(moment))

    def pending_calls(self) -> list[Call]:
        return self._calls("outcome = ?", Outcome.PENDING)

    def get(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set(self, key: str, value: str) -> None:
        self._db.execute("INSERT OR REPLACE INTO state (key, value) VALUES (?, ?)", (key, value))

    def _calls(self, condition: str, value: Any) -> list[Call]:
        rows = self._db.execute(f"SELECT * FROM calls WHERE {condition} ORDER BY started_at, id", (value,))
        return [
            Call(
                id=row["id"],
                listing_id=row["listing_id"],
                phone=row["phone"],
                started_at=datetime.fromisoformat(row["started_at"]),
                conversation_id=row["conversation_id"],
                outcome=Outcome(row["outcome"]),
                note=row["note"],
                transcript=row["transcript"],
                do_not_call=bool(row["do_not_call"]),
            )
            for row in rows
        ]


def _to_text(moment: datetime) -> str:
    """UTC with a fixed width, so that text order is time order."""
    return moment.astimezone(UTC).isoformat(timespec="seconds")
