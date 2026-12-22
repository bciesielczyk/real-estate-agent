"""Run from housing-scout with python3 -m scout."""

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import api, demo, pipeline, report, voice
from .market import Profile, ScoutError

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".scout"


def arguments(argv):
    parser = argparse.ArgumentParser(
        prog="python3 -m scout", description="Wyszukiwanie i ocena mieszkań z opcjonalnym kontaktem."
    )
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("demo", help="fikcyjny raport bez sieci")
    sub.add_parser("setup-agent", help="utwórz nowego agenta ElevenLabs bez dzwonienia")
    sub.add_parser("check-voice", help="sprawdź ustawienia agenta i numer Twilio bez dzwonienia")
    search = sub.add_parser("search", help="pobierz i oceń oferty przez API")
    search.add_argument("--call-best", action="store_true",
                        help="zleć jedno płatne połączenie do najlepszej dopuszczonej oferty")
    call = sub.add_parser("call", help="pokaż szczegóły oferty i pytania")
    call.add_argument("id", help="ID z bieżącego rankingu")
    call.add_argument("--live", action="store_true", help="zleć płatne połączenie do tej oferty")
    sub.add_parser("sync", help="pobierz wyniki z ElevenLabs i zaktualizuj raport")
    sub.add_parser("report", help="odśwież raport z lokalnej bazy")
    return parser.parse_args(argv)


def execute(args, db):
    if args.action == "sync":
        errors = pipeline.sync(db)
        if errors:
            raise ScoutError("\n".join(errors))
        return
    if args.action == "report":
        return
    profile = Profile.read(ROOT / "profile.local.toml")
    if args.action == "search":
        if args.call_best and not profile.calls.enabled:
            raise ScoutError("Połączenia są wyłączone. Użyj search bez --call-best.")
        batch = pipeline.search(db, profile)
        if not args.call_best:
            return
        called = pipeline.place_call(db, profile, batch)
    else:
        row, items = pipeline.current(db)
        item = next((i for i in items if i["id"] == args.id), None)
        if item is None:
            raise ScoutError("Brak oferty w aktualnym rankingu.")
        if not args.live:
            print(report.headline(item), item["url"], item["contact"] or "Brak numeru", sep="\n")
            for key in item["topics"]:
                print("•", api.QUESTIONS[key])
            print(pipeline.eligible(db, profile, item) or "Spełnia kryteria. Podgląd bez dzwonienia.")
            return
        called = pipeline.place_call(db, profile, row["batch"], args.id)
    if called:
        print(f"Zlecono połączenie dla #{called}. Po rozmowie uruchom python3 -m scout sync.")
    else:
        print("Brak nowej oferty spełniającej warunki kontaktu.")


def main(argv=None):
    args = arguments(argv)
    os.umask(0o077)
    try:
        if args.action == "setup-agent":
            print("Utworzono agenta. ELEVENLABS_AGENT_ID=" + voice.setup())
            return 0
        if args.action == "check-voice":
            voice.check_setup()
            print("Agent i numer Twilio rozpoznane. Nie zlecono połączenia.")
            return 0
        STATE.mkdir(exist_ok=True, mode=0o700)
        if args.action == "demo":
            demo.run(STATE / "demo.html")
            return 0
        with closing(pipeline.connect(STATE / "scout.sqlite3")) as db:
            try:
                execute(args, db)
            finally:
                if args.action != "call" or args.live:
                    report.render(db, STATE / "index.html")
        return 0
    except ScoutError as exc:
        print(f"Błąd — {exc}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error) as exc:
        print(f"Błąd lokalnych plików lub bazy — {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
