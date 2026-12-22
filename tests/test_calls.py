"""When the program may phone somebody, and what it makes of the call."""

from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from conftest import Clock
from fakes import TWILIO_LINE, FakeApis, conversation

from househunt.calls import Caller, CallRefused
from househunt.config import WARSAW, Settings
from househunt.listings import Listing
from househunt.store import Outcome, Store

MakeCaller = Callable[..., Caller]

QUESTIONS = ["Ile wynosi czynsz?"]
TALK = conversation("done", ("agent", "Dzień dobry"), ("user", "Tak, aktualne"))
UNANSWERED = conversation("failed")


def flat(listing_id: str = "1", phone: str | None = "+48601000001") -> Listing:
    return Listing(
        id=listing_id, url="https://example.com", title="Mieszkanie", transaction="sale", price=540000, phone=phone
    )


def test_talks_to_the_seller_and_returns_the_transcript(apis: FakeApis, store: Store, make_caller: MakeCaller) -> None:
    apis.conversations = [conversation("initiated"), conversation("in-progress"), conversation("processing"), TALK]

    result = make_caller().call(flat(), "trzypokojowe mieszkanie", QUESTIONS)

    assert result.outcome == Outcome.TALKED
    assert result.transcript == "Asystent: Dzień dobry\nRozmówca: Tak, aktualne"
    [request] = apis.sent("POST", "/v1/convai/twilio/outbound-call")
    assert request["to_number"] == "+48601000001"
    assert request["agent_phone_number_id"] == "phnum_1"
    assert request["telephony_call_config"]["twilio_call_recording_enabled"] is False
    variables = request["conversation_initiation_client_data"]["dynamic_variables"]
    assert variables["on_behalf_of"] == "pana Jana"
    assert variables["questions"] == "1. Ile wynosi czynsz?"
    assert [call.outcome for call in store.calls_about("1")] == [Outcome.TALKED]


@pytest.mark.parametrize(
    ("moment", "reason"),
    [
        (datetime(2026, 12, 22, 8, 59), "godzinach"),
        (datetime(2026, 12, 22, 19, 0), "godzinach"),
        (datetime(2026, 12, 20, 12, 0), "niedziela"),
        (datetime(2026, 12, 24, 12, 0), "święto"),
        (datetime(2027, 1, 6, 12, 0), "święto"),
    ],
)
def test_does_not_call_at_bad_times(
    apis: FakeApis, clock: Clock, make_caller: MakeCaller, moment: datetime, reason: str
) -> None:
    clock.now = moment.replace(tzinfo=WARSAW)
    with pytest.raises(CallRefused, match=reason):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert apis.dialled == []


def test_checks_the_time_again_after_a_slow_answer_from_the_user(
    apis: FakeApis, clock: Clock, make_caller: MakeCaller
) -> None:
    def answer_in_the_evening(plan: object) -> str:
        clock.sleep(9 * 3600)
        return "601000001"

    with pytest.raises(CallRefused, match="godzinach"):
        make_caller(answer_in_the_evening).call(flat(), "mieszkanie", QUESTIONS)
    assert apis.dialled == []


def test_stops_at_the_daily_limit(apis: FakeApis, settings: Settings, clock: Clock, make_caller: MakeCaller) -> None:
    apis.conversations = [TALK]
    settings.max_calls_per_day = 2
    caller = make_caller()
    caller.call(flat("1", "+48601000001"), "mieszkanie", QUESTIONS)
    caller.call(flat("2", "+48601000002"), "mieszkanie", QUESTIONS)
    with pytest.raises(CallRefused, match="limit"):
        caller.call(flat("3", "+48601000003"), "mieszkanie", QUESTIONS)

    clock.now += timedelta(days=1)
    caller.call(flat("3", "+48601000003"), "mieszkanie", QUESTIONS)
    assert len(apis.dialled) == 3


def test_never_calls_twice_about_the_same_offer(apis: FakeApis, clock: Clock, make_caller: MakeCaller) -> None:
    apis.conversations = [TALK]
    make_caller().call(flat(), "mieszkanie", QUESTIONS)
    clock.now += timedelta(days=90)
    with pytest.raises(CallRefused, match="już się odbyła"):
        make_caller().call(flat(phone="+48601000009"), "mieszkanie", QUESTIONS)
    assert len(apis.dialled) == 1


def test_leaves_an_agent_with_many_offers_alone_for_a_month(
    apis: FakeApis, clock: Clock, make_caller: MakeCaller
) -> None:
    apis.conversations = [TALK]
    make_caller().call(flat("1"), "mieszkanie", QUESTIONS)
    clock.now += timedelta(days=29)
    with pytest.raises(CallRefused, match=r"dzwoniono już 22\.12\.2026"):
        make_caller().call(flat("2"), "mieszkanie", QUESTIONS)
    clock.now = datetime(2027, 1, 25, 12, tzinfo=WARSAW)
    make_caller().call(flat("2"), "mieszkanie", QUESTIONS)


@pytest.mark.parametrize("flag", [True, "true"])
def test_respects_a_request_not_to_call_forever(
    apis: FakeApis, clock: Clock, make_caller: MakeCaller, flag: object
) -> None:
    apis.conversations = [conversation("done", ("user", "Proszę nie dzwonić"), do_not_call=flag)]
    make_caller().call(flat("1"), "mieszkanie", QUESTIONS)
    clock.now = datetime(2028, 1, 11, 12, tzinfo=WARSAW)
    with pytest.raises(CallRefused, match="prosiła"):
        make_caller().call(flat("2"), "mieszkanie", QUESTIONS)
    assert len(apis.dialled) == 1


def test_tries_an_unanswered_number_once_more_but_later(apis: FakeApis, clock: Clock, make_caller: MakeCaller) -> None:
    apis.conversations = [UNANSWERED]
    assert make_caller().call(flat(), "mieszkanie", QUESTIONS).outcome == Outcome.NOT_REACHED
    with pytest.raises(CallRefused, match="niedawno nie odebrał"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    clock.now += timedelta(hours=4)
    make_caller().call(flat(), "mieszkanie", QUESTIONS)
    clock.now += timedelta(days=1)
    with pytest.raises(CallRefused, match="2 razy"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert len(apis.dialled) == 2


def test_does_not_bother_somebody_who_hung_up(apis: FakeApis, clock: Clock, make_caller: MakeCaller) -> None:
    apis.conversations = [conversation("done", ("agent", "Dzień dobry"))]
    assert make_caller().call(flat(), "mieszkanie", QUESTIONS).outcome == Outcome.HUNG_UP
    clock.now += timedelta(days=1)
    with pytest.raises(CallRefused, match="dzwoniono już"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert len(apis.dialled) == 1


def test_the_user_can_type_in_a_missing_number(apis: FakeApis, make_caller: MakeCaller) -> None:
    apis.conversations = [TALK]
    make_caller(lambda plan: "22 555 00 00").call(flat(phone=None), "mieszkanie", QUESTIONS)
    assert apis.dialled == ["+48225550000"]


def test_refuses_premium_numbers(apis: FakeApis, make_caller: MakeCaller) -> None:
    with pytest.raises(CallRefused, match="nie jest zwykłym"):
        make_caller(lambda plan: "700 123 456").call(flat(phone=None), "mieszkanie", QUESTIONS)
    assert apis.dialled == []


def test_calls_nobody_when_there_is_nobody_to_ask(apis: FakeApis, make_caller: MakeCaller) -> None:
    with pytest.raises(CallRefused, match="nie ma kto zatwierdzić"):
        make_caller(None).call(flat(), "mieszkanie", QUESTIONS)
    assert apis.dialled == []


def test_a_server_error_never_rings_twice(apis: FakeApis, store: Store, make_caller: MakeCaller) -> None:
    apis.dial_status = 500
    with pytest.raises(CallRefused, match="nie wiadomo"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert len(apis.dialled) == 1

    # The first call may have gone through, so the number stays off limits.
    apis.dial_status = 200
    with pytest.raises(CallRefused, match="dzwoniono już"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert [call.outcome for call in store.calls_about("1")] == [Outcome.UNKNOWN]


def test_a_call_refused_by_elevenlabs_does_not_count(apis: FakeApis, store: Store, make_caller: MakeCaller) -> None:
    apis.dial_status = 422
    with pytest.raises(CallRefused, match="nie tym razem"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert make_caller().calls_left() == 5

    apis.dial_status, apis.conversations = 200, [TALK]
    assert make_caller().call(flat(), "mieszkanie", QUESTIONS).outcome == Outcome.TALKED


def test_voicemail_is_not_a_conversation(apis: FakeApis, make_caller: MakeCaller) -> None:
    greeting = conversation("done", ("user", "Dodzwoniłeś się do Anny, zostaw wiadomość"))
    greeting["transcript"][0]["tool_results"] = [
        {
            "type": "system",
            "request_id": "1",
            "tool_name": "voicemail_detection",
            "result_value": "",
            "is_error": False,
            "tool_has_been_called": True,
        }
    ]
    apis.conversations = [greeting]
    result = make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert (result.outcome, result.note) == (Outcome.NOT_REACHED, "poczta głosowa")


@pytest.mark.parametrize("later", [conversation("initiated"), None])
def test_stops_waiting_when_nobody_answers(
    apis: FakeApis, store: Store, clock: Clock, make_caller: MakeCaller, later: dict[str, object] | None
) -> None:
    apis.conversations = [later] if later else []
    started = clock.now
    result = make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert result.note == "nikt nie odebrał"
    assert clock.now - started < timedelta(minutes=2)

    clock.now += timedelta(hours=4)
    make_caller().sync()
    assert [call.outcome for call in store.calls_about("1")] == [Outcome.NOT_REACHED]


def test_picks_up_a_result_that_arrived_after_we_stopped_waiting(
    apis: FakeApis, store: Store, make_caller: MakeCaller
) -> None:
    apis.conversations = [conversation("initiated")]
    make_caller().call(flat(), "mieszkanie", QUESTIONS)
    apis.conversations = [TALK]
    make_caller().sync()
    [call] = store.calls_about("1")
    assert call.outcome == Outcome.TALKED
    assert "Tak, aktualne" in call.transcript


def test_a_crash_while_dialling_counts_as_a_call(store: Store, clock: Clock, make_caller: MakeCaller) -> None:
    store.add_call("1", "+48601000001", clock.now)
    clock.now += timedelta(hours=2)
    make_caller().sync()
    assert [call.outcome for call in store.calls_about("1")] == [Outcome.UNKNOWN]


def test_uses_a_sip_trunk(apis: FakeApis, make_caller: MakeCaller) -> None:
    apis.lines = [TWILIO_LINE | {"provider": "sip_trunk", "livekit_stack": "standard"}]
    apis.conversations = [TALK]
    make_caller().call(flat(), "mieszkanie", QUESTIONS)
    assert len(apis.sent("POST", "/v1/convai/sip-trunk/outbound-call")) == 1


def test_asks_which_of_several_lines_to_use(apis: FakeApis, settings: Settings, make_caller: MakeCaller) -> None:
    apis.lines = [TWILIO_LINE, TWILIO_LINE | {"phone_number_id": "phnum_2"}]
    apis.conversations = [TALK]
    with pytest.raises(CallRefused, match="ELEVENLABS_PHONE_NUMBER_ID"):
        make_caller().call(flat(), "mieszkanie", QUESTIONS)
    settings.elevenlabs_phone_number_id = "phnum_2"
    make_caller().call(flat(), "mieszkanie", QUESTIONS)
    [request] = apis.sent("POST", "/v1/convai/twilio/outbound-call")
    assert request["agent_phone_number_id"] == "phnum_2"


def test_a_rehearsal_ignores_the_rules_and_leaves_no_trace(
    apis: FakeApis, store: Store, clock: Clock, make_caller: MakeCaller
) -> None:
    clock.now = datetime(2026, 12, 25, 22, tzinfo=WARSAW)
    apis.conversations = [TALK]
    assert make_caller(None).rehearse("601 000 001").outcome == Outcome.TALKED
    assert store.calls_to("+48601000001") == []
