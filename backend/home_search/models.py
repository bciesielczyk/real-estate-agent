"""Domain types. Vocabulary: GLOSSARY.md."""
from typing import Literal

from pydantic import BaseModel, Field

PropertyType = Literal["apartment", "terraced", "semi_detached", "detached"]
Verdict = Literal["call", "maybe", "skip"]
FactStatus = Literal["answered", "unknown", "refused"]
Callee = Literal["family", "advertiser"]


class BriefForm(BaseModel):
    """What one user is looking for, as an editable form."""

    property_types: list[PropertyType] = Field(description="Acceptable kinds of Property")
    locations: list[str] = Field(description="Preferred towns or districts, in Polish. A preference, not a filter")
    max_price_pln: int | None = Field(description="Budget in PLN, null if not stated")
    min_area_m2: int | None = Field(description="Minimum floor area in m2, null if not stated")
    min_rooms: int | None = Field(description="Minimum number of rooms, null if not stated")
    must_have: list[str] = Field(description="Hard requirements, short Polish phrases")
    nice_to_have: list[str] = Field(description="Soft preferences, short Polish phrases")


class ListingDraft(BaseModel):
    """One Listing as read from a page or from pasted text."""

    url: str | None = Field(description="Address of the Listing's own page, null if not given")
    title: str = Field(description="Short title in Polish")
    property_type: PropertyType | None
    price_pln: int | None = Field(description="Asking price in PLN, null if not given")
    area_m2: float | None = Field(description="Usable floor area of the home in m2, not the plot")
    rooms: int | None
    location: str | None = Field(description="Town and district, no street number")
    description: str = Field(description="Facts that matter to a buyer, in Polish, at most 100 words, own wording")
    advertiser: str | None = Field(description="Name of the agency; for a private person write 'osoba prywatna'")
    phone: str | None = Field(description="Phone number printed in this Listing, null if absent. Never guess")
    published_on: str | None = Field(description="Publication or last update date as YYYY-MM-DD, null if not given")


class ListingDrafts(BaseModel):
    listings: list[ListingDraft]


class Fit(BaseModel):
    """Claude's part of the Score: how well a Listing matches the Brief."""

    listing_id: int
    fit: int = Field(description="0-10, how well the Listing matches the Brief")
    reason: str = Field(description="One or two short sentences in Polish")
    questions: list[str] = Field(description="Up to 5 short Polish questions for the Advertiser")


class Fits(BaseModel):
    results: list[Fit]


class Fact(BaseModel):
    question: str = Field(description="The question exactly as given")
    status: FactStatus
    answer: str | None = Field(description="Short answer in Polish; null unless status is answered")
    quote: str | None = Field(description="Verbatim words of the person called that support this; null if none")


class CallAnalysis(BaseModel):
    facts: list[Fact]
    opt_out: bool = Field(description="True if the person asked not to be called again")


class Turn(BaseModel):
    role: Literal["agent", "user"]
    text: str
