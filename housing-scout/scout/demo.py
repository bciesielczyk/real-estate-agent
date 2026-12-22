"""Offline examples, isolated from real phone numbers, state and clients."""

import json
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import pipeline, report
from .market import Profile, shortlist


def examples():
    return [
        {"id": 1000 + n, "url": f"https://www.otodom.pl/pl/oferta/fikcyjne-demo-{n}",
         "title": "Przykładowe mieszkanie z balkonem", "city": "Szczecin",
         "district": "Pogodno", "status": "active", "estate": "FLAT",
         "priceCurrency": "PLN", "transaction": "sale", "market": "secondary",
         "rooms": 3, "areaSquareMeters": 60, "price": price, "phone": None}
        for n, price in enumerate([534000, 570000, 612000, 624000, 680000])
    ]


def run(path):
    profile = Profile.read(Path(__file__).resolve().parents[1] / "profile.example.toml")
    items = []
    for flat, comp in shortlist(examples(), profile)[:3]:
        items.append({**flat.facts(), "comparison": comp, "contact": None,
                      "score": [91, 82, 71][len(items)], "recommend": len(items) < 2,
                      "reason": "Mieszkanie mieści się w budżecie i ma balkon.",
                      "risk": "Brak danych o stanie instalacji i kosztach utrzymania.",
                      "topics": ["fees", "repairs", "extras"]})
    now = time.time()
    with closing(pipeline.connect(":memory:")) as db:
        pipeline.save(db, profile, items, now)
        notes = {"availability": "Aktualne, dostępne od przyszłego miesiąca.",
                 "costs": "Czynsz 620 zł miesięcznie. Parking dodatkowo 30 000 zł.",
                 "details": "Instalację elektryczną wymieniono w 2020 r.",
                 "unknown": "Kiedy wymieniono piony wodne?"}
        db.execute("""INSERT INTO calls(id,destination,started,day,item,agent,status,notes)
                      VALUES (?,?,?,?,?,'demo','done',?)""",
                   (items[0]["id"], "demo", now, datetime.fromtimestamp(now, pipeline.ZONE).date().isoformat(),
                    json.dumps(items[0]), json.dumps(notes)))
        report.render(db, path, demo=True)
