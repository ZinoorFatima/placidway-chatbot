"""Small persistence layer: unanswered-question log, leads, refreshed KB.

* Upstash Redis (REST API) when KV_REST_API_URL / KV_REST_API_TOKEN are set,
  which is what Vercel's Upstash integration provides. Serverless
  instances are short-lived, so anything that must survive goes here.
* Local JSON files otherwise (development, or a single long-running server).

Every call fails soft: logging a question must never break a chat reply.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Protocol

import httpx

from app.config import ROOT, Settings

log = logging.getLogger(__name__)

MAX_LIST = 5000  # keep the newest N records per list


class Store(Protocol):
    async def append(self, kind: str, record: dict) -> None: ...
    async def recent(self, kind: str, limit: int = 100) -> list[dict]: ...
    async def get_json(self, key: str) -> dict | None: ...
    async def set_json(self, key: str, value: dict) -> None: ...
    async def get_text(self, key: str) -> str | None: ...
    async def set_text(self, key: str, value: str) -> None: ...


class RedisRestStore:
    def __init__(self, url: str, token: str, prefix: str = "pwbot:"):
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"}
        self.prefix = prefix
        self.client = httpx.AsyncClient(timeout=5.0)

    async def _cmd(self, *args: str | int):
        response = await self.client.post(self.url, headers=self.headers, json=[str(a) for a in args])
        response.raise_for_status()
        return response.json().get("result")

    async def _pipeline(self, *commands: list):
        response = await self.client.post(
            f"{self.url}/pipeline", headers=self.headers, json=[[str(a) for a in c] for c in commands]
        )
        response.raise_for_status()

    async def append(self, kind: str, record: dict) -> None:
        key = self.prefix + kind
        try:
            await self._pipeline(["LPUSH", key, json.dumps(record, ensure_ascii=False)], ["LTRIM", key, 0, MAX_LIST - 1])
        except httpx.HTTPError as exc:
            log.error("store append failed: %s", exc)

    async def recent(self, kind: str, limit: int = 100) -> list[dict]:
        try:
            rows = await self._cmd("LRANGE", self.prefix + kind, 0, max(0, limit - 1)) or []
        except httpx.HTTPError as exc:
            log.error("store read failed: %s", exc)
            return []
        return [json.loads(r) for r in rows]

    async def get_text(self, key: str) -> str | None:
        try:
            return await self._cmd("GET", self.prefix + key)
        except httpx.HTTPError as exc:
            log.error("store get failed: %s", exc)
            return None

    async def get_json(self, key: str) -> dict | None:
        raw = await self.get_text(key)
        return json.loads(raw) if raw else None

    async def set_text(self, key: str, value: str) -> None:
        await self._cmd("SET", self.prefix + key, value)

    async def set_json(self, key: str, value: dict) -> None:
        await self.set_text(key, json.dumps(value, ensure_ascii=False))


class FileStore:
    def __init__(self, directory: Path):
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)

    def _list_path(self, kind: str) -> Path:
        return self.dir / f"{kind}.jsonl"

    async def append(self, kind: str, record: dict) -> None:
        try:
            with self._list_path(kind).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            log.error("store append failed: %s", exc)

    async def recent(self, kind: str, limit: int = 100) -> list[dict]:
        path = self._list_path(kind)
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in reversed(lines[-limit:])]

    async def get_text(self, key: str) -> str | None:
        path = self.dir / f"{key}.txt"
        return path.read_text(encoding="utf-8") if path.exists() else None

    async def set_text(self, key: str, value: str) -> None:
        (self.dir / f"{key}.txt").write_text(value, encoding="utf-8")

    async def get_json(self, key: str) -> dict | None:
        raw = await self.get_text(key)
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: dict) -> None:
        await self.set_text(key, json.dumps(value, ensure_ascii=False))


def make_store(settings: Settings) -> Store:
    if settings.redis_configured:
        return RedisRestStore(settings.redis_rest_url, settings.redis_rest_token)
    # Vercel's filesystem is read-only except /tmp (and /tmp is per instance).
    base = Path("/tmp/pwbot") if settings.on_vercel else Path(os.environ.get("DATA_DIR", ROOT / "data" / "runtime"))
    return FileStore(base)
