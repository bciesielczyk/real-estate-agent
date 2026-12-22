from statistics import median
from uuid import uuid4

import httpx

from . import otodom
from .claude import Claude, scrub
from .config import Settings
from .models import QUESTIONS, Brief, Listing, Match


def sample(brief: Brief):
    """A fixed, visibly synthetic walkthrough. No real addresses, identifiers or destinations."""
    house = brief.kind == "house"
    for i, (district, detail, size, rooms, age, unit) in enumerate(
        [
            (
                "Zielone Wzgórze",
                "Ogród od zachodu i osobna kuchnia"
                if house
                else "Osobna kuchnia i taras od zachodu",
                82,
                4,
                2,
                9600,
            ),
            ("Parkowa", "Po remoncie, przy parku", 76, 3, 5, 10750),
            ("Nowe Ogrody", "Spokojna ulica, miejsce w garażu", 90, 4, 12, 10000),
            ("Nad Stawem", "Widok na wodę, do remontu", 80, 3, 35, 9300),
            ("Stare Miasto", "Dwa poziomy blisko centrum", 98, 5, 18, 12300),
        ]
    ):
        area = size + (50 if house else 0)
        yield Listing(
            source_id=f"demo-{brief.kind}-{i}",
            url=None,
            title=detail,
            price=area * unit,
            area=area,
            rooms=rooms,
            city=brief.city,
            district=district,
            kind=brief.kind,
            age_days=age,
            phone=None,
            description=detail,
        )


def sample_match(item, index):
    examples = [
        (
            95,
            "Warto ustalić koszty ogrzewania i termin przekazania.",
            ["heating", "handover", "fees"],
        ),
        (86, "Brak informacji o parkingu i opłatach.", ["parking", "costs", "legal"]),
        (90, "Nie wiadomo, czy garaż jest w cenie.", ["parking", "repairs", "costs"]),
        (66, "Trzeba ustalić zakres prac.", ["repairs", "heating", "fees"]),
        (78, "Do sprawdzenia stan techniczny i koszty utrzymania.", ["repairs", "costs", "legal"]),
    ]
    fit, reason, topics = examples[int(item.source_id.rsplit("-", 1)[1])]
    return Match(index=index, fit=fit, reason=reason, topics=topics)


def eligible(item: Listing, brief: Brief):
    return not (
        (brief.price_max and item.price and item.price > brief.price_max)
        or (brief.area_min and item.area and item.area < brief.area_min)
        or (brief.rooms_min and item.rooms and item.rooms < brief.rooms_min)
    )


def score(item: Listing, match: Match, listings: list[Listing]):
    peers = [
        p.price_m2
        for p in listings
        if p.source_id != item.source_id
        and p.price_m2
        and p.kind == item.kind
        and p.city
        and p.city.casefold() == item.city.casefold()
        and item.area
        and 0.7 <= p.area / item.area <= 1.3
    ]
    benchmark = round(median(peers)) if len(peers) >= 3 else None
    diff = round((item.price_m2 / benchmark - 1) * 100) if item.price_m2 and benchmark else None
    price_points = max(0, min(25, 12.5 - diff * 0.625)) if diff is not None else 0
    age_points = max(0, 15 - item.age_days / 2) if item.age_days is not None else 0
    total = round(0.60 * match.fit + price_points + age_points)
    # A missing price, insufficient comparisons or an unknown date never count as a bargain.
    recommend = (
        total >= 75
        and match.fit >= 75
        and diff is not None
        and item.price_m2 <= benchmark
        and item.age_days is not None
        and item.age_days <= 30
        and item.rooms is not None
    )
    topics = list(dict.fromkeys(["available", *match.topics]))[:4]
    if len(topics) == 1:
        topics.extend(["costs", "repairs"])
    return {
        "id": uuid4().hex,
        **item.model_dump(exclude={"description"}),
        "score": total,
        "fit": match.fit,
        "reason": scrub(match.reason),
        "recommended": recommend,
        "price_m2": item.price_m2,
        "median_m2": benchmark,
        "peer_count": len(peers),
        "difference": diff,
        "questions": {topic: QUESTIONS[topic] for topic in topics},
    }


def search(client: httpx.Client, settings: Settings, brief: Brief):
    live = settings.search == "live"
    rows = otodom.fetch(client, settings, brief) if live else sample(brief)
    listings = [item for item in rows if eligible(item, brief)]
    result = []
    for offset in range(0, len(listings), 8):
        batch = listings[offset : offset + 8]
        if live:
            matches = Claude(client, settings).rank(brief, batch)
        else:
            matches = [sample_match(item, i) for i, item in enumerate(batch)]
        result.extend(
            score(item, match, listings) for item, match in zip(batch, matches, strict=True)
        )
    return sorted(result, key=lambda row: (row["recommended"], row["score"]), reverse=True)
