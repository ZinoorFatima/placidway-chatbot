"""Build (or refresh) the knowledge base from the source URLs.

    python -m app.ingest            # fetch all pages, write data/kb.json if anything changed
    python -m app.ingest --force    # rewrite even if nothing changed

The same function backs POST /api/admin/refresh. A page that fails to
fetch keeps its previous content, so one bad request can never empty the
bot's knowledge of that page.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from app.config import BUNDLED_KB_PATH, SOURCES, USER_AGENT, get_settings
from app.ingest.chunk import chunk_page
from app.ingest.extract import extract_page
from app.ingest.fetch import FetchError, PoliteFetcher

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_kb(previous: dict | None = None, fetcher=None) -> tuple[dict, dict]:
    """Fetch every source and return (kb, report).

    `fetcher` is anything with .fetch(url) -> FetchResult; tests pass a fake.
    """
    if fetcher is None:
        with PoliteFetcher(USER_AGENT, delay_s=get_settings().crawl_delay_s) as polite:
            return build_kb(previous, polite)
    previous = previous or {}
    prev_sources = {s["url"]: s for s in previous.get("sources", [])}
    prev_chunks: dict[str, list[dict]] = {}
    for chunk in previous.get("chunks", []):
        prev_chunks.setdefault(chunk["url"], []).append(chunk)

    sources, chunks = [], []
    report = {"changed": [], "unchanged": [], "failed": []}

    for index, (page_type, url) in enumerate(SOURCES, start=1):
        try:
            result = fetcher.fetch(url)
            page = extract_page(result.html, url, page_type)
            page_chunks = [c.to_dict() for c in chunk_page(page, index)]
            if not page_chunks:
                raise ValueError("no content extracted (page layout may have changed)")
            content_hash = hashlib.sha256(page.text.encode()).hexdigest()[:16]
        except (FetchError, ValueError) as exc:
            log.error("keeping previous content for %s: %s", url, exc)
            report["failed"].append({"url": url, "error": str(exc)})
            if url in prev_sources:
                sources.append({**prev_sources[url], "last_error": str(exc)})
                chunks.extend(prev_chunks.get(url, []))
            continue

        old = prev_sources.get(url)
        changed = not old or old.get("content_hash") != content_hash
        report["changed" if changed else "unchanged"].append(url)
        sources.append(
            {
                "url": url,
                "page_type": page_type,
                "title": page.title,
                "content_hash": content_hash,
                "chars": len(page.text),
                "chunks": len(page_chunks),
                # Only move the date when the content really changed, so
                # a no-op refresh produces an identical file.
                "fetched_at": result.fetched_at if changed else old.get("fetched_at", result.fetched_at),
            }
        )
        chunks.extend(page_chunks)

    # The same block (clinic sidebar, reviews) repeats on several pages.
    # Keep the first copy only, so duplicates don't fill the top-k results.
    seen_text: set[str] = set()
    unique = []
    for chunk in chunks:
        key = " ".join(chunk["text"].split()).lower()
        if key in seen_text:
            continue
        seen_text.add(key)
        unique.append(chunk)
    chunks = unique

    any_change = bool(report["changed"]) or len(sources) != len(prev_sources)
    kb = {
        "version": _now() if any_change else previous.get("version", _now()),
        "sources": sources,
        "chunks": chunks,
    }
    report["any_change"] = any_change
    report["chunks"] = len(chunks)
    return kb, report


def load_kb_file(path: Path = BUNDLED_KB_PATH) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_kb_file(kb: dict, path: Path = BUNDLED_KB_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch the PlacidWay source pages and rebuild data/kb.json")
    parser.add_argument("--force", action="store_true", help="write the file even if nothing changed")
    parser.add_argument("--out", type=Path, default=BUNDLED_KB_PATH)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    previous = load_kb_file(args.out)
    kb, report = build_kb(previous)
    print(json.dumps({k: v for k, v in report.items()}, indent=2))
    if not kb["chunks"]:
        print("No content fetched; not writing an empty knowledge base.")
        return 1
    if report["any_change"] or args.force:
        write_kb_file(kb, args.out)
        print(f"Wrote {args.out} ({report['chunks']} chunks).")
    else:
        print("No content changes; knowledge base left as it is.")
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
