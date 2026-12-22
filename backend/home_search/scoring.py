"""The code half of the Score. Claude judges fit; numbers and the verdict are decided here."""
from datetime import date
from statistics import median

from .models import Verdict

MIN_PEERS = 5  # fewer comparable Listings than this say nothing about price
ATTRACTIVE, EXPENSIVE = 0.95, 1.10  # price per m2 relative to the median
FRESH_DAYS = 30


def price_signal(price_per_m2: float | None, peers: list[float]) -> dict:
    """Compare price per m2 with other collected Listings of the same Property type."""
    if price_per_m2 is None or len(peers) < MIN_PEERS:
        return {"price_signal": "unknown", "median_per_m2": None, "peers": len(peers)}
    middle = median(peers)
    ratio = price_per_m2 / middle
    signal = "attractive" if ratio <= ATTRACTIVE else "expensive" if ratio > EXPENSIVE else "fair"
    return {"price_signal": signal, "median_per_m2": round(middle), "peers": len(peers)}


def age_days(published_on: str | None, today: date) -> int | None:
    try:
        return max((today - date.fromisoformat(published_on or "")).days, 0)
    except ValueError:
        return None


def decide(fit: int, signal: str, age: int | None, over_budget: bool) -> Verdict:
    """Missing data never rejects a Listing: losing a good one is the costlier mistake (Q16)."""
    if fit < 5:
        return "skip"
    held_back = over_budget or signal == "expensive" or (age is not None and age > FRESH_DAYS)
    return "call" if fit >= 7 and not held_back else "maybe"
