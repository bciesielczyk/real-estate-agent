"""SQLite storage. The file lives in data/, which Git ignores."""
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import BriefForm, Fact, Fit, ListingDraft, Turn

TRANSCRIPT_DAYS = 30  # Q18

SCHEMA = """
CREATE TABLE IF NOT EXISTS briefs (
    id          INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    form        TEXT NOT NULL,
    confirmed   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS listings (
    id            INTEGER PRIMARY KEY,
    source        TEXT NOT NULL,
    url           TEXT UNIQUE,
    title         TEXT NOT NULL,
    property_type TEXT,
    price_pln     INTEGER,
    area_m2       REAL,
    rooms         INTEGER,
    location      TEXT,
    description   TEXT NOT NULL,
    advertiser    TEXT,
    phone         TEXT,
    published_on  TEXT,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fits (
    brief_id   INTEGER NOT NULL REFERENCES briefs(id),
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    fit        INTEGER NOT NULL,
    reason     TEXT NOT NULL,
    questions  TEXT NOT NULL,
    PRIMARY KEY (brief_id, listing_id)
);
CREATE TABLE IF NOT EXISTS calls (
    id              INTEGER PRIMARY KEY,
    listing_id      INTEGER NOT NULL REFERENCES listings(id),
    callee          TEXT NOT NULL,
    phone           TEXT NOT NULL,
    questions       TEXT NOT NULL,
    status          TEXT NOT NULL,
    conversation_id TEXT,
    transcript      TEXT,
    error           TEXT,
    opted_out       INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    ended_at        TEXT
);
CREATE TABLE IF NOT EXISTS facts (
    call_id        INTEGER NOT NULL REFERENCES calls(id),
    question       TEXT NOT NULL,
    status         TEXT NOT NULL,
    answer         TEXT,
    quote          TEXT,
    quote_verified INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS blocklist (
    phone      TEXT PRIMARY KEY,
    callee     TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as db:
            db.executescript(SCHEMA)
            # A crash between "approved" and "conversation started" leaves the outcome unknown.
            db.execute("UPDATE calls SET status = 'failed', ended_at = ?, error = ? WHERE status = 'dialing'", (
                now(), "Aplikacja została przerwana podczas łączenia. Sprawdź w ElevenLabs, czy telefon wyszedł."))
        self.purge_transcripts()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute(sql, args)]

    def _row(self, sql: str, args: tuple = ()) -> dict | None:
        rows = self._rows(sql, args)
        return rows[0] if rows else None

    # Briefs

    def add_brief(self, description: str, form: BriefForm) -> int:
        with self.connect() as db:
            return db.execute("INSERT INTO briefs (description, form, created_at) VALUES (?, ?, ?)",
                              (description, form.model_dump_json(), now())).lastrowid

    def brief(self, brief_id: int | None = None) -> dict | None:
        """One Brief, or the newest when no id is given."""
        row = (self._row("SELECT * FROM briefs WHERE id = ?", (brief_id,)) if brief_id is not None
               else self._row("SELECT * FROM briefs ORDER BY id DESC LIMIT 1"))
        return row and {**row, "form": json.loads(row["form"]), "confirmed": bool(row["confirmed"])}

    def update_brief(self, brief_id: int, form: BriefForm) -> None:
        """An edited Brief needs a new confirmation and makes earlier judgements void."""
        with self.connect() as db:
            db.execute("UPDATE briefs SET form = ?, confirmed = 0 WHERE id = ?", (form.model_dump_json(), brief_id))
            db.execute("DELETE FROM fits WHERE brief_id = ?", (brief_id,))

    def confirm_brief(self, brief_id: int) -> None:
        with self.connect() as db:
            db.execute("UPDATE briefs SET confirmed = 1 WHERE id = ?", (brief_id,))

    # Listings

    def save_listings(self, source: str, drafts: list[ListingDraft]) -> int:
        """Insert or refresh by address. A changed price or description voids old judgements."""
        added = 0
        with self.connect() as db:
            for draft in drafts:
                values = {**draft.model_dump(), "source": source, "now": now()}
                old = db.execute("SELECT * FROM listings WHERE url = :url OR (:url IS NULL AND url IS NULL "
                                 "AND title = :title AND price_pln IS :price_pln)", values).fetchone()
                if old is None:
                    db.execute(
                        "INSERT INTO listings (source, url, title, property_type, price_pln, area_m2, rooms, location,"
                        " description, advertiser, phone, published_on, first_seen, last_seen) VALUES (:source, :url,"
                        " :title, :property_type, :price_pln, :area_m2, :rooms, :location, :description, :advertiser,"
                        " :phone, :published_on, :now, :now)", values)
                    added += 1
                    continue
                db.execute(
                    "UPDATE listings SET title = :title, property_type = COALESCE(:property_type, property_type),"
                    " price_pln = COALESCE(:price_pln, price_pln), area_m2 = COALESCE(:area_m2, area_m2),"
                    " rooms = COALESCE(:rooms, rooms), location = COALESCE(:location, location),"
                    " description = :description, advertiser = COALESCE(:advertiser, advertiser),"
                    " phone = COALESCE(:phone, phone), published_on = COALESCE(:published_on, published_on),"
                    " last_seen = :now WHERE id = :id", {**values, "id": old["id"]})
                if draft.price_pln not in (None, old["price_pln"]) or draft.description != old["description"]:
                    db.execute("DELETE FROM fits WHERE listing_id = ?", (old["id"],))
        return added

    def listing(self, listing_id: int) -> dict | None:
        return self._row("SELECT * FROM listings WHERE id = ?", (listing_id,))

    def listings(self) -> list[dict]:
        return self._rows("SELECT * FROM listings ORDER BY id DESC")

    def save_fits(self, brief_id: int, fits: list[Fit]) -> None:
        with self.connect() as db:
            db.executemany("INSERT OR REPLACE INTO fits VALUES (?, ?, ?, ?, ?)", [
                (brief_id, f.listing_id, max(0, min(f.fit, 10)), f.reason,
                 json.dumps(f.questions, ensure_ascii=False)) for f in fits])

    def fits(self, brief_id: int) -> dict[int, dict]:
        rows = self._rows("SELECT * FROM fits WHERE brief_id = ?", (brief_id,))
        return {row["listing_id"]: {**row, "questions": json.loads(row["questions"])} for row in rows}

    # Calls

    def add_call(self, listing_id: int, callee: str, phone: str, questions: list[str]) -> int:
        with self.connect() as db:
            return db.execute(
                "INSERT INTO calls (listing_id, callee, phone, questions, status, created_at)"
                " VALUES (?, ?, ?, ?, 'pending_approval', ?)",
                (listing_id, callee, phone, json.dumps(questions, ensure_ascii=False), now())).lastrowid

    def call(self, call_id: int) -> dict | None:
        return next(iter(self._calls("WHERE id = ?", (call_id,))), None)

    def calls(self) -> list[dict]:
        self.purge_transcripts()
        return self._calls("ORDER BY id DESC")

    def _calls(self, clause: str, args: tuple = ()) -> list[dict]:
        rows = self._rows(f"SELECT * FROM calls {clause}", args)
        for row in rows:
            row["questions"] = json.loads(row["questions"])
            row["transcript"] = json.loads(row["transcript"]) if row["transcript"] else None
            row["opted_out"] = bool(row["opted_out"])
            row["facts"] = [{**fact, "quote_verified": bool(fact["quote_verified"])} for fact in self._rows(
                "SELECT question, status, answer, quote, quote_verified FROM facts WHERE call_id = ? ORDER BY rowid",
                (row["id"],))]
        return rows

    def move_call(self, call_id: int, before: str, after: str) -> bool:
        """Change status only from the expected one, so a double click cannot dial twice."""
        with self.connect() as db:
            return db.execute("UPDATE calls SET status = ? WHERE id = ? AND status = ?",
                              (after, call_id, before)).rowcount == 1

    def set_questions(self, call_id: int, questions: list[str]) -> bool:
        with self.connect() as db:
            return db.execute("UPDATE calls SET questions = ? WHERE id = ? AND status = 'pending_approval'",
                              (json.dumps(questions, ensure_ascii=False), call_id)).rowcount == 1

    def call_started(self, call_id: int, conversation_id: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE calls SET status = 'in_progress', conversation_id = ? WHERE id = ?",
                       (conversation_id, call_id))

    def call_error(self, call_id: int, message: str | None) -> None:
        with self.connect() as db:
            db.execute("UPDATE calls SET error = ? WHERE id = ?", (message, call_id))

    def call_ended(self, call_id: int, status: str, transcript: list[Turn], error: str | None = None) -> None:
        text = json.dumps([turn.model_dump() for turn in transcript], ensure_ascii=False) if transcript else None
        with self.connect() as db:
            db.execute("UPDATE calls SET status = ?, transcript = ?, error = ?, ended_at = ? WHERE id = ?",
                       (status, text, error, now(), call_id))

    def save_facts(self, call_id: int, facts: list[tuple[Fact, bool]]) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM facts WHERE call_id = ?", (call_id,))
            db.executemany("INSERT INTO facts VALUES (?, ?, ?, ?, ?, ?)", [
                (call_id, f.question, f.status, f.answer, f.quote, verified) for f, verified in facts])
            db.execute("UPDATE calls SET status = 'done', error = NULL WHERE id = ?", (call_id,))

    def purge_transcripts(self) -> None:
        """Facts and quotes stay; the full conversation goes after 30 days."""
        limit = (datetime.now(timezone.utc) - timedelta(days=TRANSCRIPT_DAYS)).isoformat(timespec="seconds")
        with self.connect() as db:
            db.execute("UPDATE calls SET transcript = NULL WHERE transcript IS NOT NULL AND ended_at < ?", (limit,))

    # Block list

    def block(self, phone: str, callee: str, call_id: int | None = None) -> None:
        with self.connect() as db:
            # An Advertiser's objection outranks an earlier family entry, never the reverse.
            db.execute("INSERT INTO blocklist VALUES (?, ?, ?) ON CONFLICT (phone) DO UPDATE SET callee ="
                       " CASE WHEN excluded.callee = 'advertiser' THEN 'advertiser' ELSE callee END",
                       (phone, callee, now()))
            if call_id is not None:
                db.execute("UPDATE calls SET opted_out = 1 WHERE id = ?", (call_id,))

    def is_blocked(self, phone: str) -> bool:
        return self._row("SELECT 1 FROM blocklist WHERE phone = ?", (phone,)) is not None

    def blocklist(self) -> list[dict]:
        return self._rows("SELECT * FROM blocklist ORDER BY created_at DESC")

    def unblock_family(self, phone: str) -> bool:
        with self.connect() as db:
            return db.execute("DELETE FROM blocklist WHERE phone = ? AND callee = 'family'", (phone,)).rowcount == 1
