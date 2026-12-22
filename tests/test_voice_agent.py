"""The script and the settings of the ElevenLabs agent."""

import re

from elevenlabs import ElevenLabs
from fakes import FakeApis
from pydantic import BaseModel

from househunt.calls import CallPlan
from househunt.config import Settings
from househunt.listings import Listing
from househunt.store import Store
from househunt.voice_agent import EXAMPLE_VARIABLES, FIRST_MESSAGE, PROMPT, agent_config, ensure_agent, opening

LISTING = Listing(id="1", url="https://example.com", title="Mieszkanie", transaction="sale")


def test_says_that_it_is_an_ai_before_anything_else() -> None:
    variables = CallPlan(LISTING, "mieszkanie na Jeżycach", ["Ile wynosi czynsz?"], "pana Jana").variables
    assert opening(variables) == (
        "Dzień dobry, mówi asystent głosowy, czyli sztuczna inteligencja. "
        "Dzwonię w imieniu pana Jana w sprawie ogłoszenia: mieszkanie na Jeżycach. "
        "Czy mogę zadać kilka krótkich pytań?"
    )


def test_every_variable_in_the_script_gets_a_value() -> None:
    used = set(re.findall(r"{{(\w+)}}", FIRST_MESSAGE + PROMPT))
    assert used == CallPlan(LISTING, "", [], "").variables.keys() == EXAMPLE_VARIABLES.keys()


def test_uses_only_settings_that_the_sdk_knows(settings: Settings) -> None:
    """The SDK silently accepts unknown fields, so a typo would switch a setting off."""
    settings.elevenlabs_voice_id = "voice"
    for config in agent_config(settings):
        assert _unknown_fields(config) == []


def test_creates_the_agent_once_and_keeps_it_up_to_date(apis: FakeApis, settings: Settings, store: Store) -> None:
    client = ElevenLabs(api_key="test", base_url=apis.url)
    first = ensure_agent(client, store, settings)
    assert ensure_agent(client, store, settings) == first
    assert len(apis.sent("POST", "/v1/convai/agents/create")) == 1
    assert apis.sent("PATCH", ".*") == []

    settings.elevenlabs_voice_id = "voice"
    assert ensure_agent(client, store, settings) == first
    [update] = apis.sent("PATCH", ".*")
    assert update["conversation_config"]["tts"]["voice_id"] == "voice"


def test_replaces_an_agent_deleted_in_the_dashboard(apis: FakeApis, settings: Settings, store: Store) -> None:
    client = ElevenLabs(api_key="test", base_url=apis.url)
    store.set("agent_id", "deleted")
    assert ensure_agent(client, store, settings) == "agent_1"


def _unknown_fields(model: BaseModel, path: str = "") -> list[str]:
    unknown = [f"{path}{name}" for name in model.model_extra or {}]
    for name in model.model_fields_set:
        value = getattr(model, name)
        for child in value.values() if isinstance(value, dict) else [value]:
            if isinstance(child, BaseModel):
                unknown += _unknown_fields(child, f"{path}{name}.")
    return unknown
