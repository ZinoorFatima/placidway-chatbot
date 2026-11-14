"""Sections -> retrievable chunks.

One section usually becomes one chunk: PlacidWay sections are short and
self-contained ("Included in the In-Patient Program ($30,000 USD)").
Long sections are split on line boundaries, never mid-line, so a table row
or a "Label: value" line always stays whole. Every chunk carries its page
title and section heading, which is what lets "what is included?" match
the right package even when the chunk body never names the treatment.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from app.ingest.extract import Page

MAX_CHARS = 1400
MIN_CHARS = 40  # drop fragments like a lone "6 Reviews"


@dataclass
class Chunk:
    id: str
    url: str
    page_type: str
    page_title: str
    heading: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


SMALL_SECTION = 260  # video cards, reviewer names, "6 Reviews" ...


def _split_long_line(line: str, max_chars: int) -> list[str]:
    """Split an over-long list line ("A, B, C, ...") at comma boundaries."""
    if len(line) <= max_chars:
        return [line]
    out, current = [], ""
    for item in line.split(", "):
        if current and len(current) + len(item) + 2 > max_chars:
            out.append(current)
            current = item
        else:
            current = f"{current}, {item}" if current else item
    if current:
        out.append(current)
    return out


def _split_lines(lines: list[str], max_chars: int) -> list[list[str]]:
    parts: list[list[str]] = [[]]
    size = 0
    for line in (piece for raw in lines for piece in _split_long_line(raw, max_chars)):
        if parts[-1] and size + len(line) > max_chars:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line) + 1
    return [p for p in parts if p]


def chunk_page(page: Page, page_index: int) -> list[Chunk]:
    chunks: list[Chunk] = []

    def emit(heading: str, lines: list[str]) -> None:
        for part in _split_lines(lines, MAX_CHARS):
            text = "\n".join(part)
            if len(text) < MIN_CHARS:
                continue
            digest = hashlib.sha1(f"{page.url}|{heading}|{text}".encode()).hexdigest()[:8]
            chunks.append(
                Chunk(
                    id=f"p{page_index}-{len(chunks):02d}-{digest}",
                    url=page.url,
                    page_type=page.page_type,
                    page_title=page.title,
                    heading=heading,
                    text=text,
                )
            )

    # Runs of small sections (e.g. one card per video) are packed together,
    # each prefixed with its own heading, instead of becoming 100+ fragments.
    buffer: list[str] = []
    buffer_heading = ""

    def flush() -> None:
        nonlocal buffer, buffer_heading
        if buffer:
            emit(buffer_heading, buffer)
        buffer, buffer_heading = [], ""

    for section in page.sections:
        size = sum(len(line) for line in section.lines)
        if size < SMALL_SECTION:
            if not buffer:
                buffer_heading = section.heading
            buffer.append(f"{section.heading} — {'; '.join(section.lines)}")
            if sum(len(line) for line in buffer) > MAX_CHARS:
                flush()
            continue
        flush()
        emit(section.heading, section.lines)
    flush()
    return chunks
