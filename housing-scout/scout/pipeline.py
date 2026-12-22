"""One current ranking, retained call outcomes, and durable at-most-once dialing."""

import hashlib
import json
import os
import sqlite3
import time
from dataclasses import asdict
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from . import api, voice
from .market import ScoutError, phone, shortlist

ZONE = ZoneInfo("Europe/Warsaw")


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS ranking (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), batch TEXT, criteria TEXT,
            fetched REAL, items TEXT
        );
        CREATE TABLE IF NOT EXISTS calls (
            id TEXT PRIMARY KEY, destination TEXT NOT NULL UNIQUE,
            started REAL NOT NULL, day TEXT NOT NULL, item TEXT NOT NULL,
            agent TEXT NOT NULL, conversation TEXT UNIQUE,
            status TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '{}'
        );
    """)
    return db


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def criteria(profile):
    fields = asdict(profile)
    del fields["calls"]
    return digest(json.dumps(fields, sort_keys=True))


def save(db, profile, items, fetched):
    batch = uuid4().hex
    with db:
        db.execute("INSERT OR REPLACE INTO ranking VALUES (1, ?, ?, ?, ?)",
                   (batch, criteria(profile), fetched, json.dumps(items, ensure_ascii=False)))
    return batch


def search(db, profile):
    api.required("ANTHROPIC_API_KEY")
    fetched = time.time()
    _, previous = current(db)
    cache = {item["review_key"]: item for item in previous if "review_key" in item}
    rows = api.fetch(profile)
    items = []
    for flat, comp in shortlist(rows, profile):
        # Reuse an unchanged evaluation from the previous ranking. Re-read the
        # contact from the new API response even when the evaluation is cached.
        key = digest(json.dumps([criteria(profile), flat.facts(), flat.details, flat.description, comp,
                                 api.INSTRUCTIONS, api.QUESTIONS, os.getenv("ANTHROPIC_MODEL")],
                                sort_keys=True))
        if key in cache:
            items.append({**cache[key], "contact": flat.contact})
        else:
            assessment = api.review(profile, flat, comp)
            items.append({**flat.facts(), "comparison": comp, **assessment,
                          "review_key": key, "contact": flat.contact})
    items.sort(key=lambda i: (not i["recommend"], -i["score"], i["unit_price"]))
    return save(db, profile, items, fetched)


def current(db):
    row = db.execute("SELECT * FROM ranking").fetchone()
    return (row, json.loads(row["items"])) if row else (None, [])


def history(db):
    return db.execute("SELECT * FROM calls ORDER BY started DESC").fetchall()


def contacted(db, item):
    return db.execute("SELECT 1 FROM calls WHERE id=? OR destination=?",
                      (item["id"], digest(item["contact"] or ""))).fetchone() is not None


def eligible(db, profile, item):
    if not item["contact"]:
        return "Brak dostępnego numeru do rozmowy."
    if not item["recommend"] or item["score"] < profile.calls.min_score:
        return "Oferta nie spełnia progu lub Claude odradza kontakt."
    if contacted(db, item):
        return "Tę ofertę lub numer już obsłużono."
    if not profile.calls.enabled:
        return "Połączenia są wyłączone w profilu."
    if (profile.calls.scope != "authorized_search"
            and item["contact"] not in {phone(p) for p in profile.calls.authorized_numbers}):
        return "Brak numeru na liście authorized_numbers."
    return None


def select(db, profile, batch, listing_id):
    row, items = current(db)
    if not row or row["batch"] != batch or row["criteria"] != criteria(profile):
        raise ScoutError("Zmieniono ranking lub profil. Ponów wyszukiwanie.")
    for item in items:
        if listing_id is not None and item["id"] != listing_id:
            continue
        reason = eligible(db, profile, item)
        if not reason:
            return item
        if listing_id is not None:
            raise ScoutError(reason)
    if listing_id is not None:
        raise ScoutError("Brak oferty w aktualnym rankingu.")
    return None


def place_call(db, profile, batch, listing_id=None):
    if not profile.calls.enabled:
        raise ScoutError("Połączenia są wyłączone w profilu.")
    item = select(db, profile, batch, listing_id)
    if item is None:
        return None
    agent_id, number_id = voice.check_setup()

    # Re-check everything under a write lock, then commit the reservation
    # BEFORE calling the provider. A timeout does not imply a failed call.
    with db:
        db.execute("BEGIN IMMEDIATE")
        item = select(db, profile, batch, item["id"])
        now = time.time()
        local = datetime.fromtimestamp(now, ZONE)
        if not 9 <= local.hour < 19:
            raise ScoutError("Telefon tylko w godz. 09–19 czasu polskiego.")
        if not 0 <= now - current(db)[0]["fetched"] <= 3600:
            raise ScoutError("Ranking ma ponad godzinę lub nieprawidłową datę. Wyszukaj ponownie.")
        day = local.date().isoformat()
        count = db.execute("SELECT COUNT(*) FROM calls WHERE day=?", (day,)).fetchone()[0]
        if count >= profile.calls.daily_limit:
            raise ScoutError("Osiągnięto dzienny limit połączeń.")
        snapshot = {k: v for k, v in item.items() if k != "contact"}
        db.execute("""INSERT INTO calls(id,destination,started,day,item,agent,status)
                      VALUES (?,?,?,?,?,?,'uncertain')""",
                   (item["id"], digest(item["contact"]), now, day, json.dumps(snapshot), agent_id))
    try:
        conversation = voice.dial(item, profile.calls.caller, agent_id, number_id)
    except ScoutError as exc:
        raise ScoutError(f"{exc} Próba zablokowana przed ponowieniem. Sprawdź historię ElevenLabs.") from None
    with db:
        db.execute("UPDATE calls SET status='pending', conversation=? WHERE id=?",
                   (conversation, item["id"]))
    return item["id"]


def sync(db):
    errors = []
    for row in db.execute("SELECT * FROM calls WHERE status='pending'").fetchall():
        try:
            status, details = voice.findings(row["conversation"], row["agent"])
        except ScoutError as exc:
            errors.append(f'#{row["id"]} — {exc}')
            continue
        with db:
            db.execute("UPDATE calls SET status=?, notes=? WHERE id=? AND status='pending'",
                       (status, json.dumps(details), row["id"]))
    return errors
