"""Settings, read from the environment or from a local .env file."""

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

WARSAW = ZoneInfo("Europe/Warsaw")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    anthropic_api_key: SecretStr
    claude_model: str = "claude-opus-5-6"

    apify_token: SecretStr
    apify_api_url: str = "https://api.apify.com"
    # One search costs at most two actor runs: the offers and the price sample.
    apify_max_usd_per_run: float = 0.5
    max_searches: int = 5

    # Calls are optional: without a key the program only searches and writes a report.
    elevenlabs_api_key: SecretStr | None = None
    elevenlabs_base_url: str = "https://api.elevenlabs.io"
    elevenlabs_phone_number_id: str | None = None
    elevenlabs_voice_id: str | None = None
    voice_llm: str = "claude-haiku-5-5"
    on_behalf_of: str | None = None

    max_calls_per_day: int = 5
    call_from: time = time(9)
    call_until: time = time(19)

    data_dir: Path = Path("data")
