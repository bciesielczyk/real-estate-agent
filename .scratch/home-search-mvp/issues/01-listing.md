# 01: Listing

**Status:** needs-info
**Etap:** POC
**Blocked by:** None. Kolejność wybiera właściciel projektu.

## Pytanie

Skąd i w jaki sposób aplikacja ma zdobywać rzeczywiste Listingi z rynku?

To zadanie na kilka dni i wiele sesji; można je podzielić na mniejsze.

## Już ustalone

- Interesują nas rzeczywiste ogłoszenia z rynku. (Q24, Q26)
- dane.gov.pl odrzucone. (Q24, Q26)
- Dobre wyszukiwanie to jedna z dwóch najważniejszych rzeczy w projekcie. (Q13)
- Właściciel ma kilka pomysłów do prototypowania i wypróbowania. Zaczynamy od nich. (Q24)
- `docs/research` nie jest wkładem do zadania. (Q38)

## Do ustalenia

- Jakie są pomysły właściciela? (jeszcze niespisane)
- Po czym poznamy, że któryś jest dobry?
- Które prototypujemy i w jakiej kolejności?
- Jakie informacje o Listingu są potrzebne w Score i w rozmowie?

## Zasady

Bez researchu i prototypów, dopóki właściciel ich nie zleci.

## Gotowe, gdy

Decyzja jest w `docs/decisions.md`, a specyfikacja jest uzupełniona.

## Comments

### 2026-12-22: propozycja z POC

Tak działa kod na branchu `poc/search-and-call`. To propozycja, a nie decyzja: `docs/decisions.md` bez zmian.

- **Źródło:** Claude z web search i web fetch po stronach biur nieruchomości, zgodnie z notatką właściciela, że „prawdziwe perełki będą na stronach pośredników”. Próbne zapytanie z wykluczonymi portalami zwróciło oferty domów kilku biur ze Szczecina i okolic.
- **Portale:** tylko przez wklejoną treść ogłoszenia lub maila z alertem. Regulamin Gratki od 1 lipca 2026 (pkt IV.3) zakazuje automatycznego pobierania danych w celach komercyjnych i dopuszcza tylko funkcje serwisu, dlatego scraper z `real_estate_agent` nie został przeniesiony.
- **Do sprawdzenia z kluczem:** ile ofert z jednego wyszukiwania jest aktualnych, ile ma telefon i ile to kosztuje.
