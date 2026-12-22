"""Reading offers and judging their prices."""

import pytest
from apify_client import ApifyClient
from fakes import FakeApis, offer

from househunt.listings import Listing, Market, Otodom, Query, SearchError, dialable_number


def flats(*prices: int, district: str = "Jeżyce") -> list[Listing]:
    rows = [offer(str(price), priceExact=price, address_district=district) for price in prices]
    return [listing for row in rows if (listing := Listing.from_row(row, "sale"))]


@pytest.fixture
def otodom(apis: FakeApis) -> Otodom:
    return Otodom(ApifyClient("test", api_url=apis.url), 0.5)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("601 000 001", "+48601000001"),
        ("0048 601-000-001", "+48601000001"),
        ("+48 (22) 555 00 00", "+48225550000"),
        ("700 123 456", None),  # premium rate
        ("801 123 456", None),  # shared cost
        ("+49 151 23456789", None),
        ("112", None),
        ("brak", None),
    ],
)
def test_dials_only_ordinary_polish_numbers(raw: str, expected: str | None) -> None:
    assert dialable_number(raw) == expected


def test_reads_a_row() -> None:
    listing = Listing.from_row(offer("7", floorLabel="ground_floor", floorNumber=0), "sale")
    assert listing is not None
    assert (listing.id, listing.price, listing.area, listing.rooms) == ("7", 540000, 60, 3)
    assert (listing.district, listing.floor, listing.phone) == ("Jeżyce", "parter", "+48601000001")
    assert listing.price_per_m2 == 9000


def test_prefers_the_agents_mobile_and_falls_back_to_the_office() -> None:
    both = Listing.from_row(offer(contactPhones=["601000001"], agency_phones=["225550000"]), "sale")
    office = Listing.from_row(offer(contactPhones=None, agency_phones=["225550000"]), "sale")
    assert both and both.phone == "+48601000001"
    assert office and office.phone == "+48225550000"


def test_survives_missing_values_and_rows_that_are_not_offers() -> None:
    bare = Listing.from_row({"listingId": 1, "canonicalUrl": "https://example.com", "rooms": "?"}, "rent")
    assert bare is not None
    assert (bare.price, bare.rooms, bare.phone, bare.price_per_m2) == (None, None, None, None)
    hidden = Listing.from_row(offer(hidePrice=True), "sale")
    assert hidden is not None and hidden.price is None
    assert Listing.from_row({"error": "blocked"}, "sale") is None


def test_compares_with_the_district_and_falls_back_to_the_city() -> None:
    market = Market(
        flats(600000, 600000, 600000, 600000, 600000) + flats(900000, 900000, 900000, district="Stare Miasto")
    )
    [pogodno] = flats(540000)
    in_district = market.compare(pogodno)
    assert in_district and (in_district.percent, in_district.area, in_district.offers) == (-10, "Jeżyce", 5)
    [centre] = flats(540000, district="Stare Miasto")  # three offers there are too few
    in_city = market.compare(centre)
    assert in_city and (in_city.percent, in_city.area, in_city.offers) == (-10, "Poznań", 8)
    assert Market([]).compare(pogodno) is None


def test_the_market_sample_ignores_the_budget(apis: FakeApis, otodom: Otodom) -> None:
    apis.offers = [offer("1"), offer("1"), offer("2")]
    query = Query(location="Poznań", max_price=550000, min_rooms=3, seller="private", posted_within_days=7)
    found = otodom.search(query)
    otodom.search(query.model_copy(update={"max_price": 600000}))

    assert [listing.id for listing in found.listings] == ["1", "2"]
    runs = apis.sent("POST", ".*/runs")
    [sample] = [run for run in runs if not run["fetchDetails"]]  # fetched once for both searches
    assert sample["roomsMin"] == 3
    assert "priceMax" not in sample and "postedWithinDays" not in sample
    assert sample["advertiserType"] == "all"
    assert sorted(run["priceMax"] for run in runs if run["fetchDetails"]) == [550000, 600000]


def test_reports_a_failed_run(apis: FakeApis, otodom: Otodom) -> None:
    apis.actor_status = "FAILED"
    with pytest.raises(SearchError, match="FAILED"):
        otodom.search(Query(location="Poznań"))
