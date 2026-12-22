# Na swoim

Lokalny panel do szukania mieszkania lub domu na sprzedaż w Polsce. Kupujący opisuje potrzeby, sprawdza **Brief** ułożony przez Claude’a i zatwierdza wyszukiwanie. Aplikacja pobiera ogłoszenia z Otodom przez Apify, porównuje ceny i układa pytania. Kupujący zatwierdza osobno każdy telefon. Rozmowę po polsku prowadzi agent ElevenLabs przez Twilio.

## Pierwsze uruchomienie

Na macOS, Linuksie lub w WSL potrzebujesz Pythona 3.11+ z modułem venv, Node.js 22+ z npm i programu Make. Z katalogu głównego repozytorium uruchom

```sh
make run
```

Otwórz [panel lokalny](http://127.0.0.1:8000). Pierwsza instalacja pobiera zależności i buduje statyczny interfejs. Bez konfiguracji aplikacja działa na pięciu fikcyjnych ogłoszeniach. Wybierz **Pokaż przykładowe oferty**, następnie **Przygotuj rozmowę** i **Uruchom symulację**. Zobaczysz przykładowe odpowiedzi w zakładce **Rozmowy**. Demo korzysta z przygotowanych danych, oceny dopasowania i odpowiedzi. Nie wymaga kont ani kluczy.

Serwer przeznaczony jest dla jednej osoby na zaufanym komputerze. Pozostaw go pod adresem zwrotnym i z jednym procesem. Panel nie ma logowania. Zatrzymasz go przez Ctrl+C.

## Wyszukiwanie prawdziwych ogłoszeń

Skopiuj szablon do prywatnego pliku i uzupełnij go lokalnie. Jeśli masz już plik `.env`, zachowaj jego zawartość.

```sh
test -f .env || cp .env.example .env
chmod 600 .env
```

| Ustawienie | Co wpisać |
| --- | --- |
| `SEARCH_MODE` | `live` dla ofert z rynku, `demo` dla danych fikcyjnych |
| `ANTHROPIC_API_KEY` | Klucz [Claude API](https://console.anthropic.com/) do interpretacji opisu, oceny i opracowywania rozmów |
| `CLAUDE_MODEL` | Domyślnie `claude-haiku-5-5`. Wybrany model musi obsługiwać [ustrukturyzowane odpowiedzi JSON](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) |
| `APIFY_TOKEN` | Token [Apify](https://console.apify.com/settings/integrations) z dostępem do uruchamiania aktora i odczytu wyników |
| `LISTING_LIMIT` | Liczba najnowszych ofert na wyszukanie od 1 do 30, domyślnie 12 |
| `CALL_MODE` | Zostaw `simulate`, gdy chcesz tylko wyszukiwać i sprawdzać pytania |

Uruchom ponownie `make run` po zmianie ustawień. Zmienne środowiskowe mają pierwszeństwo przed plikiem. W formularzu możesz zmienić domyślny Szczecin, wybrać promień, ustawić budżet, metraż i liczbę pokoi. Domy, bliźniaki i szeregowce są w jednej kategorii. Dzielnice i typ zabudowy wpisz w preferencjach. Mieszkania wyszukuj osobno. Sam opis zostanie użyty dopiero po wybraniu **Uzupełnij z Claude**. Przed wyszukiwaniem sprawdź pola formularza.

Dane pochodzą od zewnętrznego dostawcy [ClearPath w Apify](https://apify.com/clearpath/otodom-scraper). Zakres i dostępność kontaktów mogą się zmieniać. Używaj źródła zgodnie z uprawnieniami i warunkami dostawcy. Jeśli zabraknie dostępnego polskiego numeru, możesz otworzyć oryginał. Pilot wyłączy telefon dla tej pozycji.

## Telefon i konfiguracja agenta

1. Na początek pozostaw `CALL_MODE=simulate`. Uzupełnij `ELEVENLABS_API_KEY` oraz `ANTHROPIC_API_KEY`. Opcjonalnie ustaw `ELEVENLABS_VOICE_ID` na głos obsługujący polski, którego możesz używać.
2. Uruchom **raz** `make agent`. Polecenie tworzy osobnego agenta [ElevenLabs](https://elevenlabs.io/docs/api-reference/agents/create/) bez wybierania numeru. Przepisz zwrócone `ELEVENLABS_AGENT_ID` do `.env`. Kolejne uruchomienie utworzy kolejnego agenta. Po błędzie najpierw sprawdź panel ElevenLabs.
3. [Zaimportuj numer Twilio do ElevenLabs](https://elevenlabs.io/docs/eleven-agents/phone-numbers/twilio-integration/native-integration) w **Channels → Telephony → Import number → From Twilio**. W `ELEVENLABS_PHONE_NUMBER_ID` wpisz identyfikator importu z ElevenLabs. Dane dostępowe Twilio podajesz w panelu dostawcy. Sprawdź możliwość wykonywania połączeń do Polski.
4. Uruchom `make check`. Odczytuje konfigurację agenta i numeru. Nie wybiera numeru ani nie testuje zasięgu, salda czy głosu. Zapewnij kluczowi dostęp do odczytu obu konfiguracji, uruchamiania połączeń i odczytu rozmów. Tworzenie agenta wymaga też prawa zapisu.
5. Ustaw `CALL_MODE=family` i `TEST_PHONE` na numer osoby, która zgodziła się na próbę. W tym trybie wyłącznie ten numer będzie odbiorcą. Uruchom ponownie aplikację. Użyj danych demonstracyjnych, żeby sprawdzić polską wymowę, przedstawienie się, odmowę i pytania bez ujawniania prawdziwego ogłoszenia.
6. W pilocie ustaw `SEARCH_MODE=live`, `CALL_MODE=pilot` oraz `BUYER_NAME` na prawdziwe imię i nazwisko kupującego. Uruchom ponownie aplikację. Wybierz aktualne ogłoszenie, sprawdź numer w oryginale i listę pytań. Potwierdź zamiar zakupu i warunki kontaktu. **Zatwierdź i zadzwoń** wysyła jedno płatne zlecenie pod numer powiązany z tym ogłoszeniem. Samo wyszukiwanie nigdy nie zleca telefonu.

Przed telefonem sprawdź, czy masz wymagane zgody i możesz przekazać dane usługodawcom. Uwzględnij [warunki ElevenAgents](https://elevenlabs.io/agents-terms) i [zasady informowania rozmówcy](https://elevenlabs.io/docs/eleven-agents/legal/disclosure-requirement). Zaznaczenie pola w panelu jest potwierdzeniem kupującego. Nie pozyskuje zgody rozmówcy.

## Co się dzieje podczas rozmowy

Agent ujawnia, że jest AI, podaje w czyim imieniu dzwoni, cel, sposób przetwarzania rozmowy i możliwość odmowy. Pyta o zgodę na kontynuowanie rozmowy. Ma zakończyć po sprzeciwie, pomyłce lub wykryciu poczty głosowej. Nie może negocjować, składać ofert ani ustalać wizyt. [Konfiguracja](home_search/voice.py) ogranicza czas do trzech minut i wyłącza nagrywanie audio w obu integracjach.

- Pozostaw otwartą zakładkę **Rozmowy**. Co siedem sekund odczytuje [status rozmowy](https://elevenlabs.io/docs/api-reference/conversations/get/). Po ponownym otwarciu panelu odczyt można wznowić. **Sprawdź wynik** ponawia odczyt i ewentualną analizę, bez kolejnego telefonu.
- Claude wyodrębnia odpowiedzi, niewiedzę i odmowy. Aplikacja pokazuje tylko cytaty znalezione w wypowiedziach rozmówcy. Brak cytatu pozostaje widoczny jako brak odpowiedzi. Zgodność tekstu cytatu nie gwarantuje prawidłowej interpretacji.
- Po wykrytym sprzeciwie aplikacja blokuje numer w całej lokalnej bazie, także dla innych ogłoszeń. Używa sygnału zakończenia, rozpoznawania typowych zwrotów i analizy Claude’a. W razie przeoczenia wybierz **Zablokuj numer**.
- Aplikacja zapisuje zlecenie przed wysłaniem go do ElevenLabs. Po przekroczeniu czasu oczekiwania lub przerwaniu wysyłki sprawdź historię w ElevenLabs i Twilio. Stan niepewny wstrzymuje następne telefony na ten numer. Nie ma automatycznych powtórek.

## Jak powstaje ranking

Claude ocenia dopasowanie i wybiera tematy z zamkniętej listy. Kod dodaje pytanie o aktualność, oblicza ocenę oraz sprawdza limity. Brakujące dane nie stanowią dowodu spełnienia warunku.

| Składnik | Punkty | Sposób liczenia |
| --- | ---: | --- |
| Dopasowanie | 0–60 | Ocena Claude’a od 0 do 100 pomnożona przez 0,6. Dzielnica jest preferencją w obrębie wybranego obszaru. |
| Cena za m² | 0–25 | Mediana daje 12,5 pkt. Cena niższa o 20% daje 25 pkt, wyższa o 20% daje 0 pkt. Minimum trzy inne ogłoszenia tego samego typu i z tej samej miejscowości o metrażu różniącym się do 30%. |
| Wiek | 0–15 | Od 15 pkt w dniu publikacji, ubywa pół punktu dziennie. Liczy się data utworzenia. |

Oznaczenie **Polecane** wymaga przynajmniej 75 pkt ogółem i 75% dopasowania, ceny za m² do mediany, wieku do 30 dni oraz znanej liczby pokoi. Brak ceny porównawczej lub daty daje zero w danym składniku. To robocza heurystyka dla ograniczonej próbki cen ofertowych. Nie wskazuje wartości transakcyjnej. Duplikaty tego samego identyfikatora są pomijane, ale różni pośrednicy mogą wystawić ten sam lokal.

## Dane i koszty

SQLite w `data/search.sqlite3` przechowuje ostatni Brief i ostatnie wyniki dla każdego źródła, historię zleceń, numery, blokady oraz krótkie cytaty z odpowiedzi. Baza nie jest szyfrowana przez aplikację. Chroń katalog i kopie zapasowe. Zachowaj listę blokad przy przenosinach. Nie publikuj pliku `.env`, bazy ani prywatnych zrzutów ekranu.

Apify otrzymuje parametry wyszukiwania. Claude otrzymuje opis potrzeb, fragmenty ogłoszeń i po rozmowie tekst do analizy. Pola kontaktowe ogłoszeń są pomijane przy ocenie, a filtr próbuje też usunąć kontakty z tekstu. Unikaj danych osobowych w preferencjach. ElevenLabs i Twilio obsługują numer i rozmowę. Pełny tekst rozmowy jest przetwarzany lokalnie tylko w pamięci. Dla dedykowanego agenta ustawiono [usunięcie transkrypcji w ElevenLabs po 30 dniach](https://elevenlabs.io/docs/eleven-agents/customization/privacy/retention). Lokalne cytaty i historia pozostają. Sprawdź odrębne zasady retencji i ustawienia kont u pozostałych dostawców.

Wyszukiwanie jest ręczne. W trybie live jedno wyszukanie uruchamia [jeden przebieg Apify](https://docs.apify.com/api/v2/actors-runs-post) z limitem kosztu 0,25 USD i analizę Claude’a partiami do ośmiu ofert. Interpretacja opisu i raport po rozmowie to oddzielne zapytania. Połączenia generują koszty ElevenLabs i Twilio. Nie ma wspólnego miesięcznego licznika w PLN. Ustaw limity i alerty u dostawców przed włączeniem płatnych funkcji.

## Weryfikacja

```sh
make test
```

Testy korzystają z lokalnego API FastAPI i podstawiają transport HTTP Claude’a, Apify i ElevenLabs. Obejmują m.in. walidację rankingu, niezależność symulacji i pilota, blokady, równoczesne zatwierdzenie, niepewny wynik połączenia i cytaty. Typy interfejsu Next.js są sprawdzane przez TypeScript.

To wersja do sprawdzenia integracji. Działanie na płatnych kontach, dostępność numerów, wyniki oceny jakości na rzeczywistych ofertach i jakość rozmów po polsku wymagają osobnych prób zgodnie z [planem projektu](droga_do_konca_projektu.md).
