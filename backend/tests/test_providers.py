"""The real SDKs against a stubbed network: what we send and how we read the reply."""
import json
from types import SimpleNamespace

import anthropic
import httpx
import httpx2  # the Anthropic SDK's HTTP library
import pytest
from elevenlabs import ElevenLabs

from home_search.claude import BLOCKED_DOMAINS, Claude, ClaudeError
from home_search.config import Settings
from home_search.models import BriefForm
from home_search.voice import ElevenLabsVoice, VoiceError, agent_config

BRIEF = BriefForm(property_types=["detached"], locations=["Szczecin"], max_price_pln=None, min_area_m2=None,
                  min_rooms=None, must_have=[], nice_to_have=[])
SETTINGS = Settings(elevenlabs_api_key="k", elevenlabs_agent_id="agent", elevenlabs_phone_number_id="pn")
URL = "https://biuro.example/oferta/1"


def draft(**changes):
    return {"url": URL, "title": "Dom", "property_type": "detached", "price_pln": 900000, "area_m2": 150, "rooms": 5,
            "location": "Szczecin", "description": "Opis", "advertiser": "Biuro", "phone": "100 000 001",
            "published_on": None, **changes}


def stub_claude(*replies):
    """Real Anthropic client; each reply is the text of one structured answer."""
    sent, queue = [], list(replies)

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json={
            "id": "msg", "type": "message", "role": "assistant", "model": "m", "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
            "content": [{"type": "text", "text": queue.pop(0)}]})

    client = anthropic.Anthropic(api_key="k", http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return Claude(client, "claude-sonnet-5-6"), sent


def test_brief_uses_structured_output_and_retries_a_bad_answer():
    claude, sent = stub_claude('{"property_types": []}', BRIEF.model_dump_json())
    assert claude.read_brief("Dom w Szczecinie") == BRIEF
    assert len(sent) == 2 and sent[0]["output_config"]["format"]["type"] == "json_schema"


def test_two_bad_answers_are_an_error():
    claude, _ = stub_claude("{}", "{}")
    with pytest.raises(ClaudeError):
        claude.read_brief("Dom w Szczecinie")


def test_pasted_listing_keeps_only_a_phone_that_is_in_the_text():
    reply = json.dumps({"listings": [draft(), draft(title="Drugi", phone="100 000 002")]})
    claude, _ = stub_claude(reply)
    first, second = claude.read_listings(f"Dom {URL} tel. 100-000-001")
    assert first.phone == "+48100000001" and second.phone is None


class Block(SimpleNamespace):
    def model_dump(self, **_):
        return dict(self.__dict__)


def stub_search(*rounds):
    sent, queue = [], list(rounds)

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def get_final_message(self):
            stop, content = queue.pop(0)
            return SimpleNamespace(stop_reason=stop, content=content, usage=None)

    def stream(**request):
        sent.append({**request, "messages": list(request["messages"])})
        return Stream()

    return Claude(SimpleNamespace(messages=SimpleNamespace(stream=stream)), "m"), sent


def fetched(text):
    return Block(type="web_fetch_tool_result", content=text)


def submit(*drafts):
    return Block(type="tool_use", id="t", name="submit_listings", input={"listings": list(drafts)})


def test_search_continues_after_a_pause_and_skips_portals():
    claude, sent = stub_search(
        ("pause_turn", [fetched(f"{URL} tel. +48 100 000 001")]), ("tool_use", [submit(draft())]))
    assert [x.phone for x in claude.find_listings(BRIEF)] == ["+48100000001"]
    assert sent[1]["messages"][-1]["role"] == "assistant"  # resent unchanged
    for tool in sent[0]["tools"][:2]:
        assert tool["blocked_domains"] == BLOCKED_DOMAINS and "otodom.pl" in BLOCKED_DOMAINS


def test_search_drops_invented_addresses_phones_and_portals():
    portal = "https://www.otodom.pl/pl/oferta/1"
    claude, _ = stub_search(("tool_use", [
        fetched(f"{URL} {portal} tel. 100 000 001"),
        submit(draft(phone="100 000 009"), draft(url="https://biuro.example/oferta/2"), draft(url=portal))]))
    found = claude.find_listings(BRIEF)
    assert [(x.url, x.phone) for x in found] == [(URL, None)]


def test_search_asks_for_the_tool_when_claude_answers_in_prose():
    claude, sent = stub_search(
        ("end_turn", [fetched(URL), Block(type="text", text="Oto oferty")]), ("tool_use", [submit(draft())]))
    assert len(claude.find_listings(BRIEF)) == 1
    assert "submit_listings" in sent[1]["messages"][-1]["content"]


def stub_voice(handler):
    client = ElevenLabs(api_key="k", httpx_client=httpx.Client(transport=httpx.MockTransport(handler)))
    return ElevenLabsVoice(client, SETTINGS)


def test_outbound_call_request():
    sent = []

    def handler(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"success": True, "message": "ok", "conversation_id": "c1", "callSid": "s"})

    assert stub_voice(handler).start_call("+48100000001", {"buyer_name": "Anny"}) == "c1"
    path, body = sent[0]
    assert path == "/v1/convai/twilio/outbound-call"
    assert body["to_number"] == "+48100000001" and body["call_recording_enabled"] is False
    assert body["conversation_initiation_client_data"]["dynamic_variables"] == {"buyer_name": "Anny"}


@pytest.mark.parametrize("failure", [500, 429, "timeout"])
def test_a_failed_dial_is_never_retried_by_the_sdk(failure):
    attempts = []

    def handler(request):
        attempts.append(1)
        if failure == "timeout":
            raise httpx.ReadTimeout("late", request=request)
        return httpx.Response(failure, json={"detail": "error"})

    with pytest.raises(VoiceError, match="sprawdź historię"):
        stub_voice(handler).start_call("+48100000001", {})
    assert len(attempts) == 1


def test_conversation_is_read_without_tool_turns():
    reply = {
        "agent_id": "a", "conversation_id": "c", "status": "done", "has_audio": False, "has_user_audio": False,
        "has_response_audio": False, "has_auxiliary_audio": False,
        "metadata": {"start_time_unix_secs": 1, "call_duration_secs": 9, "termination_reason": "end_call"},
        "transcript": [{"role": "agent", "message": "Dzień dobry", "time_in_call_secs": 0},
                       {"role": "agent", "message": None, "time_in_call_secs": 1},
                       {"role": "user", "message": "Słucham", "time_in_call_secs": 2}]}
    snapshot = stub_voice(lambda _: httpx.Response(200, json=reply)).fetch("c")
    assert snapshot.status == "done" and [t.text for t in snapshot.transcript] == ["Dzień dobry", "Słucham"]


def test_agent_speaks_polish_keeps_no_audio_and_finishes_its_notice():
    config = agent_config(SETTINGS)
    agent = config["conversation_config"]["agent"]
    assert agent["language"] == "pl" and agent["disable_first_message_interruptions"] is True
    assert config["platform_settings"]["privacy"] == {"record_voice": False, "retention_days": 30}
