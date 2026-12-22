"""Otodom listings via the third-party ClearPath actor on Apify."""

import re
from datetime import UTC, datetime
from math import isfinite
from time import monotonic

import httpx

from .config import Settings, polish_phone
from .http import ProviderError, checked, request
from .models import Brief, Listing

API = "https://api.apify.com/v2"


def number(value):
    if type(value) in {int, float} and 0 < value <= 1_000_000_000 and isfinite(value):
        return value
    return None


def age_days(value):
    try:
        posted = datetime.fromisoformat(str(value))
        now = datetime.now(UTC)
        return max(0, (now - posted).days) if posted.tzinfo and posted <= now else None
    except ValueError:
        return None


def normalize(row, kind):
    if (
        not isinstance(row, dict)
        or row.get("transaction") != "sale"
        or row.get("estate") != kind.upper()
        or row.get("listingKind", "listing") != "listing"
        or str(row.get("status", "active")).lower()
        in {"inactive", "removed", "expired", "closed", "sold"}
    ):
        return None
    key = str(row.get("id", ""))
    url = str(row.get("url", ""))
    if not re.fullmatch(r"[0-9]{1,20}", key) or not re.fullmatch(
        r"https://(?:www\.)?otodom\.pl/pl/oferta/[\w%-]+/?(?:\?[^\s]*)?", url
    ):
        return None
    phones = [row.get("phone")]
    if isinstance(row.get("phones"), list):
        phones.extend(row["phones"])
    price = (
        number(row.get("price"))
        if row.get("priceCurrency") == "PLN" and not row.get("isPriceHidden")
        else None
    )
    rooms = number(row.get("rooms"))
    area = number(row.get("areaSquareMeters"))
    return Listing(
        source_id=key,
        url=url.split("?")[0],
        title=str(row.get("title") or "Ogłoszenie")[:140],
        city=str(row.get("city") or "")[:70],
        district=str(row.get("district") or "")[:70],
        kind=kind,
        price=round(price) if price else None,
        area=area if area and 1 <= area < 100_000 else None,
        rooms=int(rooms) if rooms and rooms < 100 and int(rooms) == rooms else None,
        age_days=age_days(row.get("createdAt")),
        phone=next((p for value in phones if (p := polish_phone(value))), None),
        description=str(row.get("description") or row.get("shortDescription") or "")[:1800],
    )


def fetch(client: httpx.Client, settings: Settings, brief: Brief):
    headers = {"Authorization": f"Bearer {settings.apify}"}
    limit = settings.limit
    payload = {
        "locations": [brief.city],
        "radiusKm": str(brief.radius_km),
        "propertyType": brief.kind,
        "transaction": "sale",
        "sortBy": "newest",
        "includeDetails": True,
        "maxItems": limit,
    }
    if brief.price_max:
        payload["priceMax"] = brief.price_max
    if brief.area_min:
        payload["areaMin"] = brief.area_min
    if brief.rooms_min:
        payload["rooms"] = [str(n) for n in range(brief.rooms_min, 11)] + ["more"]
    with checked("Apify"):
        deadline = monotonic() + 210
        run = request(
            client,
            "Apify",
            "POST",
            f"{API}/actors/clearpath~otodom-scraper/runs",
            headers=headers,
            json=payload,
            params={
                "waitForFinish": 45,
                "timeout": 180,
                "maxTotalChargeUsd": 0.25,
                "maxItems": limit,
                "restartOnError": "false",
            },
        )["data"]
        # The actor has a server-side timeout. Poll the same run, never restart it.
        for _ in range(5):
            if run["status"] not in ("READY", "RUNNING") or monotonic() >= deadline:
                break
            if not re.fullmatch("[a-zA-Z0-9_-]+", run["id"]):
                raise ValueError()
            run = request(
                client,
                "Apify",
                "GET",
                f"{API}/actor-runs/{run['id']}",
                headers=headers,
                params={"waitForFinish": 45},
            )["data"]
        if run["status"] != "SUCCEEDED":
            raise ProviderError(
                "Apify nie ukończył wyszukiwania. Sprawdź przebieg i limit w konsoli Apify."
            )
        dataset = run["defaultDatasetId"]
        if not re.fullmatch("[a-zA-Z0-9_-]+", dataset):
            raise ValueError()
        rows = request(
            client,
            "Apify",
            "GET",
            f"{API}/datasets/{dataset}/items",
            headers=headers,
            params={"format": "json", "clean": "true", "limit": limit},
        )
        if not isinstance(rows, list):
            raise TypeError()
        listings = {}
        for row in rows[:limit]:
            item = normalize(row, brief.kind)
            if item:
                listings.setdefault(item.source_id, item)
        if rows and not listings:
            raise ProviderError(
                "Żaden rekord z Apify nie pasuje do formatu aktywnego ogłoszenia sprzedaży."
            )
        return list(listings.values())
