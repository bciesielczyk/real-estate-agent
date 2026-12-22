"""Phoning sellers: the rules for when a call is allowed, and the call itself.

The rules live here rather than in a prompt, so nothing written in an advert, said on the
phone or decided by Claude can get around them.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property
from typing import NoReturn

import holidays
import httpx
from elevenlabs import (
    ConversationInitiationClientDataRequestInput,
    ElevenLabs,
    GetConversationResponseModel,
    SipTrunkOutboundCallResponse,
    TelephonyCallConfigInput,
    TwilioOutboundCallResponse,
)
from elevenlabs.conversational_ai.phone_numbers.types import (
    PhoneNumbersListResponseItem_SipTrunk,
    PhoneNumbersListResponseItem_Twilio,
)
from elevenlabs.core.api_error import ApiError

from househunt.config import WARSAW, Settings
from househunt.listings import Listing, dialable_number
from househunt.store import Call, Outcome, Store
from househunt.voice_agent import EXAMPLE_VARIABLES, MAX_CALL_SECONDS, ensure_agent

RING_SECONDS = 45
POLL_SECONDS = 3.0
STOP_WAITING_FOR_ANSWER = RING_SECONDS + 45
STOP_WAITING_FOR_RESULT = RING_SECONDS + MAX_CALL_SECONDS + 120

RECONTACT_AFTER = timedelta(days=30)
RETRY_AFTER = timedelta(hours=3)
MAX_UNANSWERED = 2

POLISH_HOLIDAYS = holidays.country_holidays("PL")

Line = PhoneNumbersListResponseItem_Twilio | PhoneNumbersListResponseItem_SipTrunk


class CallRefused(Exception):
    """The call was not made. The message says why, in Polish, for Claude and for the user."""


@dataclass(frozen=True)
class CallPlan:
    listing: Listing
    subject: str
    questions: list[str]
    on_behalf_of: str

    @property
    def variables(self) -> dict[str, str]:
        return {
            "on_behalf_of": self.on_behalf_of,
            "subject": self.subject,
            "facts": _facts(self.listing),
            "questions": "\n".join(f"{number}. {text}" for number, text in enumerate(self.questions, 1)),
        }


@dataclass(frozen=True)
class CallResult:
    outcome: Outcome
    note: str = ""
    transcript: str = ""
    do_not_call: bool = False


# Shows the plan to the user and returns the number to dial, or raises CallRefused.
Confirm = Callable[[CallPlan], str]


class Caller:
    def __init__(
        self,
        client: ElevenLabs,
        store: Store,
        settings: Settings,
        confirm: Confirm | None,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(WARSAW),
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._api = client.conversational_ai
        self._store = store
        self._settings = settings
        self._confirm = confirm
        self._now = now
        self._clock = clock
        self._sleep = sleep

    def unavailable(self) -> str | None:
        """Why nobody can be called right now, or None if calls are possible."""
        if self._confirm is None:
            return "program działa bez terminala i bez --auto, więc nie ma kto zatwierdzić telefonu"
        now = self._now().astimezone(WARSAW)
        if now.weekday() == 6 or now.date() in POLISH_HOLIDAYS:
            return "jest niedziela lub święto"
        start, end = self._settings.call_from, self._settings.call_until
        if not start <= now.time() < end:
            return f"dzwonimy tylko w godzinach {start:%H:%M}–{end:%H:%M}"
        if self.calls_left() <= 0:
            return f"wykorzystano dzienny limit telefonów ({self._settings.max_calls_per_day})"
        return None

    def calls_left(self) -> int:
        midnight = self._now().astimezone(WARSAW).replace(hour=0, minute=0, second=0, microsecond=0)
        made = [call for call in self._store.calls_since(midnight) if call.outcome != Outcome.NOT_PLACED]
        return self._settings.max_calls_per_day - len(made)

    def call(self, listing: Listing, subject: str, questions: list[str]) -> CallResult:
        """Phone the seller and wait for the conversation to end. Raises CallRefused if not allowed."""
        if reason := self.unavailable():
            raise CallRefused(reason)
        if any(call.outcome == Outcome.TALKED for call in self._store.calls_about(listing.id)):
            raise CallRefused("rozmowa o tej ofercie już się odbyła")
        if listing.phone:
            self._check_number(listing.phone)

        assert self._confirm is not None and self._settings.on_behalf_of is not None
        plan = CallPlan(listing, subject, questions, self._settings.on_behalf_of)
        entered = self._confirm(plan)
        phone = dialable_number(entered)
        if phone is None:
            raise CallRefused(f"{entered} nie jest zwykłym polskim numerem telefonu")
        self._check_number(phone)
        # The user may have answered an hour later, when it is already too late to call.
        if reason := self.unavailable():
            raise CallRefused(reason)
        self._prepare()

        call_id = self._store.add_call(listing.id, phone, self._now())
        try:
            conversation_id = self._dial(phone, plan.variables)
        except ApiError as error:
            if error.status_code is not None and error.status_code < 500:
                self._store.finish_call(call_id, Outcome.NOT_PLACED, note=describe_error(error))
                raise CallRefused(f"ElevenLabs odrzuciło połączenie: {describe_error(error)}") from error
            self._lose_track(call_id, error)
        except httpx.HTTPError as error:
            self._lose_track(call_id, error)
        self._store.set_conversation(call_id, conversation_id)

        result = self._wait(conversation_id)
        self._record(call_id, result)
        return result

    def rehearse(self, phone: str) -> CallResult:
        """Phone the user with an example offer, so that they hear what sellers will hear."""
        number = dialable_number(phone)
        if number is None:
            raise CallRefused(f"{phone} nie jest zwykłym polskim numerem telefonu")
        self._prepare()
        variables = EXAMPLE_VARIABLES | {"on_behalf_of": self._settings.on_behalf_of or ""}
        return self._wait(self._dial(number, variables))

    def sync(self) -> None:
        """Collect the results of calls that an earlier run did not wait for."""
        for call in self._store.pending_calls():
            conversation = self._conversation(call.conversation_id) if call.conversation_id else None
            if conversation and conversation.status in ("done", "failed"):
                self._record(call.id, read_result(conversation))
            elif self._now() - call.started_at > timedelta(hours=1):
                rang_out = call.conversation_id and not _connected(conversation)
                outcome = Outcome.NOT_REACHED if rang_out else Outcome.UNKNOWN
                self._store.finish_call(call.id, outcome, note="brak wyniku w ElevenLabs")

    def _check_number(self, phone: str) -> None:
        calls = [call for call in self._store.calls_to(phone) if call.outcome != Outcome.NOT_PLACED]
        if any(call.do_not_call for call in calls):
            raise CallRefused("ta osoba prosiła, żeby do niej nie dzwonić")
        recent = [call for call in calls if self._now() - call.started_at < RECONTACT_AFTER]
        unanswered = [call for call in recent if call.outcome == Outcome.NOT_REACHED]
        # Hanging up or an unknown result counts as contact: better one call too few.
        if len(recent) > len(unanswered):
            raise CallRefused(f"pod ten numer dzwoniono już {_day(recent[-1])}")
        if len(unanswered) >= MAX_UNANSWERED:
            raise CallRefused(f"ten numer nie odebrał już {len(unanswered)} razy")
        if unanswered and self._now() - unanswered[-1].started_at < RETRY_AFTER:
            raise CallRefused("ten numer niedawno nie odebrał, spróbuj za kilka godzin")

    def _prepare(self) -> None:
        """Set up everything that a call needs, so that mistakes show before any phone rings."""
        try:
            _ = self._agent_id, self._line
        except ApiError as error:
            raise CallRefused(f"ElevenLabs zgłosiło błąd: {describe_error(error)}") from error

    @cached_property
    def _agent_id(self) -> str:
        return ensure_agent(self._client, self._store, self._settings)

    @cached_property
    def _line(self) -> Line:
        """The number that we call from."""
        lines = [
            line
            for line in self._api.phone_numbers.list()
            if isinstance(line, Line) and line.supports_outbound is not False
        ]
        if wanted := self._settings.elevenlabs_phone_number_id:
            lines = [line for line in lines if line.phone_number_id == wanted]
        if not lines:
            raise CallRefused("w ElevenLabs nie ma numeru, z którego można dzwonić (Agents → Phone Numbers)")
        if len(lines) > 1:
            found = ", ".join(f"{line.phone_number_id} ({line.phone_number})" for line in lines)
            raise CallRefused(f"ustaw ELEVENLABS_PHONE_NUMBER_ID, bo numerów jest kilka: {found}")
        return lines[0]

    def _dial(self, phone: str, variables: dict[str, str]) -> str:
        """Start the call and return its conversation id."""
        twilio = isinstance(self._line, PhoneNumbersListResponseItem_Twilio)
        outbound_call = self._api.twilio.outbound_call if twilio else self._api.sip_trunk.outbound_call
        response: TwilioOutboundCallResponse | SipTrunkOutboundCallResponse = outbound_call(
            agent_id=self._agent_id,
            agent_phone_number_id=self._line.phone_number_id,
            to_number=phone,
            conversation_initiation_client_data=ConversationInitiationClientDataRequestInput(
                dynamic_variables=variables
            ),
            telephony_call_config=TelephonyCallConfigInput(
                ringing_timeout_secs=RING_SECONDS,
                twilio_call_recording_enabled=False if twilio else None,
            ),
            # The SDK repeats requests that end in a server error. Here that could ring somebody twice.
            request_options={"max_retries": 0},
        )
        if not response.success:
            raise ApiError(status_code=400, body=response.message)
        if not response.conversation_id:
            raise ApiError(status_code=502, body="brak identyfikatora rozmowy")
        return response.conversation_id

    def _wait(self, conversation_id: str) -> CallResult:
        started = self._clock()
        while True:
            conversation = self._conversation(conversation_id)
            if conversation and conversation.status in ("done", "failed"):
                return read_result(conversation)
            waited = self._clock() - started
            # Both results stay pending: the next run asks ElevenLabs again before trusting them.
            if waited > STOP_WAITING_FOR_ANSWER and not _connected(conversation):
                return CallResult(Outcome.PENDING, note="nikt nie odebrał")
            if waited > STOP_WAITING_FOR_RESULT:
                return CallResult(Outcome.PENDING, note="rozmowa trwa za długo, wynik będzie w następnym przebiegu")
            self._sleep(POLL_SECONDS)

    def _conversation(self, conversation_id: str) -> GetConversationResponseModel | None:
        """The conversation as ElevenLabs sees it now, or None if it cannot tell at the moment."""
        try:
            conversation: GetConversationResponseModel = self._api.conversations.get(conversation_id)
            return conversation
        except ApiError as error:
            if error.status_code == 404 or (error.status_code or 500) >= 500:
                return None
            raise
        except httpx.HTTPError:
            return None

    def _record(self, call_id: int, result: CallResult) -> None:
        self._store.finish_call(
            call_id,
            result.outcome,
            note=result.note,
            transcript=result.transcript,
            do_not_call=result.do_not_call,
        )

    def _lose_track(self, call_id: int, error: Exception) -> NoReturn:
        self._store.finish_call(call_id, Outcome.UNKNOWN, note=str(error))
        raise CallRefused("nie wiadomo, czy połączenie wyszło; sprawdź historię w ElevenLabs") from error


def read_result(conversation: GetConversationResponseModel) -> CallResult:
    """Turn a finished conversation into a result."""
    turns = conversation.transcript
    if any(
        result.tool_name == "voicemail_detection" and not result.is_error
        for turn in turns
        for result in turn.tool_results or []
    ):
        return CallResult(Outcome.NOT_REACHED, note="poczta głosowa")

    error = conversation.metadata.error
    note = (error.reason if error else None) or conversation.metadata.termination_reason or ""
    if not any(turn.role == "user" and turn.message for turn in turns):
        # The assistant speaks only once somebody has picked up.
        if any(turn.message for turn in turns):
            return CallResult(Outcome.HUNG_UP, note="rozmówca odebrał, ale nic nie powiedział")
        return CallResult(Outcome.NOT_REACHED, note=note or "nikt nie odebrał")

    collected = (conversation.analysis.data_collection_results if conversation.analysis else None) or {}
    do_not_call = collected.get("do_not_call")
    return CallResult(
        Outcome.TALKED,
        note=note,
        transcript="\n".join(
            f"{'Asystent' if turn.role == 'agent' else 'Rozmówca'}: {turn.message}" for turn in turns if turn.message
        ),
        do_not_call=do_not_call is not None and str(do_not_call.value).lower() == "true",
    )


def _connected(conversation: GetConversationResponseModel | None) -> bool:
    return conversation is not None and conversation.status != "initiated"


def _facts(listing: Listing) -> str:
    floor = f"{listing.floor} z {listing.building_floors}" if listing.building_floors else listing.floor
    place = ", ".join(filter(None, (listing.street, listing.district, listing.city)))
    facts = {
        "Cena": listing.price and f"{listing.price} zł",
        "Czynsz": listing.monthly_charges and f"{listing.monthly_charges} zł",
        "Powierzchnia": listing.area and f"{listing.area:g} m²",
        "Pokoje": listing.rooms,
        "Piętro": listing.floor and floor,
        "Miejsce": place,
    }
    return "\n".join(f"{name}: {value}" for name, value in facts.items() if value)


def describe_error(error: ApiError) -> str:
    """The readable part of an ElevenLabs error."""
    detail = error.body.get("detail", error.body) if isinstance(error.body, dict) else error.body
    if isinstance(detail, dict):
        detail = detail.get("message", detail)
    return f"{detail} (kod {error.status_code})"


def _day(call: Call) -> str:
    return f"{call.started_at.astimezone(WARSAW):%d.%m.%Y}"
