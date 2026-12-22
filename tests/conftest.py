from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from elevenlabs import ElevenLabs
from fakes import FakeApis, serve

from househunt.calls import Caller, CallPlan, Confirm
from househunt.config import WARSAW, Settings
from househunt.store import Store

TUESDAY_NOON = datetime(2026, 12, 22, 12, 0, tzinfo=WARSAW)


class Clock:
    """Time that moves only when the code under test sleeps or a test says so."""

    def __init__(self) -> None:
        self.now = TUESDAY_NOON

    def __call__(self) -> datetime:
        return self.now

    def monotonic(self) -> float:
        return self.now.timestamp()

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def apis() -> Iterator[FakeApis]:
    with serve() as fake:
        yield fake


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(apis: FakeApis, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.chdir(tmp_path)  # so that a real .env in the repository is not read
    for name, value in {
        "ANTHROPIC_API_KEY": "test",
        "ANTHROPIC_BASE_URL": apis.url,
        "APIFY_TOKEN": "test",
        "APIFY_API_URL": apis.url,
        "ELEVENLABS_API_KEY": "test",
        "ELEVENLABS_BASE_URL": apis.url,
        "ON_BEHALF_OF": "pana Jana",
        "DATA_DIR": str(tmp_path / "data"),
    }.items():
        monkeypatch.setenv(name, value)
    return Settings()


@pytest.fixture
def store(settings: Settings) -> Store:
    return Store(settings.data_dir / "househunt.db")


@pytest.fixture
def make_caller(apis: FakeApis, settings: Settings, store: Store, clock: Clock) -> Callable[..., Caller]:
    def make(confirm: Confirm | None = agree) -> Caller:
        client = ElevenLabs(api_key="test", base_url=apis.url)
        return Caller(client, store, settings, confirm, now=clock, clock=clock.monotonic, sleep=clock.sleep)

    return make


def agree(plan: CallPlan) -> str:
    assert plan.listing.phone is not None
    return plan.listing.phone
