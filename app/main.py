"""HTTP API and the chat page.

    GET  /                      chat UI
    POST /api/chat              one chat turn
    POST /api/lead              save a quote request (name, email, message)
    GET  /api/health            status, KB version, sources
    POST /api/admin/refresh     re-fetch the source pages      (Bearer ADMIN_TOKEN)
    GET  /api/admin/unanswered  content-gap log                (Bearer ADMIN_TOKEN)
    GET  /api/admin/leads       saved quote requests           (Bearer ADMIN_TOKEN)
"""

from __future__ import annotations

import hmac
import logging
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from functools import lru_cache

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.chat import ChatEngine, ChatRequest
from app.config import QUOTE_URL, ROOT, get_settings
from app.kb import KnowledgeBase
from app.llm import LLMError, OpenAICompatibleLLM
from app.store import make_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

STATIC_DIR = ROOT / "static"
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")

app = FastAPI(title="PlacidWay Knowledge Chatbot", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------- wiring (lazy, so importing the app never needs a key) ----------

@lru_cache(maxsize=1)
def get_store():
    return make_store(get_settings())


@lru_cache(maxsize=1)
def get_kb() -> KnowledgeBase:
    return KnowledgeBase(get_store())


@lru_cache(maxsize=1)
def get_engine() -> ChatEngine:
    settings = get_settings()
    return ChatEngine(get_kb(), OpenAICompatibleLLM(settings), get_store(), settings)


# ---------- rate limiting (per instance; protects the free LLM quota) ----------

_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    limit = get_settings().rate_limit_per_minute
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")
    now = time.monotonic()
    window = _hits[ip]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit:
        raise HTTPException(429, "Too many messages. Please wait a minute and try again.")
    window.append(now)


def require_admin(authorization: str = Header(default="")) -> None:
    token = get_settings().admin_token
    supplied = authorization.removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(supplied, token):
        raise HTTPException(401, "Admin token required.")


# ---------- schemas ----------

class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    disclaimer_shown: bool = False
    session_id: str = Field(default="", max_length=64)
    debug: bool = False


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    message: str = Field(default="", max_length=2000)
    question_context: str = Field(default="", max_length=1000)
    consent: bool
    session_id: str = Field(default="", max_length=64)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip()
        if not EMAIL.match(value):
            raise ValueError("Please enter a valid email address.")
        return value


# ---------- routes ----------

@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/chat", dependencies=[Depends(rate_limit)])
async def chat(body: ChatIn) -> JSONResponse:
    try:
        engine = get_engine()
    except LLMError:
        raise HTTPException(503, "The chatbot is not configured yet (missing LLM key).")
    response = await engine.handle(
        ChatRequest(
            message=body.message.strip(),
            history=[t.model_dump() for t in body.history],
            disclaimer_shown=body.disclaimer_shown,
            session_id=body.session_id,
        )
    )
    return JSONResponse(response.to_dict(include_debug=body.debug))


@app.post("/api/lead", dependencies=[Depends(rate_limit)])
async def lead(body: LeadIn) -> dict:
    if not body.consent:
        raise HTTPException(422, "Please agree to be contacted so PlacidWay can send your quote.")
    await get_store().append(
        "leads",
        {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **body.model_dump(exclude={"consent"}),
        },
    )
    return {"ok": True, "quote_url": QUOTE_URL}


@app.get("/api/health")
async def health() -> dict:
    kb = get_kb()
    await kb.ensure_fresh()
    settings = get_settings()
    return {
        "ok": bool(kb.index.chunks) and settings.llm_configured,
        "llm_configured": settings.llm_configured,
        "answer_model": settings.answer_model,
        "storage": "redis" if settings.redis_configured else "local-file",
        "kb_version": kb.version,
        "chunks": len(kb.index.chunks),
        "sources": [
            {"url": s["url"], "title": s["title"], "page_type": s["page_type"], "fetched_at": s.get("fetched_at")}
            for s in kb.sources
        ],
    }


@app.post("/api/admin/refresh", dependencies=[Depends(require_admin)])
async def refresh() -> dict:
    return await get_kb().refresh()


@app.get("/api/admin/unanswered", dependencies=[Depends(require_admin)])
async def unanswered(limit: int = 100) -> list[dict]:
    return await get_store().recent("unanswered", min(limit, 1000))


@app.get("/api/admin/leads", dependencies=[Depends(require_admin)])
async def leads(limit: int = 100) -> list[dict]:
    return await get_store().recent("leads", min(limit, 1000))
