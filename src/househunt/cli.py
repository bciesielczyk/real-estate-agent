"""The command line: starts a hunt, asks before each call and saves the report."""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime

from anthropic import Anthropic, APIError
from apify_client import ApifyClient
from elevenlabs import ElevenLabs
from elevenlabs.core.api_error import ApiError
from pydantic import ValidationError

from househunt.agent import hunt
from househunt.calls import Caller, CallPlan, CallRefused, Confirm, describe_error
from househunt.config import WARSAW, Settings
from househunt.listings import Otodom
from househunt.store import Store
from househunt.voice_agent import opening


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="househunt",
        description="Claude szuka dobrych ofert mieszkań i dzwoni do ogłoszeniodawców przez ElevenLabs Agents.",
    )
    parser.add_argument("brief", nargs="?", help="czego szukasz, np. „3 pokoje w Poznaniu do 650 tys., balkon”")
    parser.add_argument("--auto", action="store_true", help="dzwoń bez pytania o zgodę przed każdym telefonem")
    parser.add_argument("--test-call", metavar="NUMER", help="zadzwoń na próbę na własny numer")
    args = parser.parse_args(argv)
    if not args.brief and not args.test_call:
        parser.error("podaj opis mieszkania albo --test-call NUMER")

    try:
        settings = Settings()
    except ValidationError as error:
        missing = ", ".join(str(problem["loc"][0]).upper() for problem in error.errors() if problem["loc"])
        return _fail(f"uzupełnij ustawienia w pliku .env: {missing or error}")

    store = Store(settings.data_dir / "househunt.db")
    try:
        caller = _caller(settings, store, _choose_confirm(auto=args.auto))
        if args.test_call:
            return _test_call(caller, args.test_call)
        if caller:
            caller.sync()
        report = hunt(
            args.brief,
            Anthropic(api_key=settings.anthropic_api_key.get_secret_value()),
            Otodom(
                ApifyClient(settings.apify_token.get_secret_value(), api_url=settings.apify_api_url),
                settings.apify_max_usd_per_run,
            ),
            store,
            caller,
            settings,
        )
    except CallRefused as refusal:
        return _fail(str(refusal))
    except APIError as error:
        return _fail(f"Claude API zgłosiło błąd: {error}")
    except ApiError as error:
        return _fail(f"ElevenLabs zgłosiło błąd: {describe_error(error)}")
    except KeyboardInterrupt:
        return _fail("przerwano. Wynik rozpoczętej rozmowy pobierze następne uruchomienie")

    path = settings.data_dir / "reports" / f"{datetime.now(WARSAW):%Y-%m-%d-%H%M%S}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{report}\n", encoding="utf-8")
    print(file=sys.stderr)
    print(report)
    print(f"\n💾 {path}", file=sys.stderr)
    return 0


def _caller(settings: Settings, store: Store, confirm: Confirm | None) -> Caller | None:
    if settings.elevenlabs_api_key is None:
        return None
    if settings.on_behalf_of is None:
        raise CallRefused("ustaw ON_BEHALF_OF w pliku .env, żeby asystent mówił, w czyim imieniu dzwoni")
    client = ElevenLabs(api_key=settings.elevenlabs_api_key.get_secret_value(), base_url=settings.elevenlabs_base_url)
    return Caller(client, store, settings, confirm)


def _test_call(caller: Caller | None, number: str) -> int:
    if caller is None:
        return _fail("ustaw ELEVENLABS_API_KEY w pliku .env")
    print("📞 Dzwonię na próbę. Odbierz i zagraj sprzedającego.", file=sys.stderr)
    result = caller.rehearse(number)
    print(result.transcript or result.note)
    return 0


def _choose_confirm(*, auto: bool) -> Confirm | None:
    if auto:
        return _use_listed_number
    return _ask if sys.stdin.isatty() else None


def _use_listed_number(plan: CallPlan) -> str:
    if plan.listing.phone is None:
        raise CallRefused("w ogłoszeniu nie ma numeru telefonu")
    return plan.listing.phone


def _ask(plan: CallPlan) -> str:
    """Show who will be called and what they will hear, and let the user decide."""
    listing = plan.listing
    questions = "\n".join(f"  {number}. {question}" for number, question in enumerate(plan.questions, 1))
    price = f"{listing.price:,} zł".replace(",", " ") if listing.price else "cena ukryta"
    print(f"\n{listing.title} ({price})\n{listing.url}\n\n„{opening(plan.variables)}”\n{questions}\n", file=sys.stderr)
    if listing.phone:
        if _prompt(f"Zadzwonić na {listing.phone}? [t/N] ").lower() in ("t", "tak"):
            return listing.phone
    elif entered := _prompt("Ogłoszenie nie podaje numeru. Wklej go ze strony albo naciśnij Enter: "):
        return entered
    raise CallRefused("użytkownik nie zgodził się na ten telefon")


def _prompt(question: str) -> str:
    """Like input(), but on stderr, so that the report on stdout can be redirected to a file."""
    print(question, end="", file=sys.stderr, flush=True)
    try:
        return input().strip()
    except EOFError:
        return ""


def _fail(message: str) -> int:
    print(f"househunt: {message}", file=sys.stderr)
    return 1
