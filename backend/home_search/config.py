"""Settings from environment variables (backend/.env in local development)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR.parent / "data"  # ignored by Git: holds phone numbers and transcripts


@dataclass(frozen=True)
class Settings:
    demo: bool = False
    db_path: Path = DATA_DIR / "home_search.db"
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-6"
    elevenlabs_api_key: str = ""
    elevenlabs_agent_id: str = ""
    elevenlabs_phone_number_id: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_llm: str = "claude-haiku-5-5"
    buyer_name: str = ""
    allow_advertiser_calls: bool = False

    def missing_for_search(self) -> list[str]:
        return [] if self.demo or self.anthropic_api_key else ["ANTHROPIC_API_KEY"]

    def missing_for_calls(self) -> list[str]:
        if self.demo:
            return []
        needed = {
            "ANTHROPIC_API_KEY": self.anthropic_api_key,
            "ELEVENLABS_API_KEY": self.elevenlabs_api_key,
            "ELEVENLABS_AGENT_ID": self.elevenlabs_agent_id,
            "ELEVENLABS_PHONE_NUMBER_ID": self.elevenlabs_phone_number_id,
            "BUYER_NAME": self.buyer_name,
        }
        return [name for name, value in needed.items() if not value]


def load_settings() -> Settings:
    load_dotenv(BACKEND_DIR / ".env")

    def text(name: str, default: str = "") -> str:
        return os.getenv(name, "").strip() or default

    demo = text("DEMO_MODE") == "1"
    return Settings(
        demo=demo,
        db_path=DATA_DIR / ("demo.db" if demo else "home_search.db"),
        anthropic_api_key=text("ANTHROPIC_API_KEY"),
        claude_model=text("CLAUDE_MODEL", Settings.claude_model),
        elevenlabs_api_key=text("ELEVENLABS_API_KEY"),
        elevenlabs_agent_id=text("ELEVENLABS_AGENT_ID"),
        elevenlabs_phone_number_id=text("ELEVENLABS_PHONE_NUMBER_ID"),
        elevenlabs_voice_id=text("ELEVENLABS_VOICE_ID"),
        elevenlabs_llm=text("ELEVENLABS_LLM", Settings.elevenlabs_llm),
        buyer_name=text("BUYER_NAME", "Anny Przykładowej" if demo else ""),
        # In demo mode nobody is phoned, so the whole flow can be tried.
        allow_advertiser_calls=demo or text("ALLOW_ADVERTISER_CALLS") == "1",
    )
