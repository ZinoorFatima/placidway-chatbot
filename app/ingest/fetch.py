"""Polite HTTP fetching: robots.txt, a clear User-Agent, ~1 request/second."""

from __future__ import annotations

import codecs
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

from app.ingest.robots import RobotsRules

log = logging.getLogger(__name__)


def _cp1252_fallback(err: UnicodeDecodeError) -> tuple[str, int]:
    # Some pages declare UTF-8 but contain stray Windows-1252 bytes (curly
    # apostrophes typed in a CMS). Decode just those bytes as cp1252 instead
    # of turning "patient's" into "patient�s".
    bad = err.object[err.start : err.end]
    return bytes(bad).decode("cp1252", errors="replace"), err.end


codecs.register_error("cp1252_fallback", _cp1252_fallback)


def decode_html(content: bytes) -> str:
    return content.decode("utf-8", errors="cp1252_fallback")


class FetchError(RuntimeError):
    pass


class DisallowedByRobots(FetchError):
    pass


@dataclass
class FetchResult:
    url: str
    status: int
    html: str
    fetched_at: str


class PoliteFetcher:
    def __init__(self, user_agent: str, delay_s: float = 1.0, timeout_s: float = 20.0, retries: int = 2):
        self.user_agent = user_agent
        self.delay_s = delay_s
        self.retries = retries
        self._last_request = 0.0
        self._robots: dict[str, RobotsRules] = {}
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml"},
            timeout=timeout_s,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "PoliteFetcher":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _wait_turn(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.delay_s:
            time.sleep(self.delay_s - elapsed)
        self._last_request = time.monotonic()

    def _get(self, url: str) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait_turn()
            try:
                response = self._client.get(url)
            except httpx.HTTPError as exc:
                last_error = exc
            else:
                if response.status_code < 500 and response.status_code != 429:
                    return response
                last_error = FetchError(f"HTTP {response.status_code} for {url}")
            backoff = 2.0 * (attempt + 1)
            log.warning("fetch failed (%s), retrying in %.0fs", last_error, backoff)
            time.sleep(backoff)
        raise FetchError(str(last_error))

    def _robots_for(self, url: str) -> RobotsRules:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            response = self._get(origin + "/robots.txt")
            # No robots.txt (4xx) means no restrictions, per RFC 9309.
            text = decode_html(response.content) if response.status_code == 200 else ""
            self._robots[origin] = RobotsRules(text)
        return self._robots[origin]

    def fetch(self, url: str) -> FetchResult:
        parts = urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        if not self._robots_for(url).can_fetch(self.user_agent, path):
            raise DisallowedByRobots(f"robots.txt disallows {url}")
        response = self._get(url)
        if response.status_code != 200:
            raise FetchError(f"HTTP {response.status_code} for {url}")
        return FetchResult(
            url=url,
            status=response.status_code,
            html=decode_html(response.content),
            fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
