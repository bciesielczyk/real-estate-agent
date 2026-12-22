from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Description(Model):
    text: str = Field(min_length=3, max_length=1200)


# Keep provider schemas portable. Apply range and length checks when accepting a Brief.
class Draft(Model):
    city: str
    kind: Literal["flat", "house"]
    price_max: int | None
    area_min: int | None
    rooms_min: int | None
    radius_km: int
    preferences: str


class Brief(Draft):
    city: str = Field(min_length=2, max_length=70, pattern=r"^[\p{L}][\p{L} .'-]+$")
    price_max: int | None = Field(gt=0, le=1_000_000_000)
    area_min: int | None = Field(gt=0, le=10_000)
    rooms_min: int | None = Field(ge=1, le=10)
    radius_km: Literal[0, 5, 10, 15, 25, 50, 75]
    preferences: str = Field(max_length=1200)


class SearchRequest(Model):
    confirmed: StrictBool
    brief: Brief


class Approval(Model):
    approved: StrictBool
    mode: Literal["simulate", "family", "pilot"]
    destination: str
    caller: str
    contact_confirmed: StrictBool


class Listing(Model):
    source_id: str
    url: str | None
    title: str
    city: str
    district: str
    kind: Literal["flat", "house"]
    price: int | None
    area: float | None
    rooms: int | None
    age_days: int | None
    phone: str | None
    description: str

    @property
    def price_m2(self):
        return round(self.price / self.area) if self.price and self.area else None


QUESTIONS = {
    "available": "Czy ogłoszenie jest nadal aktualne?",
    "costs": "Jakie są stałe miesięczne opłaty i co obejmują?",
    "repairs": "Co wymaga remontu lub wymiany w najbliższym czasie?",
    "legal": "Jaka jest forma własności i czy są znane obciążenia?",
    "parking": "Jak wygląda parkowanie i czy miejsce jest w cenie?",
    "handover": "Od kiedy można przejąć nieruchomość?",
    "fees": "Jakie dodatkowe koszty, w tym prowizję, ponosi kupujący?",
    "heating": "Jaki jest rodzaj ogrzewania i ile kosztował ostatni sezon?",
    "garden": "Jakie są zasady korzystania z ogrodu i jego powierzchnia?",
    "access": "Jak wygląda dojazd i kto odpowiada za utrzymanie drogi?",
    "lift": "Czy jest winda i czy wejście jest bez schodów?",
}
Topic = Literal[
    "available",
    "costs",
    "repairs",
    "legal",
    "parking",
    "handover",
    "fees",
    "heating",
    "garden",
    "access",
    "lift",
]


class Match(Model):
    index: int
    fit: int
    reason: str
    topics: list[Topic]


class Ranking(Model):
    matches: list[Match]


class Fact(Model):
    topic: Topic
    status: Literal["odpowiedź", "nie wie", "odmówił"]
    quote: str


class Report(Model):
    opt_out: bool
    facts: list[Fact]
