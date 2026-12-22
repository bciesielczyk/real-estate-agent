"""Stand-ins for Claude and ElevenLabs: no keys, no cost, nobody is phoned.

All homes, agencies and people here are invented. Phone numbers use area code 10, which does not exist.
"""
import re
from datetime import date, timedelta
from itertools import count

from .models import BriefForm, CallAnalysis, Fact, Fit, Fits, ListingDraft, Turn
from .voice import CallSnapshot


def _listing(n, kind, title, price, area, rooms, location, days, description, agency) -> ListingDraft:
    return ListingDraft(
        url=f"https://example.com/oferta/{n}", title=title, property_type=kind, price_pln=price, area_m2=area,
        rooms=rooms, location=location, description=description, advertiser=agency, phone=f"+4810000000{n}",
        published_on=(date.today() - timedelta(days=days)).isoformat() if days is not None else None)


def demo_listings() -> list[ListingDraft]:
    return [
        _listing(1, "semi_detached", "Bliźniak z ogrodem przy lesie", 949_000, 138, 5, "Szczecin, Warszewo", 4,
                 "Rok 2019, pompa ciepła, ogród 320 m², garaż. Szkoła podstawowa 900 m.", "Biuro Pod Kasztanem"),
        _listing(2, "semi_detached", "Bliźniak do odświeżenia", 1_090_000, 142, 5, "Szczecin, Gumieńce", 18,
                 "Rok 1998, piec gazowy z 2012 r., działka 410 m². Łazienki do remontu.", "Nieruchomości Nurt"),
        _listing(3, "semi_detached", "Nowy bliźniak, stan deweloperski", 899_000, 121, 4, "Mierzyn", 9,
                 "Rok 2026, działka 210 m², bez garażu. Odbiór wiosną.", "Biuro Pod Kasztanem"),
        _listing(4, "semi_detached", "Bliźniak o podwyższonym standardzie", 1_690_000, 165, 6, "Szczecin, Pogodno", 12,
                 "Generalny remont 2023, ogród 380 m², garaż na dwa auta.", "Kotwica Dom"),
        _listing(5, "semi_detached", "Bliźniak, cicha ulica", 1_020_000, 130, 5, "Dobra", 71,
                 "Rok 2008, ogród 450 m², kominek. Brak informacji o ogrzewaniu.", "Nieruchomości Nurt"),
        _listing(6, "detached", "Dom z dużym ogrodem nad jeziorem", 890_000, 156, 6, "Kobylanka", 2,
                 "Rok 2015, działka 1100 m², garaż, pompa ciepła. 25 km od Szczecina.", "Kotwica Dom"),
        _listing(7, "terraced", "Szeregowiec środkowy", 780_000, 98, 4, "Szczecin, Bukowo", None,
                 "Rok 2011, ogródek 60 m², miejsce postojowe.", "Biuro Pod Kasztanem"),
    ]


FITS = {
    "Warszewo": (9, "Spełnia wszystkie warunki: pięć pokoi, ogród i garaż w preferowanej dzielnicy.",
                 ["Jakie są miesięczne koszty ogrzewania?", "Czy cena obejmuje garaż?"]),
    "Gumieńce": (7, "Metraż i ogród pasują, ale łazienki wymagają remontu.",
                 ["W jakim stanie są dach i instalacje?"]),
    "Mierzyn": (6, "Dobra lokalizacja, ale tylko cztery pokoje i brak garażu.", ["Czy można dobudować wiatę?"]),
    "Pogodno": (8, "Świetny standard i metraż, cena wyraźnie powyżej budżetu.", ["Co obejmował remont?"]),
    "Dobra": (7, "Układ i ogród pasują. Nie wiadomo, czym dom jest ogrzewany.", ["Czym ogrzewany jest dom?"]),
    "Kobylanka": (8, "Poza wskazaną okolicą, ale duży ogród, garaż i cena poniżej budżetu.",
                  ["Jak wygląda dojazd do Szczecina i do szkoły?"]),
    "Bukowo": (3, "Za mały i bez garażu.", []),
}

ANSWERS = [  # (word in the question, status, answer, spoken words)
    ("aktualne", "answered", "Tak, ogłoszenie jest aktualne.", "Tak, jak najbardziej aktualne."),
    ("prawny", "answered", "Własność, w księdze jest hipoteka do spłaty przy sprzedaży.",
     "Pełna własność, w księdze jest hipoteka, spłacimy ją przy sprzedaży."),
    ("dostępna", "answered", "Od marca.", "Wyprowadzamy się w lutym, więc od marca."),
    ("ogrzewania", "answered", "Około 400 zł miesięcznie zimą.", "Zimą wychodzi około czterystu złotych."),
    ("garaż", "refused", None, "O tym wolałabym porozmawiać już z kupującym."),
]


class DemoClaude:
    def read_brief(self, description: str) -> BriefForm:
        price = re.search(r"(\d+(?:[.,]\d+)?)\s*(mln|tys)", description)
        scale = {"mln": 1_000_000, "tys": 1_000}
        return BriefForm(
            property_types=["semi_detached", "terraced", "detached"], locations=["Warszewo", "Gumieńce", "Mierzyn"],
            max_price_pln=int(float(price[1].replace(",", ".")) * scale[price[2]]) if price else 1_200_000,
            min_area_m2=110, min_rooms=5, must_have=["ogród"], nice_to_have=["garaż", "szkoła w pobliżu"])

    def find_listings(self, brief: BriefForm) -> list[ListingDraft]:
        return demo_listings()

    def read_listings(self, text: str) -> list[ListingDraft]:
        return [ListingDraft(url=None, title=text.strip().splitlines()[0][:80], property_type=None, price_pln=None,
                             area_m2=None, rooms=None, location=None, description=text[:300], advertiser=None,
                             phone=None, published_on=None)]

    def score(self, brief: BriefForm, listings: list[dict]) -> Fits:
        unknown = (5, "Za mało danych, żeby ocenić dopasowanie.", ["Jaki jest metraż i liczba pokoi?"])
        results = []
        for x in listings:
            fit, reason, questions = next((v for k, v in FITS.items() if k in (x["location"] or "")), unknown)
            results.append(Fit(listing_id=x["id"], fit=fit, reason=reason, questions=questions))
        return Fits(results=results)

    def analyse_call(self, questions: list[str], transcript: list[Turn]) -> CallAnalysis:
        spoken = {turn.text for turn in transcript if turn.role == "user"}
        facts = []
        for question in questions:
            match = next((a for a in ANSWERS if a[0] in question and a[3] in spoken), None)
            facts.append(Fact(question=question, status=match[1] if match else "unknown",
                              answer=match and match[2], quote=match and match[3]))
        return CallAnalysis(facts=facts, opt_out=False)


class DemoVoice:
    def __init__(self):
        self.ids, self.calls = count(1), {}

    def start_call(self, to_number: str, variables: dict[str, str]) -> str:
        turns = [Turn(role="user", text="Dobrze, proszę pytać.")]
        for line in variables["questions"].splitlines():
            question = line.split(". ", 1)[1]
            reply = next((a[3] for a in ANSWERS if a[0] in question), "Tego nie wiem, musiałabym sprawdzić.")
            turns += [Turn(role="agent", text=question), Turn(role="user", text=reply)]
        turns.append(Turn(role="agent", text="Dziękuję za rozmowę. Do widzenia."))
        conversation_id = f"demo-{next(self.ids)}"
        self.calls[conversation_id] = [2, turns]  # polls left before the call ends
        return conversation_id

    def fetch(self, conversation_id: str) -> CallSnapshot:
        if conversation_id not in self.calls:
            return CallSnapshot("failed", reason="Demo zostało uruchomione ponownie.")
        call = self.calls[conversation_id]
        call[0] -= 1
        return CallSnapshot("running") if call[0] >= 0 else CallSnapshot("done", call[1])
