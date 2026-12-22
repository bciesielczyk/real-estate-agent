# Home Search

Claude szuka domów na sprzedaż i ocenia, które są warte uwagi. Po Twojej zgodzie agent głosowy (ElevenLabs Agents + Twilio) dzwoni po polsku pod numer z ogłoszenia i wraca z odpowiedziami i cytatami.

**Etap: POC.** Cały przepływ działa w trybie demo i ma testy. Nie był jeszcze uruchamiany z prawdziwymi kluczami ani przez prawdziwy telefon.

## Uruchomienie demo

Bez kluczy i kosztów; ogłoszenia są zmyślone, a rozmowa symulowana. Potrzebne: [uv](https://docs.astral.sh/uv/) i Node 22+.

```sh
cd backend && cp .env.example .env
uv run uvicorn --factory home_search.main:create_app
```

W drugim terminalu:

```sh
cd frontend && npm install && npm run dev
```

Otwórz <http://127.0.0.1:3000>.

## Uruchomienie naprawdę

1. W `backend/.env` ustaw `DEMO_MODE=0` i wpisz `ANTHROPIC_API_KEY`. Od teraz działają prawdziwe wyszukiwanie i ocena.
2. Kup numer w Twilio i dodaj go w ElevenLabs (Agents, Phone Numbers).
3. Wpisz `ELEVENLABS_API_KEY` i uruchom `uv run python -m home_search.setup_agent`. Skrypt utworzy agenta i wypisze dwa identyfikatory do wklejenia w `.env`.
4. Wpisz `BUYER_NAME` w dopełniaczu: agent powie „w imieniu Jana Kowalskiego”.
5. Zadzwoń najpierw do rodziny. Prawdziwych ogłoszeniodawców włącza `ALLOW_ADVERTISER_CALLS=1`.

Po zmianie promptu, głosu lub modelu agenta uruchom `setup_agent` ponownie.

## Jak to działa

| Krok | Kto | Jak |
|---|---|---|
| Brief | Claude | Opis własnymi słowami → formularz, który poprawiasz i zatwierdzasz |
| Ogłoszenia | Claude | Web search i web fetch po stronach biur nieruchomości; portale przez wklejoną treść lub mail z alertem |
| Ocena | Claude + kod | Claude: dopasowanie 0-10 i pytania. Kod: cena za m² względem mediany, wiek ogłoszenia, budżet, werdykt |
| Zgoda | Ty | Widzisz dokładne powitanie, pytania i numer. Bez kliknięcia nic nie dzwoni |
| Rozmowa | ElevenLabs | Mówi, że jest AI, w czyim imieniu i po co; nie negocjuje i niczego nie obiecuje |
| Wynik | Claude + kod | `odpowiedź` / `nie wie` / `odmówił` z cytatem; kod sprawdza, czy cytat naprawdę padł |

## Zabezpieczenia

- Adres i telefon muszą dosłownie wystąpić w źródle. Zmyślony numer oznaczałby telefon do obcej osoby.
- Podwójne kliknięcie nie dzwoni dwa razy, a ponawianie połączeń w SDK jest wyłączone.
- Sprzeciw („proszę nie dzwonić”) wykrywają niezależnie kod i Claude. Numer trafia na listę blokad.
- Bez audio. Transkrypcja znika po 30 dniach, lokalnie i w ElevenLabs.
- API słucha lokalnie i odrzuca żądania z innych stron otwartych w przeglądarce.
- Numery i rozmowy leżą w `data/`, poza Gitem.

## Dlaczego nie portale

Otodom, OLX, Nieruchomosci-online, Adresowo i inne ograniczają automatyczne czytanie ([research](docs/research/feasibility.md)). Regulamin Gratki od 1 lipca 2026 (pkt IV.3) zakazuje automatycznego pobierania danych w celach komercyjnych i dopuszcza tylko funkcje serwisu. Są więc na liście `BLOCKED_DOMAINS` w `backend/home_search/claude.py`.

## Testy

```sh
cd backend && uv run pytest
```

Claude, ElevenLabs i telefon są podstawione. Jakość wyszukiwania i rozmowy zmierzą dopiero ewaluacje ([decyzje](docs/decisions.md)).
