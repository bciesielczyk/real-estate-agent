# househunt

Opisujesz mieszkanie jednym zdaniem. Claude szuka ofert na Otodom, porównuje ich ceny z okolicą, dzwoni do ogłoszeniodawców przez ElevenLabs Agents i pisze krótki raport.

```bash
uv run househunt "3 pokoje w Poznaniu do 650 tys., balkon, nie parter"
```

## Start

1. Zainstaluj [uv](https://docs.astral.sh/uv/) i skopiuj ustawienia: `cp .env.example .env`.
2. Do szukania uzupełnij w `.env` klucze `ANTHROPIC_API_KEY` i `APIFY_TOKEN`. To już wystarczy, żeby dostać raport.
3. Do dzwonienia dodaj `ELEVENLABS_API_KEY` i `ON_BEHALF_OF`, np. `pana Jana`. W ElevenLabs (Agents → Phone Numbers) zaimportuj numer z Twilio albo podłącz trunk SIP.
4. Zanim zadzwonisz do obcych, zadzwoń do siebie: `uv run househunt --test-call TWÓJ_NUMER`.

Agenta głosowego program tworzy sam przy pierwszym telefonie. Gdy zmienisz jego scenariusz w `voice_agent.py`, zaktualizuje go przy następnym.

## Użycie

| Polecenie | Co robi |
|---|---|
| `househunt "opis"` | Szuka, pyta o zgodę przed każdym telefonem, pisze raport |
| `househunt --auto "opis"` | Dzwoni bez pytania, w granicach zasad poniżej |
| `househunt --test-call NUMER` | Dzwoni na próbę na Twój numer |

Raporty trafiają do `data/reports/`. Przy kolejnych uruchomieniach Claude wie, które oferty są nowe, które staniały i co już ustalono przez telefon, więc program można uruchamiać codziennie z crona:

```cron
0 10 * * 1-6  cd ~/househunt && ~/.local/bin/uv run househunt --auto "3 pokoje w Poznaniu do 650 tys."
```

Bez `--auto` w cronie program tylko szuka, a w raporcie podaje pytania do zadania.

## Zasady dzwonienia

Pilnuje ich kod (`calls.py`), a nie prompt, więc nie obejdzie ich ani Claude, ani treść ogłoszenia.

- Asystent zaczyna od informacji, że jest sztuczną inteligencją (zgodnie z art. 50 AI Act) i w czyim imieniu dzwoni.
- Dzwoni od poniedziałku do soboty w godzinach 9–19, nie w święta, najwyżej 5 razy dziennie.
- O jednej ofercie rozmawia raz. Pod ten sam numer dzwoni najwyżej raz na 30 dni, także gdy ktoś od razu się rozłączy. Tylko gdy nikt nie odbierze, próbuje jeszcze raz po co najmniej 3 godzinach.
- Kto poprosi, żeby nie dzwonić, nie dostanie kolejnego telefonu.
- Numer pochodzi z ogłoszenia albo od Ciebie. Claude go nie widzi i nie może podać innego. Numery premium i zagraniczne są odrzucane.
- Asystent nie negocjuje, nie umawia wiążących terminów i nie podaje Twoich danych poza tym, co wpiszesz w `ON_BEHALF_OF`.
- Rozmowy nie są nagrywane. Zapis tekstowy zostaje w `data/`, a z ElevenLabs znika po 30 dniach.

Folder `data/` to pamięć programu. Jeśli go usuniesz, program zapomni też, do kogo dzwonił i kto prosił o spokój.

## Jak to działa

```
opis → Claude ⇄ search_listings → Apify → Otodom
              ⇄ get_listing
              ⇄ call_seller → zasady → Twoja zgoda → ElevenLabs → telefon
     → raport
```

| Plik | Za co odpowiada |
|---|---|
| `agent.py` | Instrukcje i narzędzia Claude |
| `listings.py` | Oferty z Otodom i porównanie cen |
| `calls.py` | Zasady dzwonienia i przebieg połączenia |
| `voice_agent.py` | Scenariusz i ustawienia agenta głosowego |
| `store.py` | Pamięć między uruchomieniami (SQLite) |
| `cli.py`, `config.py` | Wiersz poleceń i ustawienia |

Ceny są porównywane z medianą osobnej próbki ofert bez limitu ceny. Mediana z samych ofert mieszczących się w budżecie byłaby zaniżona i ukrywałaby okazje.

## Ograniczenia

- Otodom nie ma publicznego API do szukania, więc oferty pobiera scraper [memo23/otodom-scraper](https://apify.com/memo23/otodom-scraper) na Apify. To nieoficjalne źródło: sprawdź regulamin Otodom i licz się z tym, że może przestać działać.
- Jedno wyszukiwanie to do 160 ofert, czyli około 0,32 USD przy cenie 2 USD za 1000. Claude może szukać najwyżej 5 razy w jednym uruchomieniu.
- Nie każde ogłoszenie ma numer telefonu dostępny dla scrapera. Program prosi wtedy o wklejenie go ze strony, a z `--auto` pomija taki telefon.
- Mediana dotyczy cen ofertowych, nie transakcyjnych.

## Testy

```bash
uv run pytest && uv run ruff check . && uv run mypy
```

Testy uruchamiają prawdziwe SDK Claude, Apify i ElevenLabs na lokalnym serwerze, który udaje te usługi. Nie potrzebują kluczy i do nikogo nie dzwonią.
