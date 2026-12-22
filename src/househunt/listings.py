"""Flats on Otodom: finding them and comparing their prices with the local market.

Otodom has no public search API (the official one only lets agencies manage their own
listings), so this runs a third-party scraper hosted on Apify.
"""

from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from statistics import median
from typing import Any, Literal, Self

import phonenumbers
from apify_client import ApifyClient
from apify_client.errors import ApifyClientError
from pydantic import BaseModel, Field

Transaction = Literal["sale", "rent"]
PropertyType = Literal["apartment", "studio", "house", "room"]

ACTOR = "memo23/otodom-scraper"  # its input and output are mapped below
OFFERS_LIMIT = 60
MARKET_LIMIT = 100
MIN_COMPARABLES = 5
RUN_TIMEOUT = timedelta(minutes=5)

FLOOR_NAMES = {
    "ground_floor": "parter",
    "floor_higher_10": "powyżej 10",
    "garret": "poddasze",
    "cellar": "suterena",
}

_DIALABLE_TYPES = {
    phonenumbers.PhoneNumberType.MOBILE,
    phonenumbers.PhoneNumberType.FIXED_LINE,
    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE,
    phonenumbers.PhoneNumberType.VOIP,
}


class SearchError(Exception):
    """The listings could not be fetched."""


class Query(BaseModel, frozen=True):
    """Search filters. The descriptions are what Claude sees as the parameters of its search tool."""

    location: str = Field(description="Miasto, np. „Poznań”. Dzielnice wybierz sam z wyników.")
    transaction: Transaction = Field("sale", description="Sprzedaż albo wynajem.")
    property_type: PropertyType = Field("apartment", description="Mieszkanie, kawalerka, dom albo pokój.")
    max_price: int | None = Field(None, description="Najwyższa cena w zł. Przy wynajmie: za miesiąc.")
    min_area: int | None = Field(None, description="Najmniejsza powierzchnia w m².")
    max_area: int | None = Field(None, description="Największa powierzchnia w m².")
    min_rooms: int | None = Field(None, description="Najmniejsza liczba pokoi, od 1 do 6.")
    max_rooms: int | None = Field(None, description="Największa liczba pokoi, od 1 do 6.")
    seller: Literal["all", "private", "agency", "developer"] = Field("all", description="Kto wystawia ofertę.")
    posted_within_days: Literal[1, 3, 7, 14, 30] | None = Field(None, description="Tylko oferty z ostatnich dni.")
    sort: Literal["newest", "price_asc"] = Field("newest", description="Najnowsze albo najtańsze najpierw.")

    def market_sample(self) -> Self:
        """The same kind of flat without the filters that would skew the median price."""
        return self.model_copy(
            update={"max_price": None, "seller": "all", "posted_within_days": None, "sort": "newest"}
        )


class Listing(BaseModel):
    id: str
    url: str
    title: str
    transaction: Transaction
    price: int | None = None  # PLN, per month for rentals
    monthly_charges: int | None = None  # "czynsz administracyjny"
    area: float | None = None
    rooms: int | None = None
    floor: str | None = None
    building_floors: int | None = None
    build_year: int | None = None
    market: str | None = None
    ownership: str | None = None
    heating: str | None = None
    city: str | None = None
    district: str | None = None
    street: str | None = None
    seller: str | None = None
    features: list[str] = []
    description: str | None = None
    posted: str | None = None
    phone: str | None = None  # E.164, only if we are willing to dial it

    @property
    def price_per_m2(self) -> float | None:
        return self.price / self.area if self.price and self.area else None

    @classmethod
    def from_row(cls, row: dict[str, Any], transaction: Transaction) -> Self | None:
        """Read one row of the actor's flattened output. A row that is not a listing gives None."""
        if not row.get("listingId") or not row.get("canonicalUrl"):
            return None
        phones = [*(row.get("contactPhones") or []), *(row.get("agency_phones") or [])]
        return cls(
            id=str(row["listingId"]),
            url=str(row["canonicalUrl"]),
            title=_text(row.get("title")) or "(bez tytułu)",
            transaction=transaction,
            price=None if row.get("hidePrice") else _whole(row.get("priceExact")),
            monthly_charges=_whole(row.get("monthlyCharges")),
            area=_number(row.get("areaSqm")),
            rooms=_whole(row.get("rooms")),
            floor=_floor(row),
            building_floors=_whole(row.get("buildingFloors")),
            build_year=_whole(row.get("buildYear")),
            market=_text(row.get("marketType")),
            ownership=_text(row.get("ownership")),
            heating=_text(row.get("heating")),
            city=_text(row.get("address_city")),
            district=_text(row.get("address_district")),
            street=_text(row.get("address_street")),
            seller=_text(row.get("advertiserType")),
            features=[str(feature) for feature in row.get("features") or []],
            description=_text(row.get("description")),
            posted=_text(row.get("dateCreated")),
            phone=next(filter(None, (dialable_number(str(phone)) for phone in phones)), None),
        )


@dataclass(frozen=True)
class Comparison:
    percent: int  # negative means cheaper than the median
    area: str  # the district or city that the median describes
    offers: int  # how many offers the median is based on


class Market:
    """Median asking price per m² of similar flats, by district, with the city as a fallback."""

    def __init__(self, sample: Iterable[Listing]) -> None:
        prices: dict[str, list[float]] = defaultdict(list)
        for listing in sample:
            if (price := listing.price_per_m2) is None:
                continue
            for area in {listing.district, listing.city}:
                if area:
                    prices[area].append(price)
        self._prices = {area: found for area, found in prices.items() if len(found) >= MIN_COMPARABLES}

    @property
    def medians(self) -> dict[str, int]:
        return {area: round(median(found)) for area, found in self._prices.items()}

    def compare(self, listing: Listing) -> Comparison | None:
        if (price := listing.price_per_m2) is None:
            return None
        for area in (listing.district, listing.city):
            if area and (found := self._prices.get(area)):
                return Comparison(round((price / median(found) - 1) * 100), area, len(found))
        return None


@dataclass(frozen=True)
class SearchResult:
    listings: list[Listing]
    truncated: bool  # there may be more offers than we fetched
    market: Market


class Otodom:
    def __init__(self, client: ApifyClient, max_usd_per_run: float) -> None:
        self._client = client
        self._max_charge = Decimal(str(max_usd_per_run))
        self._markets: dict[Query, Market] = {}

    def search(self, query: Query) -> SearchResult:
        """Fetch the matching offers and the market that they should be judged against.

        The market is a separate, unfiltered sample. A median taken from offers that all
        fit the budget would make every one of them look averagely priced.
        """
        sample_query = query.market_sample()
        with ThreadPoolExecutor() as pool:
            offers = pool.submit(self._fetch, query, OFFERS_LIMIT, details=True)
            if sample_query not in self._markets:
                sample = pool.submit(self._fetch, sample_query, MARKET_LIMIT, details=False)
                self._markets[sample_query] = Market(sample.result())
            found = offers.result()
        # A promoted offer can appear twice.
        unique = {listing.id: listing for listing in found}
        return SearchResult(list(unique.values()), len(found) >= OFFERS_LIMIT, self._markets[sample_query])

    def _fetch(self, query: Query, limit: int, *, details: bool) -> list[Listing]:
        try:
            run = self._client.actor(ACTOR).call(
                run_input=_actor_input(query, limit, details=details),
                max_total_charge_usd=self._max_charge,
                run_timeout=RUN_TIMEOUT,
                logger=None,
            )
            if run is None or run.status != "SUCCEEDED":
                status = f"{run.status}, przebieg {run.id}" if run else "brak przebiegu"
                raise SearchError(f"Apify nie pobrało ofert ({status})")
            rows = self._client.dataset(run.default_dataset_id).list_items(limit=limit).items
        except ApifyClientError as error:
            raise SearchError(f"Apify zgłosiło błąd: {error}") from error
        return [listing for row in rows if (listing := Listing.from_row(row, query.transaction))]


def dialable_number(raw: str) -> str | None:
    """Return a Polish number in E.164 form, or None if it should not be called.

    Numbers come from scraped pages, so premium-rate and foreign ones are refused.
    """
    try:
        number = phonenumbers.parse(raw, "PL")
    except phonenumbers.NumberParseException:
        return None
    if number.country_code != 48 or not phonenumbers.is_valid_number(number):
        return None
    if phonenumbers.number_type(number) not in _DIALABLE_TYPES:
        return None
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def _actor_input(query: Query, limit: int, *, details: bool) -> dict[str, Any]:
    fields = {
        "locations": [query.location],
        "transaction": query.transaction,
        "propertyType": query.property_type,
        "priceMax": query.max_price,
        "areaMin": query.min_area,
        "areaMax": query.max_area,
        "roomsMin": query.min_rooms,
        "roomsMax": query.max_rooms,
        "advertiserType": query.seller,
        "postedWithinDays": query.posted_within_days,
        "sortBy": query.sort,
        "fetchDetails": details,
        "maxItems": limit,
    }
    return {name: value for name, value in fields.items() if value is not None}


def _floor(row: dict[str, Any]) -> str | None:
    label = _text(row.get("floorLabel")) or ""
    if label in FLOOR_NAMES:
        return FLOOR_NAMES[label]
    number = row.get("floorNumber")
    return _text(label.removeprefix("floor_") if number is None else number)


def _number(value: Any) -> float | None:
    try:
        return float(value) or None
    except (TypeError, ValueError):
        return None


def _whole(value: Any) -> int | None:
    number = _number(value)
    return None if number is None else round(number)


def _text(value: Any) -> str | None:
    return None if value is None else str(value).strip() or None
