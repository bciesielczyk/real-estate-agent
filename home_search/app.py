import json
from contextlib import asynccontextmanager
from threading import Lock

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .claude import Claude
from .config import ROOT, Settings
from .http import ProviderError
from .models import Approval, Description, SearchRequest
from .search import search
from .store import Store
from .voice import Voice, simulate


def create_app(settings=None, transport=None):
    settings = settings or Settings.load()
    store = Store(settings)
    client = httpx.Client(
        timeout=httpx.Timeout(90, connect=10), transport=transport, follow_redirects=False
    )
    voice = Voice(client, settings)
    search_lock = Lock()
    sync_lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        with client:
            yield

    app = FastAPI(title="Home Search", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # A foreign website cannot add this header without a successful CORS preflight.
        if request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if request.headers.get("x-home-search") != "1" or (
                origin and origin != str(request.base_url).rstrip("/")
            ):
                return JSONResponse({"detail": "Dostęp tylko z lokalnego panelu."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ProviderError)
    async def provider_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse(
            {"detail": "Sprawdź wymagane pola, miasto i zakresy liczb."}, status_code=422
        )

    @app.get("/api/state")
    def state():
        return store.state()

    @app.post("/api/brief")
    def parse_brief(body: Description):
        if settings.search != "live":
            raise HTTPException(409, "Interpretacja opisu przez Claude wymaga trybu live.")
        return Claude(client, settings).draft(body.text)

    @app.post("/api/search")
    def run_search(body: SearchRequest):
        if not body.confirmed:
            raise HTTPException(409, "Najpierw zatwierdź kryteria.")
        if not search_lock.acquire(blocking=False):
            raise HTTPException(409, "Trwa już wyszukiwanie.")
        try:
            listings = search(client, settings, body.brief)
            store.save(body.brief, listings)
            return store.state()
        finally:
            search_lock.release()

    @app.post("/api/listings/{key}/approve", status_code=201)
    def approve(key: str, body: Approval):
        if settings.calls != "simulate":
            with store.db() as db:
                store.check(db, key, body)
            voice.verify_agent()
        call_id, item, target = store.reserve(key, body)
        if settings.calls == "simulate":
            store.update(call_id, "done", simulate(item["questions"]))
        else:
            try:
                conversation = voice.dial(target, item)
            except ProviderError:
                # A timeout can mean the call is already ringing. Do not retry.
                store.update(call_id, "unknown")
            else:
                store.update(call_id, "pending", conversation=conversation)
        return {"id": call_id, "state": store.call(call_id)["state"]}

    @app.post("/api/calls/{key}/sync")
    def sync(key: str):
        with sync_lock:
            call = store.call(key)
            if call["state"] == "pending":
                if settings.calls == "simulate":
                    raise HTTPException(409, "Do sprawdzenia rozmowy włącz tryb telefoniczny.")
                state, report = voice.poll(
                    call["conversation_id"], list(json.loads(call["questions"]))
                )
                if state != "pending":
                    store.update(key, state, report)
        return store.state()

    @app.post("/api/calls/{key}/block")
    def block(key: str):
        if store.call(key)["mode"] == "simulate":
            raise HTTPException(409, "Symulacja nie ma numeru.")
        store.update(key, "blocked")
        return store.state()

    out = ROOT / "web" / "out"
    if out.is_dir():
        app.mount("/", StaticFiles(directory=out, html=True), name="web")
    else:

        @app.get("/")
        def build_help():
            return {"setup": "cd web && npm ci && npm run build  •  restart FastAPI"}

    return app
