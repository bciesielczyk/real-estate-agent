import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def polish_phone(value: object) -> str | None:
    digits = re.sub(r"[\s().-]", "", str(value))
    match = re.fullmatch(r"(?:(?:\+|00)?48)?([1-9][0-9]{8})", digits)
    if not match or match[1].startswith(("70", "80")):
        return None
    return "+48" + match[1]


@dataclass(frozen=True)
class Settings:
    data: Path = ROOT / "data"
    search: str = "demo"
    calls: str = "simulate"
    limit: int = 12
    model: str = "claude-haiku-5-5"
    anthropic: str = field(default="", repr=False)
    apify: str = field(default="", repr=False)
    eleven: str = field(default="", repr=False)
    agent: str = ""
    line: str = ""
    test_phone: str = field(default="", repr=False)
    buyer: str = field(default="", repr=False)

    @classmethod
    def load(cls):
        load_dotenv(ROOT / ".env")

        def env(name, default=""):
            return os.getenv(name, default).strip()

        return cls(
            search=env("SEARCH_MODE", "demo"),
            calls=env("CALL_MODE", "simulate"),
            limit=int(env("LISTING_LIMIT", "12")),
            model=env("CLAUDE_MODEL", "claude-haiku-5-5"),
            anthropic=env("ANTHROPIC_API_KEY"),
            apify=env("APIFY_TOKEN"),
            eleven=env("ELEVENLABS_API_KEY"),
            agent=env("ELEVENLABS_AGENT_ID"),
            line=env("ELEVENLABS_PHONE_NUMBER_ID"),
            test_phone=env("TEST_PHONE"),
            buyer=env("BUYER_NAME"),
        )

    def __post_init__(self):
        if self.search not in {"demo", "live"} or self.calls not in {"simulate", "family", "pilot"}:
            raise ValueError("Check SEARCH_MODE and CALL_MODE.")
        if not 1 <= self.limit <= 30:
            raise ValueError("LISTING_LIMIT must be 1–30.")
        if self.search == "live" and not (self.anthropic and self.model and self.apify):
            raise ValueError("Live search needs ANTHROPIC_API_KEY, CLAUDE_MODEL and APIFY_TOKEN.")
        if self.calls != "simulate":
            if not (
                self.eleven
                and self.anthropic
                and self.model
                and all(re.fullmatch(r"[\w-]+", x) for x in (self.agent, self.line))
            ):
                raise ValueError(
                    "Real calls require Claude and ElevenLabs keys, agent ID and phone number ID."
                )
            if self.calls == "family" and not polish_phone(self.test_phone):
                raise ValueError("Set TEST_PHONE to a consenting tester's Polish number.")
            if self.calls == "pilot" and (
                self.search != "live"
                or len(self.buyer.split()) < 2
                or not re.fullmatch(r"[^\W\d_]+(?:[ .'’\-]+[^\W\d_]+)+", self.buyer)
                or len(self.buyer) > 80
            ):
                raise ValueError(
                    "Pilot requires live search and BUYER_NAME (real first and last name)."
                )

    @property
    def caller(self):
        return self.buyer if self.calls == "pilot" else "Jan Przykładowy"

    def destination(self, listing_phone: str | None):
        if self.calls == "family":
            return polish_phone(self.test_phone)
        if self.calls == "pilot":
            return polish_phone(listing_phone)
        return "DEMO"
