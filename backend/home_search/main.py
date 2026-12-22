"""Backend API for the dashboard. Run: uv run uvicorn --factory home_search.main:create_app"""
import logging
import re
import threading
from datetime import date

import anthropic
from elevenlabs import ElevenLabs
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import scoring
from .agent_prompt import BASE_QUESTIONS, MAX_QUESTIONS, first_message, listing_summary
from .claude import Claude, ClaudeError
from .config import Settings, load_settings
from .db import Database
from .models import BriefForm, Callee, Turn
from .phone import is_opt_out, normalize_phone
from .voice import ElevenLabsVoice, VoiceError

DASHBOARD_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
FIT_FIELDS = ("id", "title", "property_type", "price_pln", "area_m2", "rooms", "location", "description")


class BriefText(BaseModel):
    description: str = Field(min_length=10, max_length=4000)


class ListingText(BaseModel):
    text: str = Field(min_length=30, max_length=40000)


class CallRequest(BaseModel):
    listing_id: int
    callee: Callee
    phone: str | None = None  # required for family; for an Advertiser only when the Listing has none


class Questions(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=MAX_QUESTIONS)


class PhoneNumber(BaseModel):
    phone: str


def default_services(settings: Settings):
    if settings.demo:
        from .demo import DemoClaude, DemoVoice
        return DemoClaude(), DemoVoice()
    # Clients are created even without keys, so the dashboard starts and can say what is missing.
    claude = Claude(anthropic.Anthropic(api_key=settings.anthropic_api_key or "missing"), settings.claude_model)
    return claude, ElevenLabsVoice(ElevenLabs(api_key=settings.elevenlabs_api_key or "missing"), settings)


def quote_in_transcript(quote: str | None, transcript: list[Turn]) -> bool:
    def plain(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.lower()))

    return bool(quote and plain(quote)) and any(
        f" {plain(quote)} " in f" {plain(turn.text)} " for turn in transcript if turn.role == "user")


def create_app(settings: Settings | None = None, claude=None, voice=None) -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    settings = settings or load_settings()
    if claude is None or voice is None:
        default_claude, default_voice = default_services(settings)
        claude, voice = claude or default_claude, voice or default_voice
    db = Database(settings.db_path)
    sync_lock = threading.Lock()
    app = FastAPI(title="Home Search")

    # The API can place phone calls, so other websites open in the same browser must not reach it.
    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method != "GET" and origin is not None and origin not in DASHBOARD_ORIGINS:
            return JSONResponse({"detail": "Niedozwolone źródło żądania."}, 403)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=DASHBOARD_ORIGINS, allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.exception_handler(ClaudeError)
    @app.exception_handler(VoiceError)
    async def provider_failed(_: Request, error: Exception):
        return JSONResponse({"detail": str(error)}, 502)

    def need(value, what: str):
        if value is None:
            raise HTTPException(404, f"Nie ma: {what}.")
        return value

    def need_keys(missing: list[str]) -> None:
        if missing:
            raise HTTPException(503, f"Uzupełnij w backend/.env: {', '.join(missing)}.")

    def confirmed_brief(brief_id: int) -> dict:
        brief = need(db.brief(brief_id), "Brief")
        if not brief["confirmed"]:
            raise HTTPException(409, "Najpierw zatwierdź Brief.")
        return brief

    def score_new(brief: dict) -> None:
        done = db.fits(brief["id"])
        todo = {x["id"]: {key: x[key] for key in FIT_FIELDS} for x in db.listings() if x["id"] not in done}
        if todo:
            fits = claude.score(BriefForm(**brief["form"]), list(todo.values())).results
            db.save_fits(brief["id"], [fit for fit in fits if fit.listing_id in todo])

    def scored_listings(brief: dict) -> list[dict]:
        listings, fits, today = db.listings(), db.fits(brief["id"]), date.today()

        def per_m2(x: dict) -> float | None:
            return x["price_pln"] / x["area_m2"] if x["price_pln"] and x["area_m2"] else None

        result = []
        for x in listings:
            price = per_m2(x)
            peers = [p for y in listings if y["property_type"] == x["property_type"] and (p := per_m2(y))]
            budget = brief["form"]["max_price_pln"]
            facts = {
                **scoring.price_signal(price, peers),
                "price_per_m2": round(price) if price else None,
                "age_days": scoring.age_days(x["published_on"], today),
                "over_budget": bool(budget and x["price_pln"] and x["price_pln"] > budget),
            }
            fit = fits.get(x["id"])
            verdict = scoring.decide(fit["fit"], facts["price_signal"], facts["age_days"],
                                     facts["over_budget"]) if fit else None
            result.append({**x, **facts, "verdict": verdict, "fit": fit and fit["fit"],
                           "reason": fit and fit["reason"]})
        order = {"call": 0, "maybe": 1, None: 2, "skip": 3}
        return sorted(result, key=lambda x: (order[x["verdict"]], -(x["fit"] or 0)))

    def call_view(call: dict) -> dict:
        listing = db.listing(call["listing_id"])
        summary = listing_summary(listing)
        return {**call, "listing": {key: listing[key] for key in ("id", "title", "url", "advertiser")},
                "opening": first_message(settings.buyer_name or "[BUYER_NAME]", summary)}

    def check_callable(callee: str, phone: str) -> None:
        if db.is_blocked(phone):
            raise HTTPException(409, "Ten numer jest na liście blokad.")
        if callee == "advertiser" and not settings.allow_advertiser_calls:
            raise HTTPException(409, "Telefony do ogłoszeniodawców są wyłączone (ALLOW_ADVERTISER_CALLS=0).")

    @app.get("/api/status")
    def status():
        return {"demo": settings.demo, "advertiser_calls": settings.allow_advertiser_calls,
                "missing_for_search": settings.missing_for_search(), "missing_for_calls": settings.missing_for_calls()}

    # Brief

    @app.post("/api/briefs", status_code=201)
    def create_brief(body: BriefText):
        need_keys(settings.missing_for_search())
        return db.brief(db.add_brief(body.description, claude.read_brief(body.description)))

    @app.get("/api/briefs/latest")
    def latest_brief():
        return db.brief()

    @app.put("/api/briefs/{brief_id}")
    def edit_brief(brief_id: int, form: BriefForm):
        need(db.brief(brief_id), "Brief")
        db.update_brief(brief_id, form)
        return db.brief(brief_id)

    @app.post("/api/briefs/{brief_id}/confirm")
    def confirm_brief(brief_id: int):
        need(db.brief(brief_id), "Brief")
        db.confirm_brief(brief_id)
        return db.brief(brief_id)

    # Listings

    @app.post("/api/briefs/{brief_id}/search")
    def search(brief_id: int):
        brief = confirmed_brief(brief_id)
        need_keys(settings.missing_for_search())
        found = claude.find_listings(BriefForm(**brief["form"]))
        added = db.save_listings("web", found)
        score_new(brief)
        return {"found": len(found), "added": added}

    @app.post("/api/briefs/{brief_id}/import")
    def import_listings(brief_id: int, body: ListingText):
        brief = confirmed_brief(brief_id)
        need_keys(settings.missing_for_search())
        found = claude.read_listings(body.text)
        added = db.save_listings("pasted", found)
        score_new(brief)
        return {"found": len(found), "added": added}

    @app.get("/api/briefs/{brief_id}/listings")
    def listings(brief_id: int):
        return scored_listings(need(db.brief(brief_id), "Brief"))

    # Calls

    @app.post("/api/calls", status_code=201)
    def request_call(body: CallRequest):
        """Prepare a call. Nothing is dialled until a person approves it."""
        listing = need(db.listing(body.listing_id), "Listing")
        raw = body.phone if body.callee == "family" else listing["phone"] or body.phone
        phone = normalize_phone(raw)
        if phone is None:
            raise HTTPException(422, "Podaj zwykły polski numer telefonu (9 cyfr).")
        if body.callee == "family" and any(phone == x["phone"] for x in db.listings()):
            raise HTTPException(409, "To numer z ogłoszenia, a nie numer rodziny.")
        check_callable(body.callee, phone)
        brief = db.brief()
        fit = db.fits(brief["id"]).get(listing["id"]) if brief else None
        questions = [*BASE_QUESTIONS, *(fit["questions"] if fit else [])][:MAX_QUESTIONS]
        return call_view(db.call(db.add_call(listing["id"], body.callee, phone, questions)))

    @app.get("/api/calls")
    def calls():
        return [call_view(call) for call in db.calls()]

    @app.put("/api/calls/{call_id}/questions")
    def edit_questions(call_id: int, body: Questions):
        need(db.call(call_id), "telefon")
        questions = [text for question in body.questions if (text := " ".join(question.split())[:300])]
        if not questions:
            raise HTTPException(422, "Zostaw co najmniej jedno pytanie.")
        if not db.set_questions(call_id, questions):
            raise HTTPException(409, "Pytania można zmienić tylko przed zatwierdzeniem.")
        return call_view(db.call(call_id))

    @app.post("/api/calls/{call_id}/reject")
    def reject_call(call_id: int):
        need(db.call(call_id), "telefon")
        if not db.move_call(call_id, "pending_approval", "rejected"):
            raise HTTPException(409, "Ten telefon nie czeka już na decyzję.")
        return call_view(db.call(call_id))

    @app.post("/api/calls/{call_id}/approve")
    def approve_call(call_id: int):
        """The only place that dials."""
        call = need(db.call(call_id), "telefon")
        need_keys(settings.missing_for_calls())
        check_callable(call["callee"], call["phone"])
        if not db.move_call(call_id, "pending_approval", "dialing"):
            raise HTTPException(409, "Ten telefon nie czeka już na decyzję.")
        call = db.call(call_id)  # questions can no longer change
        variables = {
            "buyer_name": settings.buyer_name,
            "listing_summary": listing_summary(db.listing(call["listing_id"])),
            "questions": "\n".join(f"{n}. {text}" for n, text in enumerate(call["questions"], 1)),
        }
        try:
            conversation_id = voice.start_call(call["phone"], variables)
        except VoiceError as error:
            db.call_ended(call_id, "failed", [], str(error))
            raise
        db.call_started(call_id, conversation_id)
        return call_view(db.call(call_id))

    @app.post("/api/calls/{call_id}/sync")
    def sync_call(call_id: int):
        """Polled by the dashboard while a call is running (Q22: no webhook)."""
        call = need(db.call(call_id), "telefon")
        if call["status"] in ("in_progress", "analysing") and sync_lock.acquire(blocking=False):
            try:
                advance(db.call(call_id))
            finally:
                sync_lock.release()
        return call_view(db.call(call_id))

    def advance(call: dict) -> None:
        if call["status"] == "in_progress":
            snapshot = voice.fetch(call["conversation_id"])
            if snapshot.status == "running":
                return
            answered = any(turn.role == "user" for turn in snapshot.transcript)
            if not answered:
                failed = snapshot.status == "failed"
                db.call_ended(call["id"], "failed" if failed else "no_answer", snapshot.transcript, snapshot.reason)
                return
            db.call_ended(call["id"], "analysing", snapshot.transcript)
            # Recorded before anything else can fail.
            if any(is_opt_out(turn.text) for turn in snapshot.transcript if turn.role == "user"):
                db.block(call["phone"], call["callee"], call["id"])
            call = db.call(call["id"])
        if call["status"] == "analysing":
            transcript = [Turn(**turn) for turn in call["transcript"] or []]
            try:
                analysis = claude.analyse_call(call["questions"], transcript)
            except ClaudeError as error:
                db.call_error(call["id"], str(error))  # the transcript is saved, so the next sync retries
                raise
            if analysis.opt_out:
                db.block(call["phone"], call["callee"], call["id"])
            db.save_facts(call["id"], [(f, quote_in_transcript(f.quote, transcript)) for f in analysis.facts])

    # Block list

    @app.get("/api/blocklist")
    def blocklist():
        return db.blocklist()

    @app.post("/api/blocklist", status_code=201)
    def block(body: PhoneNumber):
        phone = normalize_phone(body.phone)
        if phone is None:
            raise HTTPException(422, "Podaj zwykły polski numer telefonu (9 cyfr).")
        db.block(phone, "advertiser")
        return db.blocklist()

    @app.delete("/api/blocklist/{phone}")
    def unblock(phone: str):
        """Only family numbers, which land here when a test covers the objection scenario."""
        if not db.unblock_family(phone):
            raise HTTPException(409, "Z listy można usunąć tylko numer rodziny.")
        return db.blocklist()

    return app
