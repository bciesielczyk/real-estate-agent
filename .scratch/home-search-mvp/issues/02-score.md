# 02: Score

**Status:** needs-info
**Etap:** POC
**Blocked by:** None. Kolejność wybiera właściciel projektu.

## Pytanie

Jak podzielić ocenę Listingów między Claude'a i kod?

## Już ustalone

- Good Listing = zgodność z Briefem + atrakcyjna cena + w miarę nowe ogłoszenie. (Q26)
- Okolica to jedno z kryteriów; świetny dom poza nią też może przejść. (Q29)
- Ewaluacja: ok. 40 oznaczonych Listingów, 20 do strojenia i 20 odłożonych; cel ≥ 90% dobrych, które przeszły. (Q16)
- Porównywanie oznaczeń dwóch osób odrzucone. (Q32)

## Do ustalenia

- Co robi Claude, a co kod? (Q14 i Q25 odłożone)
- Kiedy cena jest „atrakcyjna”?
- Co znaczy „w miarę nowe”?
- Jakie są możliwe wyniki oceny? Q16 mówi o trafności `call`, ale pełny zestaw nie został ustalony.
- Co kupujący widzi przy ocenie?

## Zasady

Bez researchu i prototypów, dopóki właściciel ich nie zleci.

## Gotowe, gdy

Decyzja jest w `docs/decisions.md`, a specyfikacja jest uzupełniona.

## Comments

### 2026-12-22: propozycja z POC

Tak działa kod na branchu `poc/search-and-call`. To propozycja, a nie decyzja: `docs/decisions.md` bez zmian.

- **Claude:** dopasowanie 0-10, uzasadnienie i pytania do ogłoszeniodawcy. **Kod:** cena, wiek, budżet i werdykt `call` / `maybe` / `skip` (`backend/home_search/scoring.py`).
- **Atrakcyjna cena:** co najmniej 5% poniżej mediany ceny za m² zebranych Listingów tego samego rodzaju; droga: ponad 10% powyżej. Przy mniej niż 5 podobnych: „nie wiadomo”.
- **W miarę nowe:** do 30 dni. Brak daty nie obniża wyniku.
- Progi są wstępne i do strojenia na 20 oznaczonych Listingach (Q16). Lepszym punktem odniesienia dla ceny może być RCN.
