# 03: Numer telefonu

**Status:** needs-info
**Etap:** POC
**Blocked by:** None. Kolejność wybiera właściciel projektu.

## Pytanie

Jak zdobyć i skonfigurować prawdziwy numer, z którego dzwoni agent?

## Już ustalone

- Twilio i prawdziwy numer; w razie potrzeby kupujemy. (Q21)
- Testy na przypadkowych dostępnych numerach odrzucone. (Q21)
- Najpierw dzwonimy do rodziny. (Q4)
- Limit 200 zł miesięcznie na cały projekt. (Q10)

## Do ustalenia

- Jaki to ma być numer?
- Co właściciel musi zrobić sam, żeby go zdobyć?
- Jak go podłączyć do agenta?
- Po czym poznamy, że działa?

## Zasady

Bez researchu, zakupów i zakładania kont, dopóki właściciel ich nie zleci. Numeru i dokumentów nie zapisujemy w repo, bo jest publiczne.

## Gotowe, gdy

Decyzja jest w `docs/decisions.md`, a specyfikacja jest uzupełniona.

## Comments

### 2026-12-22: propozycja z POC

Tak działa kod na branchu `poc/search-and-call`. To propozycja, a nie decyzja: `docs/decisions.md` bez zmian.

- Kod korzysta z numeru Twilio dodanego w ElevenLabs. `setup_agent` wypisuje jego identyfikator.
- Zakup i dokumenty zostają po stronie właściciela. Numeru jeszcze nie ma, więc połączenie nie było testowane.
