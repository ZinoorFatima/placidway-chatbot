"""Settings and the fixed list of source pages.

Everything secret or deployment-specific comes from environment variables
(see .env.example). Nothing here should ever hold a key.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLED_KB_PATH = ROOT / "data" / "kb.json"

# The bot's whole knowledge base. Ingestion fetches exactly these pages and
# never follows links (the assessment says: do not crawl beyond them).
SOURCES: list[tuple[str, str]] = [
    ("clinic_profile", "https://www.placidway.com/profile/5/Alternative-Cancer-Treatment-by-ITC-Immunity-Therapy-Center"),
    ("treatment_package", "https://www.placidway.com/package/7903/Alternative-Adenocarcinoma-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC"),
    ("treatment_package", "https://www.placidway.com/package/7902/Alternative-Adrenal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC"),
    ("treatment_package", "https://www.placidway.com/package/7901/Alternative-Anal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC"),
    ("clinic_videos", "https://www.placidway.com/profile-videos/5/Alternative-Cancer-Treatment-by-ITC-Immunity-Therapy-Center"),
    ("price_list", "https://www.placidway.com/price-list/5/Alternative-Cancer-Treatment-by-ITC-Immunity-Therapy-Center"),
    ("price_comparison", "https://www.placidway.com/search-medical-pricings/Alternative-Medicine/All/1"),
]

# Where "I don't know" answers send the patient. Linked, never crawled.
QUOTE_URL = "https://www.placidway.com/contact-us"

USER_AGENT = (
    "PlacidWayKnowledgeBot/1.0 "
    "(AI Automation Engineer assessment; fetches 7 assigned pages; respects robots.txt; 1 req/s)"
)


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    """Minimal .env support for local runs; real env vars always win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    llm_api_key: str
    llm_base_url: str
    answer_model: str
    router_model: str
    reasoning_effort: str
    llm_timeout_s: float
    admin_token: str
    redis_rest_url: str
    redis_rest_token: str
    rate_limit_per_minute: int
    crawl_delay_s: float
    on_vercel: bool

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def redis_configured(self) -> bool:
        return bool(self.redis_rest_url and self.redis_rest_token)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        llm_api_key=_env("LLM_API_KEY") or _env("GEMINI_API_KEY"),
        # Gemini's OpenAI-compatible endpoint. Point it at OpenAI, Groq,
        # OpenRouter or a local Ollama to switch providers without code changes.
        llm_base_url=_env("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"),
        # Comma-separated: tried in order when a model is overloaded or out of
        # quota (429/5xx). Flash-Lite is the default: on this task it was as
        # accurate as Flash, about twice as fast, and has a much larger free
        # quota (Flash's free tier is 20 requests/day). Router and answer start
        # on different models so they draw on separate quotas.
        answer_model=_env("ANSWER_MODEL", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash"),
        router_model=_env("ROUTER_MODEL", "gemini-3.1-flash-lite,gemini-3.5-flash-lite"),
        reasoning_effort=_env("LLM_REASONING_EFFORT", "low"),
        llm_timeout_s=float(_env("LLM_TIMEOUT_S", "40")),
        admin_token=_env("ADMIN_TOKEN"),
        # Vercel's Upstash Redis integration sets the KV_* names.
        redis_rest_url=_env("KV_REST_API_URL") or _env("UPSTASH_REDIS_REST_URL"),
        redis_rest_token=_env("KV_REST_API_TOKEN") or _env("UPSTASH_REDIS_REST_TOKEN"),
        rate_limit_per_minute=int(_env("RATE_LIMIT_PER_MINUTE", "20")),
        crawl_delay_s=float(_env("CRAWL_DELAY_S", "1.0")),
        on_vercel=bool(_env("VERCEL")),
    )
