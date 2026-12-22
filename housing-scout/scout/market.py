"""Profile, Otodom normalization and an explainable comparison set."""

import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

DETAILS = ("floor", "buildingFloors", "buildYear", "condition", "heating", "ownershipType",
           "hasElevator", "sellerType", "parking", "deposit", "availableFrom", "features")


class ScoutError(Exception):
    """Short error safe to display in a scheduled job."""


def clean(value, size=120):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())[:size]


def redact(value, size):
    text = clean(value, size + 100)
    text = re.sub(r"https?://\S+|\S+@\S+", "[kontakt]", text, flags=re.I)
    return re.sub(r"(?:\+?\d[ ()-]*){9,}", "[numer] ", text)[:size]


def phone(raw):
    """One explicit, complete Polish phone. Never infer it from prose."""
    if not isinstance(raw, str):
        return None
    digits = re.sub(r"[ ().-]", "", raw)
    match = re.fullmatch(r"(?:(?:\+|00)?48)?([2-8][0-9]{8})", digits)
    if not match or match[1].startswith(("70", "80")):
        return None
    return "+48" + match[1]


def positive(value, ceiling):
    return type(value) in (int, float) and 0 < value <= ceiling and math.isfinite(value)


@dataclass(frozen=True)
class Calls:
    enabled: bool
    caller: str
    min_score: int
    daily_limit: int
    scope: str
    authorized_numbers: list[str]


@dataclass(frozen=True)
class Profile:
    city: str
    districts: list[str]
    transaction: str
    max_price: int
    min_area: float
    rooms: list[int]
    preferences: str
    fetch_limit: int
    review_limit: int
    max_apify_usd: float
    calls: Calls

    @classmethod
    def read(cls, path: Path):
        try:
            with path.open("rb") as f:
                data = tomllib.load(f)
            calls = Calls(**data.pop("calls"))
            p = cls(**data, calls=calls)
        except FileNotFoundError:
            raise ScoutError("Utwórz profile.local.toml na podstawie profile.example.toml.") from None
        except (KeyError, TypeError, ValueError):
            raise ScoutError("Sprawdź pola i składnię profilu TOML.") from None

        def integer(n, low, high):
            return type(n) is int and low <= n <= high

        def name(s):
            return isinstance(s, str) and 1 <= len(s) <= 80 and clean(s) == s and not re.search(r"[{}<>]", s)

        if not (
            name(p.city) and isinstance(p.districts, list) and all(map(name, p.districts))
            and p.transaction in ("sale", "rent")
            and integer(p.max_price, 1, 1_000_000_000) and positive(p.min_area, 10000)
            and isinstance(p.rooms, list) and p.rooms and all(integer(n, 1, 10) for n in p.rooms)
            and isinstance(p.preferences, str) and len(p.preferences) <= 1500
            and integer(p.fetch_limit, 1, 100) and integer(p.review_limit, 1, min(30, p.fetch_limit))
            and positive(p.max_apify_usd, 100)
            and type(calls.enabled) is bool and (not calls.enabled or name(calls.caller))
            and integer(calls.min_score, 0, 100) and integer(calls.daily_limit, 1, 10)
            and calls.scope in ("numbers", "authorized_search")
            and isinstance(calls.authorized_numbers, list) and all(map(phone, calls.authorized_numbers))
            and (calls.scope == "numbers" or not calls.authorized_numbers)
        ):
            raise ScoutError("Nieprawidłowe kryteria, limity albo dane do połączeń w profilu.")
        return p

    def query(self):
        return {
            "locations": [self.city], "districts": self.districts, "propertyType": "flat",
            "transaction": self.transaction, "priceMax": self.max_price, "areaMin": self.min_area,
            "rooms": [str(n) for n in self.rooms], "sortBy": "newest",
            "maxItems": self.fetch_limit, "includeDetails": True,
        }


@dataclass(frozen=True)
class Flat:
    id: str
    url: str
    city: str
    district: str
    market: str
    transaction: str
    price: float
    area: float
    rooms: int
    contact: str | None
    description: str
    monthly_fee: float | None
    details: dict

    @property
    def unit_price(self):
        return self.price / self.area

    def matches(self, p):
        return (self.city.casefold() == p.city.casefold() and self.transaction == p.transaction
                and self.rooms in p.rooms and self.price <= p.max_price and self.area >= p.min_area
                and (not p.districts or self.district.casefold() in {d.casefold() for d in p.districts}))

    def facts(self):
        return dict(id=self.id, url=self.url, city=self.city, district=self.district,
                    transaction=self.transaction, price=self.price, area=self.area, rooms=self.rooms,
                    unit_price=round(self.unit_price, 2), monthly_fee=self.monthly_fee, market=self.market)


def property_details(row):
    """Include useful structured features, without contact objects or arbitrary nested fields."""
    result = {}
    for key in DETAILS:
        value = row.get(key)
        if type(value) is bool or (type(value) in (float, int) and -10 <= value <= 100_000_000):
            result[key] = value
        elif isinstance(value, str) and value:
            result[key] = redact(value, 80)
        elif isinstance(value, list):
            result[key] = [redact(v, 60) for v in value[:25] if isinstance(v, str)]
    return result


def parse_flat(row):
    if not isinstance(row, dict):
        return None
    ident = str(row.get("id", ""))
    price, area, rooms = row.get("price"), row.get("areaSquareMeters"), row.get("rooms")
    url = row.get("url")
    if not (
        re.fullmatch(r"[1-9][0-9]{0,15}", ident) and isinstance(url, str)
        and re.fullmatch(r"https://(?:www\.)?otodom\.pl/pl/oferta/[\w%-]+/?(?:\?[^#\s]*)?", url)
        and row.get("status") == "active" and row.get("estate") == "FLAT"
        and row.get("transaction") in ("sale", "rent")
        and row.get("priceCurrency") == "PLN" and not row.get("isPriceHidden")
        and positive(price, 1_000_000_000) and positive(area, 10_000)
        and type(rooms) is int and 1 <= rooms <= 100 and clean(row.get("city"))
    ):
        return None
    fee = row.get("monthlyFee")
    description = clean(row.get("title")) + " " + clean(row.get("description"), 25000)
    number = row.get("phone")
    alternatives = row.get("phones")
    if not number and isinstance(alternatives, list) and len(alternatives) == 1:
        number = alternatives[0]
    contact = phone(number)
    if re.search(r"nie (?:dzwoni|telefonowa)|bez telefon|tylko (?:sms|e-?mail|wiadomoś)|"
                 r"wyłącznie (?:sms|pisemni|mail)|zakaz (?:telefon|kontaktu)|do not call",
                 description, re.I):
        contact = None
    return Flat(ident, urlsplit(url)._replace(query="").geturl(), clean(row["city"]),
                clean(row.get("district")), clean(row.get("market")), row["transaction"],
                price, area, rooms, contact, redact(description, 2500),
                fee if positive(fee, 1_000_000) else None, property_details(row))


def comparison(flat, pool):
    peers = [f for f in pool if f.id != flat.id and f.market == flat.market
             and f.rooms == flat.rooms and abs(f.area - flat.area) <= flat.area * .20]
    nearby = [f for f in peers if flat.district and f.district.casefold() == flat.district.casefold()]
    if len(nearby) >= 3:
        peers, scope = nearby, "dzielnica"
    elif len(peers) >= 3:
        scope = "miasto"
    else:
        return None
    typical = median(f.unit_price for f in peers)
    return dict(scope=scope, count=len(peers), median=round(typical, 2),
                difference_pct=round(100 * (flat.unit_price / typical - 1), 1))


def shortlist(rows, profile):
    """Deduplicate before pricing. Only comparable units in this search count."""
    distinct, urls, conflict = {}, set(), set()
    parsed = 0
    for row in rows:
        item = parse_flat(row)
        if not item:
            continue
        parsed += 1
        if not item.matches(profile):
            continue
        if item.id in distinct:
            if distinct[item.id] != item:
                conflict.add(item.id)
        elif item.url not in urls:
            distinct[item.id] = item
            urls.add(item.url)
    if rows and not parsed and any(not isinstance(r, dict) or "areaSquareMeters" not in r for r in rows):
        raise ScoutError("Nierozpoznany format ofert Apify. Sprawdź schemat danych.")
    pool = [f for f in distinct.values() if f.id not in conflict]
    candidates = [(f, comparison(f, pool)) for f in pool]
    candidates.sort(key=lambda pair: ((pair[1] or {}).get("difference_pct", 0), pair[0].unit_price))
    return candidates[:profile.review_limit]
