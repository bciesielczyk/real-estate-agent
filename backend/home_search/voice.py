"""Phone calls through ElevenLabs Agents and a Twilio number."""
from dataclasses import dataclass, field
from typing import Literal

import httpx
from elevenlabs import ElevenLabs
from elevenlabs.core.api_error import ApiError

from .agent_prompt import FIRST_MESSAGE, SYSTEM_PROMPT
from .config import Settings
from .models import Turn

RETENTION_DAYS = 30  # Q18


class VoiceError(RuntimeError):
    """The call could not be placed or read; the message is shown to the user."""


@dataclass
class CallSnapshot:
    status: Literal["running", "done", "failed"]
    transcript: list[Turn] = field(default_factory=list)
    reason: str | None = None


def agent_config(settings: Settings) -> dict:
    """Arguments for creating or updating the ElevenLabs agent."""
    def system_tool(name: str) -> dict:
        return {"type": "system", "name": name, "params": {"system_tool_type": name}}

    tts = {"model_id": "eleven_flash_v2_5"}
    if settings.elevenlabs_voice_id:
        tts["voice_id"] = settings.elevenlabs_voice_id
    return {
        "name": "Home Search",
        "conversation_config": {
            "agent": {
                "language": "pl",
                "first_message": FIRST_MESSAGE,
                "disable_first_message_interruptions": True,  # the AI notice is always heard in full
                "prompt": {
                    "prompt": SYSTEM_PROMPT,
                    "llm": settings.elevenlabs_llm,
                    "built_in_tools": {
                        "end_call": system_tool("end_call"),
                        "voicemail_detection": system_tool("voicemail_detection"),
                    },
                },
            },
            "tts": tts,
            "turn": {"silence_end_call_timeout": 60},
            "conversation": {"max_duration_seconds": 360},
        },
        "platform_settings": {
            "privacy": {"record_voice": False, "retention_days": RETENTION_DAYS},
        },
    }


class ElevenLabsVoice:
    def __init__(self, client: ElevenLabs, settings: Settings):
        self.client, self.settings = client, settings

    def start_call(self, to_number: str, variables: dict[str, str]) -> str:
        try:
            result = self.client.conversational_ai.twilio.outbound_call(
                agent_id=self.settings.elevenlabs_agent_id,
                agent_phone_number_id=self.settings.elevenlabs_phone_number_id,
                to_number=to_number,
                call_recording_enabled=False,
                conversation_initiation_client_data={"dynamic_variables": variables},
                # The SDK retries by default. A retried request could phone the same person twice.
                request_options={"max_retries": 0, "timeout_in_seconds": 60},
            )
        except (ApiError, httpx.HTTPError) as error:
            raise VoiceError(
                f"ElevenLabs nie potwierdził połączenia ({describe(error)}). Telefon mógł mimo to wyjść: "
                "sprawdź historię rozmów w ElevenLabs, zanim spróbujesz ponownie.") from error
        if not result.success or not result.conversation_id:
            raise VoiceError(f"ElevenLabs nie zadzwonił: {result.message}")
        return result.conversation_id

    def fetch(self, conversation_id: str) -> CallSnapshot:
        try:
            data = self.client.conversational_ai.conversations.get(conversation_id)
        except (ApiError, httpx.HTTPError) as error:
            raise VoiceError(f"Nie udało się pobrać rozmowy z ElevenLabs ({describe(error)}).") from error
        turns = [Turn(role=t.role, text=t.message) for t in data.transcript if t.message]
        if data.status not in ("done", "failed"):
            return CallSnapshot("running", turns)
        return CallSnapshot(data.status, turns, data.metadata.termination_reason)


def describe(error: Exception) -> str:
    """Short reason without headers or keys."""
    return f"HTTP {error.status_code}" if isinstance(error, ApiError) else type(error).__name__
