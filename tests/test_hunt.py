"""Whole runs: Claude, Otodom and the phone together, and the command line around them."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from anthropic import Anthropic
from apify_client import ApifyClient
from conftest import Clock
from fakes import FakeApis, conversation, offer

from househunt.agent import hunt
from househunt.calls import Caller
from househunt.cli import main
from househunt.config import Settings
from househunt.listings import Otodom
from househunt.store import Store

SEARCH = ("search_listings", {"location": "Poznań", "max_price": 650000, "min_rooms": 3})
CALL = (
    "call_seller",
    {"listing_id": "1", "subject": "trzypokojowe mieszkanie na Jeżycach", "questions": ["Ile wynosi czynsz?"]},
)

Run = Callable[..., str]


@pytest.fixture
def run(apis: FakeApis, settings: Settings, store: Store, clock: Clock, make_caller: Callable[..., Caller]) -> Run:
    def start(caller: Caller | None = None) -> str:
        otodom = Otodom(ApifyClient("test", api_url=apis.url), settings.apify_max_usd_per_run)
        claude = Anthropic(api_key="test", base_url=apis.url)
        return hunt("3 pokoje", claude, otodom, store, caller or make_caller(), settings, now=clock)

    return start


def results(apis: FakeApis) -> list[dict[str, object]]:
    """What the tools answered, in order."""
    messages = [message for body in apis.sent("POST", "/v1/messages") for message in body["messages"]]
    blocks = [block for message in messages if isinstance(message["content"], list) for block in message["content"]]
    return [json.loads(block["content"]) for block in blocks if block["type"] == "tool_result"]


def test_searches_reads_calls_and_reports(apis: FakeApis, run: Run) -> None:
    apis.offers = [offer("2", priceExact=630000), offer("1", priceExact=540000)]
    apis.market = [offer(str(number), priceExact=600000) for number in range(10, 20)]
    apis.conversations = [conversation("done", ("agent", "Dzień dobry"), ("user", "Czynsz to 700 zł"))]
    apis.claude = [[SEARCH], [("get_listing", {"listing_id": "1"})], [CALL], "Obejrzyj Mieszkanie 1."]

    assert run() == "Obejrzyj Mieszkanie 1."

    listed, details, call = results(apis)
    assert [(row["id"], row["vs_median"], row["new"]) for row in listed["listings"]] == [
        ("1", "-10% (Jeżyce, 10 ofert)", True),
        ("2", "+5% (Jeżyce, 10 ofert)", True),
    ]
    assert details["description"] == "Słoneczne mieszkanie z balkonem."
    assert "Czynsz to 700 zł" in call["transcript"]
    assert apis.dialled == ["+48601000001"]
    # Claude never sees phone numbers, so it can neither leak nor choose them.
    assert "601" not in json.dumps(apis.sent("POST", "/v1/messages"))


def test_the_next_run_knows_what_is_new_and_what_got_cheaper(apis: FakeApis, clock: Clock, run: Run) -> None:
    apis.offers = [offer("1", priceExact=560000)]
    apis.claude = [[SEARCH], "Raport"]
    run()
    clock.sleep(24 * 3600)
    apis.offers = [offer("1", priceExact=540000), offer("2")]
    apis.claude = [[SEARCH], "Raport"]
    run()
    rows = {row["id"]: row for row in results(apis)[-1]["listings"]}
    assert (rows["1"]["new"], rows["1"]["previous_price"]) == (False, 560000)
    assert rows["2"]["new"] is True


def test_a_long_call_that_outlives_claudes_session_is_not_repeated(apis: FakeApis, run: Run) -> None:
    apis.offers = [offer("1")]
    apis.conversations = [conversation("done", ("user", "Aktualne"))]
    apis.claude = [[SEARCH], [CALL], "expired", "Raport po rozmowie"]
    assert run() == "Raport po rozmowie"
    assert len(apis.dialled) == 1
    last = apis.sent("POST", "/v1/messages")[-1]
    assert len(last["messages"]) == 5  # the whole conversation is sent again


def test_tells_claude_why_a_call_was_refused(apis: FakeApis, clock: Clock, run: Run) -> None:
    clock.sleep(10 * 3600)
    apis.offers = [offer("1")]
    apis.claude = [[SEARCH], [CALL], "Raport"]
    run()
    assert "teraz niemożliwe" in apis.sent("POST", "/v1/messages")[0]["messages"][0]["content"]
    assert results(apis)[-1] == {"called": False, "reason": "dzwonimy tylko w godzinach 09:00–19:00"}


def test_limits_paid_searches(apis: FakeApis, settings: Settings, run: Run) -> None:
    settings.max_searches = 1
    apis.claude = [[SEARCH, SEARCH], "Raport"]
    run()
    assert len(apis.sent("POST", ".*/runs")) == 2  # one search: the offers and the market sample


def test_command_line_without_calls(
    apis: FakeApis, settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("ELEVENLABS_API_KEY")
    apis.offers = [offer("1")]
    apis.claude = [[SEARCH], "# Raport"]
    assert main(["3 pokoje w Poznaniu"]) == 0
    assert capsys.readouterr().out == "# Raport\n"
    [report] = (settings.data_dir / "reports").iterdir()
    assert report.read_text(encoding="utf-8") == "# Raport\n"
    tools = apis.sent("POST", "/v1/messages")[0]["tools"]
    assert [tool["name"] for tool in tools] == ["search_listings", "get_listing"]


def test_command_line_test_call(apis: FakeApis, settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    apis.conversations = [conversation("done", ("user", "Halo?"))]
    assert main(["--test-call", "601000001"]) == 0
    assert capsys.readouterr().out == "Rozmówca: Halo?\n"


def test_command_line_names_missing_settings(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("APIFY_TOKEN")
    assert main(["3 pokoje"]) == 1
    assert "APIFY_TOKEN" in capsys.readouterr().err


def test_command_line_wants_to_know_who_is_calling(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.delenv("ON_BEHALF_OF")
    assert main(["3 pokoje"]) == 1
    assert "ON_BEHALF_OF" in capsys.readouterr().err
