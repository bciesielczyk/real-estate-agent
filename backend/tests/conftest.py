import pytest
from fastapi.testclient import TestClient

from home_search.config import Settings
from home_search.demo import DemoClaude
from home_search.main import create_app
from home_search.models import Turn
from home_search.voice import CallSnapshot, VoiceError

FAMILY = "+48100000099"


class FakeVoice:
    """Records calls instead of placing them."""

    def __init__(self):
        self.dialled, self.snapshot, self.fail = [], CallSnapshot("running"), False

    def start_call(self, to_number, variables):
        self.dialled.append((to_number, variables))
        if self.fail:
            raise VoiceError("brak potwierdzenia")
        return "conv-1"

    def fetch(self, conversation_id):
        return self.snapshot

    def says(self, *texts, status="done"):
        self.snapshot = CallSnapshot(status, [Turn(role="user", text=t) for t in texts])


@pytest.fixture
def voice():
    return FakeVoice()


@pytest.fixture
def claude():
    return DemoClaude()


@pytest.fixture
def settings(tmp_path):
    return Settings(
        db_path=tmp_path / "test.db", anthropic_api_key="x", elevenlabs_api_key="x", elevenlabs_agent_id="x",
        elevenlabs_phone_number_id="x", buyer_name="Anny Przykładowej")


@pytest.fixture
def api(settings, claude, voice):
    return TestClient(create_app(settings, claude, voice))


@pytest.fixture
def brief(api):
    """A confirmed Brief with Listings already found and scored."""
    created = api.post("/api/briefs", json={"description": "Dom z ogrodem do 1,2 mln, okolice Szczecina"}).json()
    api.post(f"/api/briefs/{created['id']}/confirm")
    api.post(f"/api/briefs/{created['id']}/search")
    return created


@pytest.fixture
def listings(api, brief):
    return api.get(f"/api/briefs/{brief['id']}/listings").json()


@pytest.fixture
def family_call(api, listings):
    body = {"listing_id": listings[0]["id"], "callee": "family", "phone": FAMILY}
    return api.post("/api/calls", json=body).json()
