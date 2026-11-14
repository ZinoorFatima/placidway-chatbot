"""The in-memory knowledge base and how it stays current.

Sources of truth, newest wins:
1. a KB written by POST /api/admin/refresh into the store (Redis), shared
   by every serverless instance;
2. data/kb.json bundled with the deployment (rebuilt weekly by the
   GitHub Action, or by running `python -m app.ingest`).

Instances check the store's version key at most once a minute, so a
refresh reaches every instance within ~60 seconds without redeploying.
"""

from __future__ import annotations

import asyncio
import logging
import time

from app.config import BUNDLED_KB_PATH
from app.ingest.build import build_kb, load_kb_file
from app.retrieval import BM25Index
from app.store import Store

log = logging.getLogger(__name__)

KB_KEY = "kb"
KB_VERSION_KEY = "kb_version"
CHECK_INTERVAL_S = 60


class KnowledgeBase:
    def __init__(self, store: Store):
        self.store = store
        self.kb: dict = {"version": "", "sources": [], "chunks": []}
        self.index = BM25Index([])
        self._last_check = 0.0
        self._lock = asyncio.Lock()
        bundled = load_kb_file(BUNDLED_KB_PATH)
        if bundled:
            self._install(bundled)

    def _install(self, kb: dict) -> None:
        self.kb = kb
        self.index = BM25Index(kb["chunks"])
        log.info("knowledge base %s loaded (%d chunks)", kb.get("version"), len(kb["chunks"]))

    @property
    def version(self) -> str:
        return self.kb.get("version", "")

    @property
    def sources(self) -> list[dict]:
        return self.kb.get("sources", [])

    async def ensure_fresh(self) -> None:
        if time.monotonic() - self._last_check < CHECK_INTERVAL_S:
            return
        async with self._lock:
            if time.monotonic() - self._last_check < CHECK_INTERVAL_S:
                return
            self._last_check = time.monotonic()
            remote_version = await self.store.get_text(KB_VERSION_KEY)
            if remote_version and remote_version > self.version:
                remote = await self.store.get_json(KB_KEY)
                if remote and remote.get("chunks"):
                    self._install(remote)

    async def refresh(self) -> dict:
        """Re-fetch every source page (blocking work runs in a thread)."""
        async with self._lock:
            kb, report = await asyncio.to_thread(build_kb, self.kb)
            if not kb["chunks"]:
                report["applied"] = False
                return report
            if report["any_change"]:
                self._install(kb)
                await self.store.set_json(KB_KEY, kb)
                # Plain-text version key: instances compare it with one GET.
                await self.store.set_text(KB_VERSION_KEY, kb["version"])
            report["applied"] = report["any_change"]
            report["version"] = self.version
            return report
