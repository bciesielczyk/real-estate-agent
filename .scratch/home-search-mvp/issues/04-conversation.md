# 04: Przebieg rozmowy

**Status:** needs-info
**Etap:** POC (obejmuje „pierwszą rozmowę” z Q35)
**Blocked by:** None. Kolejność wybiera właściciel projektu.

## Pytanie

O co agent pyta i jak prowadzi rozmowę?

## Już ustalone

- Dobrze działający agent głosowy to jedna z dwóch najważniejszych rzeczy w projekcie. (Q13)
- Rozmowy po polsku. (Q8)
- Agent na początku mówi, że jest AI, w czyim imieniu i po co dzwoni. Nie udaje człowieka, nie negocjuje, nie składa ofert, nie umawia wiążąco. (Q6)
- Na „proszę nie dzwonić” kończy i zapisuje numer na liście blokad. (Q6)
- Prawdziwe nazwisko przy prawdziwych telefonach, fikcyjne w demo. (Q6)
- Zostają fakty `odpowiedź` / `nie wie` / `odmówił` z cytatem; bez audio; transkrypcja 30 dni. (Q18)
- Najpierw rodzina, która gra z ukrytej karty faktów. (Q4, Q17)
- Scenariusze obejmują niechętnego rozmówcę, pocztę głosową, agencję i sprzeczne odpowiedzi. (Q7)
- 12 scenariuszy po 3 razy, min. 5 rozmów z rodziną, cele z Q17.
- Model w rozmowie wybiorą wyniki ewaluacji. (Q22)

## Do ustalenia

- O co agent pyta i skąd biorą się pytania?
- Jak przebiega rozmowa od początku do końca?
- Jak agent zachowuje się w trudnych sytuacjach, np. z listy w Q7?
- Jakich obietnic dokładnie mu nie wolno składać (cel 0 z Q17)?
- Jakie są pozostałe scenariusze i co jest na karcie faktów?
- Jakie nazwisko podaje w rozmowach z rodziną?
- Po czym poznamy, że pierwsza rozmowa się udała?

## Zasady

Bez researchu, prototypów i telefonów, dopóki właściciel ich nie zleci.

## Gotowe, gdy

Decyzja jest w `docs/decisions.md`, a specyfikacja jest uzupełniona.

## Comments

### 2026-12-22: propozycja z POC

Tak działa kod na branchu `poc/search-and-call`. To propozycja, a nie decyzja: `docs/decisions.md` bez zmian.

- **Prompt i powitanie:** `backend/home_search/agent_prompt.py`. Trzy pytania stałe i do czterech dobranych do Listingu; kupujący może je zmienić przed zatwierdzeniem.
- Powitania nie da się przerwać, żeby informacja o AI zawsze wybrzmiała. Poczta głosowa: rozłączenie bez wiadomości.
- Nie ma jeszcze 12 scenariuszy ani karty faktów (Q17).
