import sqlite3

import pytest
from fastapi.testclient import TestClient

from home_search.claude import ClaudeError
from home_search.main import create_app

from .conftest import FAMILY


def approve(api, call):
    return api.post(f"/api/calls/{call['id']}/approve")


def sync(api, call):
    return api.post(f"/api/calls/{call['id']}/sync")


def test_nothing_is_dialled_before_approval(api, voice, family_call):
    assert family_call["status"] == "pending_approval" and voice.dialled == []
    assert approve(api, family_call).json()["status"] == "in_progress"
    number, variables = voice.dialled[0]
    assert number == FAMILY
    assert variables["buyer_name"] == "Anny Przykładowej" and variables["questions"].startswith("1. ")


def test_opening_names_ai_the_buyer_and_the_reason(family_call):
    opening = family_call["opening"]
    assert "asystent głosowy AI" in opening and "w imieniu Anny Przykładowej" in opening
    assert "w sprawie ogłoszenia: bliźniak, Szczecin, Warszewo" in opening and "{{" not in opening


def test_double_approval_dials_once(api, voice, family_call):
    approve(api, family_call)
    assert approve(api, family_call).status_code == 409
    assert len(voice.dialled) == 1


def test_rejected_call_cannot_be_approved(api, voice, family_call):
    assert api.post(f"/api/calls/{family_call['id']}/reject").json()["status"] == "rejected"
    assert approve(api, family_call).status_code == 409 and voice.dialled == []


def test_questions_can_be_edited_only_before_approval(api, voice, family_call):
    url = f"/api/calls/{family_call['id']}/questions"
    assert api.put(url, json={"questions": ["Czy  jest\npiwnica?"]}).json()["questions"] == ["Czy jest piwnica?"]
    approve(api, family_call)
    assert voice.dialled[0][1]["questions"] == "1. Czy jest piwnica?"
    assert api.put(url, json={"questions": ["Inne?"]}).status_code == 409


def test_advertisers_are_off_until_switched_on(api, settings, claude, voice, listings):
    body = {"listing_id": listings[0]["id"], "callee": "advertiser"}
    assert api.post("/api/calls", json=body).status_code == 409

    settings_on = settings.__class__(**{**settings.__dict__, "allow_advertiser_calls": True})
    on = TestClient(create_app(settings_on, claude, voice))
    call = on.post("/api/calls", json=body).json()
    assert call["phone"] == listings[0]["phone"]
    assert approve(api, call).status_code == 409 and voice.dialled == []  # the switch is checked again at approval
    assert approve(on, call).status_code == 200


def test_advertiser_number_cannot_pass_as_family(api, listings):
    body = {"listing_id": listings[0]["id"], "callee": "family", "phone": listings[1]["phone"]}
    assert api.post("/api/calls", json=body).status_code == 409


@pytest.mark.parametrize("phone", [None, "", "123", "701 234 567", "801 234 567", "+49 151 23456789"])
def test_unusual_numbers_are_refused(api, listings, phone):
    body = {"listing_id": listings[0]["id"], "callee": "family", "phone": phone}
    assert api.post("/api/calls", json=body).status_code == 422


def test_number_blocked_after_the_request_is_not_dialled(api, voice, family_call):
    api.post("/api/blocklist", json={"phone": FAMILY})
    assert approve(api, family_call).status_code == 409 and voice.dialled == []


def test_facts_have_status_and_checked_quote(api, voice, family_call):
    approve(api, family_call)
    assert sync(api, family_call).json()["status"] == "in_progress"
    voice.says("Dobrze.", "Tak, jak najbardziej aktualne.", "O tym wolałabym porozmawiać już z kupującym.")
    call = sync(api, family_call).json()
    facts = {fact["question"]: fact for fact in call["facts"]}
    assert call["status"] == "done"
    assert facts["Czy ogłoszenie jest nadal aktualne?"]["status"] == "answered"
    assert facts["Czy ogłoszenie jest nadal aktualne?"]["quote_verified"] is True
    assert facts["Czy cena obejmuje garaż?"]["status"] == "refused"
    assert facts["Od kiedy nieruchomość jest dostępna?"]["status"] == "unknown"


def test_invented_quote_is_marked(api, voice, claude, family_call):
    original = claude.analyse_call

    def with_invented_quote(questions, transcript):
        result = original(questions, transcript)
        result.facts[0].quote = "Zdecydowanie tak"
        return result

    claude.analyse_call = with_invented_quote
    approve(api, family_call)
    voice.says("Tak, jak najbardziej aktualne.")
    assert sync(api, family_call).json()["facts"][0]["quote_verified"] is False


@pytest.mark.parametrize("words", [
    "Proszę nie dzwonić.", "proszę więcej do mnie nie dzwonić", "Niech pan już nie dzwoni", "Nie dzwońcie tu więcej!",
    "Nie życzę sobie takich telefonów.", "Proszę usunąć mój numer z bazy.",
])
def test_objection_blocks_the_number_even_if_claude_fails(api, voice, claude, listings, family_call, words):
    def broken(*_):
        raise ClaudeError("awaria")

    claude.analyse_call = broken
    approve(api, family_call)
    voice.says(words)
    assert sync(api, family_call).status_code == 502
    assert [x["phone"] for x in api.get("/api/blocklist").json()] == [FAMILY]
    again = {"listing_id": listings[1]["id"], "callee": "family", "phone": FAMILY}
    assert api.post("/api/calls", json=again).status_code == 409


@pytest.mark.parametrize("words", ["Nie, proszę dzwonić śmiało.", "Nie mogę teraz, proszę zadzwonić później.",
                                   "Nikt jeszcze nie dzwonił w tej sprawie."])
def test_ordinary_answers_are_not_objections(api, voice, family_call, words):
    approve(api, family_call)
    voice.says(words)
    assert sync(api, family_call).json()["opted_out"] is False


def test_failed_analysis_is_retried_from_the_saved_transcript(api, voice, claude, family_call):
    original, attempts = claude.analyse_call, []

    def fails_once(*args):
        attempts.append(1)
        if len(attempts) == 1:
            raise ClaudeError("awaria")
        return original(*args)

    claude.analyse_call = fails_once
    approve(api, family_call)
    voice.says("Tak, jak najbardziej aktualne.")
    assert sync(api, family_call).status_code == 502
    voice.fetch = None  # must not be needed again
    assert sync(api, family_call).json()["status"] == "done"


def test_unconfirmed_dialling_is_not_repeated(api, voice, family_call):
    voice.fail = True
    assert approve(api, family_call).status_code == 502
    voice.fail = False
    assert approve(api, family_call).status_code == 409 and len(voice.dialled) == 1
    assert api.get("/api/calls").json()[0]["status"] == "failed"


@pytest.mark.parametrize("status,expected", [("done", "no_answer"), ("failed", "failed")])
def test_unanswered_call_ends_without_facts(api, voice, family_call, status, expected):
    approve(api, family_call)
    voice.says(status=status)
    call = sync(api, family_call).json()
    assert call["status"] == expected and call["facts"] == []


def test_transcript_goes_after_30_days_and_facts_stay(api, voice, settings, family_call):
    approve(api, family_call)
    voice.says("Tak, jak najbardziej aktualne.")
    assert sync(api, family_call).json()["transcript"]
    with sqlite3.connect(settings.db_path) as db:
        db.execute("UPDATE calls SET ended_at = '2020-01-01T00:00:00+00:00'")
    call = api.get("/api/calls").json()[0]
    assert call["transcript"] is None and call["facts"][0]["quote"] == "Tak, jak najbardziej aktualne."


def test_only_family_numbers_can_leave_the_block_list(api, voice, family_call):
    approve(api, family_call)
    voice.says("Proszę nie dzwonić.")
    sync(api, family_call)
    assert api.delete(f"/api/blocklist/{FAMILY}").json() == []
    api.post("/api/blocklist", json={"phone": "10 000 00 01"})
    assert api.delete("/api/blocklist/+48100000001").status_code == 409


def test_crash_while_dialling_is_reported(api, settings, claude, voice, family_call):
    with sqlite3.connect(settings.db_path) as db:
        db.execute("UPDATE calls SET status = 'dialing'")
    restarted = TestClient(create_app(settings, claude, voice))
    call = restarted.get("/api/calls").json()[0]
    assert call["status"] == "failed" and "ElevenLabs" in call["error"]


def test_other_websites_cannot_approve_calls(api, voice, family_call):
    response = api.post(f"/api/calls/{family_call['id']}/approve", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403 and voice.dialled == []


def test_missing_keys_are_named(tmp_path, claude, voice):
    from home_search.config import Settings
    api = TestClient(create_app(Settings(db_path=tmp_path / "x.db"), claude, voice))
    response = api.post("/api/briefs", json={"description": "Dom z ogrodem"})
    assert response.status_code == 503 and "ANTHROPIC_API_KEY" in response.json()["detail"]
