"""Create or update the ElevenLabs agent and list phone numbers.

Usage: uv run python -m home_search.setup_agent
"""
import sys

from elevenlabs import ElevenLabs

from .config import load_settings
from .voice import agent_config


def main() -> None:
    settings = load_settings()
    if not settings.elevenlabs_api_key:
        sys.exit("Uzupełnij ELEVENLABS_API_KEY w backend/.env")
    agents = ElevenLabs(api_key=settings.elevenlabs_api_key).conversational_ai
    if settings.elevenlabs_agent_id:
        agents.agents.update(settings.elevenlabs_agent_id, **agent_config(settings))
        print("Agent zaktualizowany.")
    else:
        created = agents.agents.create(**agent_config(settings))
        print(f"Agent utworzony. Wpisz do backend/.env:\nELEVENLABS_AGENT_ID={created.agent_id}")

    numbers = agents.phone_numbers.list()
    if not numbers:
        print("Brak numerów. Dodaj numer z Twilio w ElevenLabs (Agents > Phone Numbers) i uruchom ponownie.")
    for number in numbers:
        print(f"ELEVENLABS_PHONE_NUMBER_ID={number.phone_number_id}   # {number.label}")


if __name__ == "__main__":
    main()
