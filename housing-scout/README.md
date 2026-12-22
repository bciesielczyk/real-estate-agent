# Mieszkania • Claude i ElevenLabs

Niezależna aplikacja w Pythonie 3.11+ do zakupu lub wynajmu mieszkań w Polsce. Wszystkie polecenia wykonuj w katalogu `housing-scout`. Wystarczy biblioteka standardowa i systemowa baza stref czasowych. Na systemach bez tej bazy doinstaluj `tzdata`.

## Najpierw demo

```bash
cd housing-scout
python3 -m scout demo
python3 -m unittest discover -s tests -v
```

Otwórz `.scout/demo.html`. Zobaczysz trzy fikcyjne oferty i przykładową notatkę z rozmowy. Demo korzysta z osobnej bazy w pamięci, nie odczytuje kluczy i nie łączy się z siecią.

## Wyszukiwanie bez telefonów

1. Skopiuj `profile.example.toml` do `profile.local.toml`. Zmień miasto, dzielnice, budżet, metraż, pokoje i preferencje. Szczecin i 700 000 zł to przykład. Dla najmu ustaw `transaction = "rent"` i podaj miesięczny budżet.
2. Ustaw w środowisku `APIFY_TOKEN` i `ANTHROPIC_API_KEY`. Opcjonalnie zmień `ANTHROPIC_MODEL` (domyślnie `claude-haiku-4-5`). Aplikacja nie wczytuje automatycznie plików `.env`.
3. Uruchom `python3 -m scout search`. Wyniki, linki, ceny za m², argumenty za ofertą i ryzyka znajdziesz w `.scout/index.html`.

### Jak powstaje ranking

- [Apify](https://docs.apify.com/api/v2/actor-run-sync-get-dataset-items-post) uruchamia zewnętrzny [moduł Clearpath dla Otodom](https://apify.com/clearpath/otodom-scraper). Zapytanie pobiera najnowsze oferty z detalami. Program sprawdza jeszcze raz kryteria, aktywność, walutę i duplikaty. Zmiana formatu danych lub ograniczenia portalu mogą wpłynąć na wyniki.
- Porównanie korzysta z co najmniej trzech **innych** ofert o tej samej liczbie pokoi, rodzaju rynku i powierzchni w granicach ±20%. Pierwszeństwo ma dzielnica, następnie miasto. Mediana dotyczy tylko przefiltrowanej próbki cen ofertowych. Brak danych jest oznaczony. W najmie sprawdź opłaty poza czynszem najmu.
- Do oceny przechodzi maksymalnie `review_limit` ofert, od najkorzystniejszej różnicy względem mediany. Przy braku porównania różnica używana do sortowania wynosi zero. Remisy rozstrzyga cena za m².
- [Claude](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) dostaje kryteria, opis i parametry mieszkania. Ocenia dopasowanie, cenę i ryzyko w skali 0–100. Wybiera do trzech pytań z listy w `scout/api.py`. Wyniki z rekomendacją trafiają na górę. Ocena jest wskazówką do sprawdzenia. Identyczną ocenę z poprzedniego wyszukania można wykorzystać ponownie, numer jest zawsze pobierany na nowo.

## Agent głosowy

1. Ustaw `ELEVENLABS_API_KEY`. Klucz powinien pozwalać na tworzenie i odczyt agentów, odczyt numerów oraz zlecanie i odczyt rozmów.
2. Jednorazowo uruchom `python3 -m scout setup-agent`. Tworzy [nowego agenta](https://elevenlabs.io/docs/api-reference/agents/create) z polskim powitaniem, Claude Haiku, narzędziem kończącym rozmowę i polami do analizy odpowiedzi. Ustaw zwrócone `ELEVENLABS_AGENT_ID` w środowisku. Kolejne uruchomienie tworzy kolejnego agenta.
3. [Zaimportuj numer Twilio do ElevenLabs](https://elevenlabs.io/docs/eleven-agents/phone-numbers/twilio-integration/native-integration) i sprawdź w Twilio uprawnienia do połączeń z Polską. W `ELEVENLABS_PHONE_NUMBER_ID` wpisz identyfikator numeru nadany przez ElevenLabs. Sam numer telefonu ani Twilio SID tu nie zadziałają.
4. Uruchom `python3 -m scout check-voice`. Polecenie odczytuje konfigurację bez telefonu. Przetestuj rozmowę w podglądzie ElevenLabs. Przed połączeniem aplikacja ponownie sprawdza m.in. skrypt, dostawcę numeru i wyłączenie nagrywania głosu.

### Kiedy aplikacja może zadzwonić

Domyślnie telefony są wyłączone. Przed użyciem sprawdź uprawnienia do wykorzystania ofert i wymagane zgody na połączenia AI oraz przetwarzanie danych. Sam numer w ogłoszeniu nie potwierdza zgody. Zachowaj potwierdzenia poza repozytorium. Zobacz [zasady ElevenAgents, sekcje 3.5 i 3.6](https://elevenlabs.io/agents-terms).

W sekcji `[calls]` ustaw `caller` na prawdziwą nazwę osoby lub podmiotu, który agent przedstawia w pierwszym zdaniu, i `enabled = true`. Wybierz zakres kontaktu.

| Wartość `scope` | Dopuszczone kontakty |
| --- | --- |
| `"numbers"` | Tylko numery, które występują w ogłoszeniu i na Twojej liście `authorized_numbers`. Pusta lista blokuje wszystkie połączenia. |
| `"authorized_search"` | Nowe numery z pasujących ogłoszeń bez przepisywania ich do profilu. Wybierz tylko wtedy, gdy masz uprawnienia i wymagane zgody dla całego zakresu wyszukiwania. W tym trybie `authorized_numbers` musi pozostać puste. |

| Polecenie | Efekt |
| --- | --- |
| `python3 -m scout call ID` | Lokalny podgląd numeru i pytań dla ID z raportu. |
| `python3 -m scout call ID --live` | Płatna próba połączenia z wybraną ofertą po sprawdzeniu warunków. |
| `python3 -m scout search --call-best` | Nowe wyszukiwanie i najwyżej jeden telefon do najlepszej kwalifikującej się oferty. |
| `python3 -m scout sync` | Pobranie wyników oczekujących rozmów i odświeżenie raportu. Powtórz po kilku minutach, jeśli analiza trwa. |
| `python3 -m scout report` | Odtworzenie raportu z lokalnej bazy bez sieci. |

Obie ścieżki [połączenia](https://elevenlabs.io/docs/api-reference/integrations/twilio/outbound-call) wymagają rekomendacji Claude i wyniku co najmniej `min_score` (przykładowo 80). Działają między 09:00 a 19:00 czasu polskiego na rankingu do godziny. Obowiązuje `daily_limit` (przykładowo 2). Aplikacja pomija oferty bez pełnego polskiego numeru w polu kontaktowym i rozpoznane zakazy kontaktu. Nie pobiera numerów z opisu. Model nie może wpisać własnego numeru ani dowolnego tekstu do scenariusza.

Agent przedstawia się jako AI, informuje o zapisie tekstu i prosi o zgodę na rozmowę. Sprawdza aktualność, pyta np. o opłaty, remonty lub parking i kończy po maksymalnie trzech minutach. Nie rezerwuje mieszkań. [Wyniki analizy](https://elevenlabs.io/docs/api-reference/conversations/get) obejmują dostępność, koszty, szczegóły i nierozstrzygnięte pytania. Przy braku potwierdzonej zgody program pomija notatkę. Prośba o brak kontaktu ma osobny status.

## Powtarzanie i koszty

Przykład dla crona na jednym komputerze z trwałym dyskiem. Dostosuj ścieżkę, strefę czasową i środowisko procesu. Wyszukiwanie jest płatne. Ten przykład nie dzwoni.

```cron
0 10,16 * * 1-5 cd /opt/real-estate-agent/housing-scout && python3 -m scout search
*/10 * * * * cd /opt/real-estate-agent/housing-scout && python3 -m scout sync
```

Aby włączyć automatyczny kontakt w zatwierdzonym zakresie, dodaj `--call-best` po `search`. Wcześniej skonfiguruj agenta i limity. Harmonogram nie jest instalowany przez program.

- `max_apify_usd` ogranicza koszt pojedynczego uruchomienia Apify. Claude, ElevenLabs i Twilio mają odrębne rozliczenia. Jedno wyszukanie wysyła do Claude co najwyżej `review_limit` zapytań. Jeśli Apify przekroczy limit czasu, sprawdź historię uruchomień przed ponowieniem.
- Baza `.scout/scout.sqlite3` przechowuje bieżący ranking z numerami oraz historię prób z odciskiem numeru i wynikami. Unikalność ID i numeru działa w obrębie jednej bazy, także po restarcie i przy równoległych procesach. Próba zapisywana jest przed wysłaniem żądania. Przy niepewnym wyniku sprawdź panel ElevenLabs. Program nie ponawia takiego telefonu. Usunięcie bazy kasuje również blokady kontaktów.
- Używaj prywatnego katalogu. Profil, baza i raport zawierają dane wrażliwe dla użytkownika. Nie wysyłaj ich do Git. Aplikacja usuwa typowe numery, adresy e-mail i linki z opisu przed wysłaniem do Claude, ale tekst może zawierać inne dane osobowe. Do agenta trafiają parametry mieszkania, wskazana tożsamość i pytania.
- Nagrywanie głosu jest wyłączone w konfiguracji agenta i żądaniu Twilio. Agent ma skonfigurowane usuwanie transkrypcji u dostawcy po 7 dniach. Zsynchronizuj wyniki wcześniej. Lokalnie zostają notatki bez pełnej transkrypcji. Osobno sprawdź ustawienia i retencję danych w usługach zewnętrznych.
