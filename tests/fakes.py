"""A local HTTP server that plays Apify, Claude and ElevenLabs.

The tests run the real SDKs against it, so they check the requests that would really be sent.
"""

import gzip
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit

JSON = dict[str, Any]

TWILIO_LINE: JSON = {
    "provider": "twilio",
    "phone_number": "+48221234567",
    "label": "Warszawa",
    "supports_inbound": True,
    "supports_outbound": True,
    "phone_number_id": "phnum_1",
}


THREAD_EXPIRED: JSON = {
    "type": "error",
    "error": {
        "type": "not_found_error",
        "message": "thread not found",
        "details": {"error_code": "thread_not_found"},
    },
}


@dataclass
class Request:
    method: str
    path: str
    body: Any


@dataclass
class FakeApis:
    url: str = ""
    requests: list[Request] = field(default_factory=list)

    offers: list[JSON] = field(default_factory=list)
    market: list[JSON] = field(default_factory=list)
    actor_status: str = "SUCCEEDED"

    # What Claude answers, turn by turn: tool calls as (name, input) pairs, the final text, or
    # "expired" when the API has already forgotten the conversation.
    claude: list[list[tuple[str, JSON]] | str] = field(default_factory=list)

    lines: list[JSON] = field(default_factory=lambda: [TWILIO_LINE])
    agents: set[str] = field(default_factory=set)
    dial_status: int = 200
    # Successive answers to "how is the call going?". The last one repeats.
    conversations: list[JSON] = field(default_factory=list)

    def sent(self, method: str, path: str) -> list[Any]:
        """Bodies of the requests whose path matches the pattern."""
        return [r.body for r in self.requests if r.method == method and re.fullmatch(path, r.path)]

    @property
    def dialled(self) -> list[str]:
        return [body["to_number"] for body in self.sent("POST", r"/v1/convai/(twilio|sip-trunk)/outbound-call")]

    def answer(self, request: Request) -> tuple[int, Any]:
        match request.method, request.path:
            case "POST", path if path.endswith("/runs"):
                return 201, {"data": self._run("details" if request.body["fetchDetails"] else "market")}
            case "GET", path if path.startswith("/v2/actor-runs/"):
                return 200, {"data": self._run(path.removeprefix("/v2/actor-runs/"))}
            case "GET", "/v2/datasets/details/items":
                return 200, self.offers
            case "GET", "/v2/datasets/market/items":
                return 200, self.market
            case "POST", "/v1/messages":
                turn = self.claude.pop(0)
                return (404, THREAD_EXPIRED) if turn == "expired" else (200, _message(turn))
            case "GET", "/v1/convai/phone-numbers":
                return 200, self.lines
            case "POST", "/v1/convai/agents/create":
                self.agents.add(f"agent_{len(self.agents) + 1}")
                return 200, {"agent_id": f"agent_{len(self.agents)}"}
            case (("GET" | "PATCH"), path) if path.startswith("/v1/convai/agents/"):
                agent_id = path.removeprefix("/v1/convai/agents/")
                return (200, {"agent_id": agent_id}) if agent_id in self.agents else (404, {"detail": "no agent"})
            case "POST", "/v1/convai/twilio/outbound-call" | "/v1/convai/sip-trunk/outbound-call":
                if self.dial_status != 200:
                    return self.dial_status, {"detail": {"message": "nie tym razem"}}
                return 200, {"success": True, "message": "ok", "conversation_id": "conv_1", "callSid": "CA1"}
            case "GET", path if path.startswith("/v1/convai/conversations/"):
                if not self.conversations:
                    return 404, {"detail": "not found"}
                return 200, self.conversations.pop(0) if len(self.conversations) > 1 else self.conversations[0]
        return 500, {"error": f"the fake does not know {request.method} {request.path}"}

    def _run(self, kind: str) -> JSON:
        started = "2026-12-22T10:00:00.000Z"
        return {
            "id": kind,
            "actId": "actor",
            "userId": "user",
            "startedAt": started,
            "finishedAt": started,
            "status": self.actor_status,
            "meta": {"origin": "API"},
            "stats": {"restartCount": 0, "resurrectCount": 0, "computeUnits": 0},
            "options": {"build": "latest", "timeoutSecs": 300, "memoryMbytes": 256, "diskMbytes": 512},
            "buildId": "build",
            "defaultKeyValueStoreId": kind,
            "defaultDatasetId": kind,
            "defaultRequestQueueId": kind,
        }


def _message(turn: list[tuple[str, JSON]] | str) -> JSON:
    if isinstance(turn, str):
        content: list[JSON] = [{"type": "text", "text": turn}]
    else:
        content = [
            {"type": "tool_use", "id": f"toolu_{number}", "name": name, "input": arguments}
            for number, (name, arguments) in enumerate(turn)
        ]
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": content,
        "stop_reason": "end_turn" if isinstance(turn, str) else "tool_use",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


@contextmanager
def serve() -> Iterator[FakeApis]:
    apis = FakeApis()

    class Handler(BaseHTTPRequestHandler):
        def _handle(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            page: JSON = {}
            url = urlsplit(self.path)
            request = Request(self.command, url.path, json.loads(body) if body else None)
            apis.requests.append(request)
            status, answer = apis.answer(request)
            if url.path.endswith("/items"):
                limit = int(parse_qs(url.query)["limit"][0])
                page = {"total": len(answer), "offset": 0, "limit": limit, "count": len(answer), "desc": "false"}
                answer = answer[:limit]
            payload = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for name, value in page.items():
                self.send_header(f"x-apify-pagination-{name}", str(value))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_PATCH = _handle

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    apis.url = f"http://127.0.0.1:{server.server_port}"
    Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        yield apis
    finally:
        server.shutdown()
        server.server_close()


def offer(listing_id: str = "1", **changes: Any) -> JSON:
    """A row in the format documented by the actor, with invented data."""
    row = {
        "dataSource": "detail",
        "canonicalUrl": f"https://www.otodom.pl/pl/oferta/przyklad-ID{listing_id}",
        "listingId": listing_id,
        "listingMode": "sale",
        "advertiserType": "private",
        "isPrivateOwner": True,
        "title": f"Mieszkanie {listing_id}",
        "rooms": 3,
        "areaSqm": 60,
        "floorNumber": 2,
        "floorLabel": "floor_2",
        "buildingFloors": 4,
        "buildYear": 1998,
        "priceExact": 540000,
        "pricePerSqm": 9000.0,
        "monthlyCharges": 700,
        "features": ["balkon"],
        "address_street": "Przykładowa",
        "address_district": "Jeżyce",
        "address_city": "Poznań",
        "contactName": "Anna",
        "contactPhones": ["601 000 001"],
        "description": "Słoneczne mieszkanie z balkonem.",
        "dateCreated": "2026-12-20T10:00:00Z",
    }
    return row | changes


def conversation(status: str = "done", *turns: tuple[str, str], do_not_call: Any = False, **changes: Any) -> JSON:
    return {
        "agent_id": "agent_1",
        "conversation_id": "conv_1",
        "status": status,
        "has_audio": False,
        "has_user_audio": False,
        "has_response_audio": False,
        "has_auxiliary_audio": False,
        "metadata": {"start_time_unix_secs": 0, "call_duration_secs": 60},
        "transcript": [{"role": role, "message": text, "time_in_call_secs": 1} for role, text in turns],
        "analysis": {
            "call_successful": "success",
            "transcript_summary": "",
            "data_collection_results": {
                "do_not_call": {"data_collection_id": "do_not_call", "value": do_not_call, "rationale": ""}
            },
        },
    } | changes
