"""SQLite is the authority for call targets, one-shot approvals and opt-outs."""

import json
import sqlite3
from contextlib import closing, contextmanager
from uuid import uuid4

from fastapi import HTTPException

from .config import Settings
from .models import Approval, Brief

SCHEMA = """
CREATE TABLE IF NOT EXISTS searches (
    source TEXT PRIMARY KEY, brief TEXT NOT NULL, listings TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS calls (
    id TEXT PRIMARY KEY, listing_id TEXT NOT NULL, source_id TEXT NOT NULL,
    title TEXT NOT NULL, url TEXT, mode TEXT NOT NULL, destination TEXT NOT NULL,
    questions TEXT NOT NULL, state TEXT NOT NULL, conversation_id TEXT UNIQUE,
    facts TEXT NOT NULL DEFAULT '[]', created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(listing_id,mode)
);
CREATE TABLE IF NOT EXISTS blocked (number TEXT PRIMARY KEY);
"""


class Store:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.data.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = settings.data / "search.sqlite3"
        self.path.touch(mode=0o600, exist_ok=True)
        with self.db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def db(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=8)) as db:
            db.row_factory = sqlite3.Row
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db

    def save(self, brief: Brief, listings):
        with self.db(write=True) as db:
            db.execute(
                "INSERT OR REPLACE INTO searches VALUES (?,?,?, CURRENT_TIMESTAMP)",
                (self.settings.search, brief.model_dump_json(), json.dumps(listings)),
            )

    def latest(self, db):
        row = db.execute(
            "SELECT * FROM searches WHERE source=?", (self.settings.search,)
        ).fetchone()
        if not row:
            return {"brief": None, "listings": [], "created_at": None}
        return {
            "brief": json.loads(row["brief"]),
            "listings": json.loads(row["listings"]),
            "created_at": row["created_at"],
        }

    def preview(self, db, listing):
        target = self.settings.destination(listing["phone"])
        reason = None
        if not target:
            reason = "Brak dostępnego polskiego numeru."
        elif db.execute("SELECT 1 FROM blocked WHERE number=?", (target,)).fetchone():
            reason = "Numer na liście blokad."
        elif db.execute(
            "SELECT 1 FROM calls WHERE listing_id=? AND mode=?",
            (listing["id"], self.settings.calls),
        ).fetchone():
            reason = "Połączenie zapisane w rozmowach."
        elif (
            self.settings.calls != "simulate"
            and db.execute(
                """SELECT 1 FROM calls WHERE destination=? AND
               (state IN ('starting','pending','unknown') OR (mode='pilot' AND source_id=?))""",
                (target, listing["source_id"]),
            ).fetchone()
        ):
            reason = "Ten kontakt już obsłużono lub trwa poprzednia rozmowa."
        return {"destination": target, "disabled": reason}

    def state(self):
        with self.db() as db:
            data = self.latest(db)
            for item in data["listings"]:
                item.update(self.preview(db, item))
                item["has_phone"] = bool(item["phone"])
                del item["phone"]
            history = db.execute("""SELECT id,title,url,mode,destination,questions,state,facts,
                                    created_at FROM calls ORDER BY rowid DESC""")
            data["calls"] = [
                {
                    **dict(row),
                    "questions": json.loads(row["questions"]),
                    "facts": json.loads(row["facts"]),
                }
                for row in history
            ]
        return {
            **data,
            "search_mode": self.settings.search,
            "call_mode": self.settings.calls,
            "caller": self.settings.caller,
            "limit": self.settings.limit,
        }

    def check(self, db, key, approval: Approval):
        item = next((x for x in self.latest(db)["listings"] if x["id"] == key), None)
        if not item:
            raise HTTPException(404, "Ogłoszenie wygasło. Wróć do najnowszych wyników.")
        preview = self.preview(db, item)
        if preview["disabled"]:
            raise HTTPException(409, preview["disabled"])
        if (
            not approval.approved
            or approval.mode != self.settings.calls
            or approval.caller != self.settings.caller
            or approval.destination != preview["destination"]
            or (approval.mode != "simulate" and not approval.contact_confirmed)
        ):
            raise HTTPException(409, "Zatwierdź tryb, odbiorcę i warunki kontaktu dla tej rozmowy.")
        return item, preview["destination"]

    def reserve(self, key, approval):
        """Recheck in a serialized transaction. Commit before the irreversible network request."""
        call_id = uuid4().hex
        with self.db(write=True) as db:
            item, target = self.check(db, key, approval)
            db.execute(
                """INSERT INTO calls
                          (id,listing_id,source_id,title,url,mode,destination,questions,state)
                          VALUES (?,?,?,?,?,?,?,?,'starting')""",
                (
                    call_id,
                    key,
                    item["source_id"],
                    item["title"],
                    item["url"],
                    self.settings.calls,
                    target,
                    json.dumps(item["questions"]),
                ),
            )
        return call_id, item, target

    def call(self, key):
        with self.db() as db:
            row = db.execute("SELECT * FROM calls WHERE id=?", (key,)).fetchone()
            if not row:
                raise HTTPException(404, "Nie znaleziono rozmowy.")
            return dict(row)

    def update(self, key, state, report=None, conversation=None):
        with self.db(write=True) as db:
            if state == "blocked":
                db.execute(
                    "INSERT OR IGNORE INTO blocked SELECT destination FROM calls WHERE id=?", (key,)
                )
                db.execute("UPDATE calls SET state='blocked' WHERE id=?", (key,))
                return
            facts = [fact.model_dump() for fact in report.facts] if report else []
            db.execute(
                """UPDATE calls SET state=?, facts=?, conversation_id=coalesce(?,conversation_id)
                       WHERE id=? AND state != 'blocked'""",
                (state, json.dumps(facts), conversation, key),
            )
