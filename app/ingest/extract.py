"""HTML -> clean, sectioned text.

PlacidWay pages share one template: the real content sits in
``.package-dt-main-row`` (main column plus the "About Medical Center"
sidebar). Around it are menus, a video-call modal with ~150 time zones,
quote forms, related-clinic widgets and the footer. We keep the content,
drop the chrome, and keep structure that matters for answering:

* headings start sections, so every chunk knows what it is about;
* tables become one self-describing line per row
  ("Program Type: In-Patient Program | Duration: 3 Weeks | Total Cost (USD): $30,000"),
  so a price never gets separated from what it is the price of;
* "Label:" lines are joined with the value that follows them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, NavigableString, Tag

HEADING_MARK = "\u0000H\u0000"

# Page chrome and interactive widgets that carry no answerable content.
JUNK_SELECTORS = [
    "script", "style", "noscript", "svg", "iframe", "template", "link", "meta",
    "header", "footer", "nav", "form", "select", "option", "button", "input", "textarea",
    "[class*=popup]", "[class*=modal]", "[id*=popup]", "[class*=breadcrumb]",
    "[class*=related-widgets]", ".logos-widget-sec", "#cta-form", "[class*=share-]",
    "[class*=social]",
]

# Unrendered server-side template code that leaks into a few pages,
# e.g. "prices range between =$priceRange?> in Tijuana".
TEMPLATE_ARTIFACT = re.compile(r"=?\$\w+\??>")


@dataclass
class Section:
    heading: str
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass
class Page:
    url: str
    page_type: str
    title: str
    sections: list[Section]

    @property
    def text(self) -> str:
        return "\n\n".join(f"## {s.heading}\n{s.text}" for s in self.sections)


def _clean(text: str) -> str:
    text = TEMPLATE_ARTIFACT.sub("", text)
    text = text.replace(" ", " ").replace("​", "")
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def _cell_text(cell: Tag) -> str:
    items = cell.find_all("li")
    if items:
        return "; ".join(_clean(" ".join(li.get_text(" ").split())) for li in items)
    return _clean(" ".join(cell.get_text(" ").split()))


def _render_table(table: Tag) -> list[str]:
    rows = table.find_all("tr")
    if not rows:
        return []
    header_cells = rows[0].find_all(["th", "td"])
    has_header = bool(rows[0].find("th"))
    headers = [_cell_text(c) for c in header_cells] if has_header else []
    lines = []
    for row in rows[1:] if has_header else rows:
        cells = [_cell_text(c) for c in row.find_all(["td", "th"])]
        pairs = []
        for i, value in enumerate(cells):
            name = headers[i] if i < len(headers) else ""
            if name.lower() in ("actions", "action") or not value:
                continue
            pairs.append(f"{name}: {value}" if name else value)
        # A row whose only content is a price (no procedure name) would be a
        # price without a subject. Keeping it invites wrong attributions.
        if pairs and not (len(pairs) == 1 and re.fullmatch(r"[^:]*:\s*\$?[\d,.]+", pairs[0])):
            lines.append(" | ".join(pairs))
    return lines


def _content_root(soup: BeautifulSoup) -> Tag:
    for selector in (".package-dt-main-row", "main", "body"):
        node = soup.select_one(selector)
        if node is not None:
            return node
    return soup


def extract_page(html: str, url: str, page_type: str) -> Page:
    soup = BeautifulSoup(html, "lxml")
    title = _clean(soup.title.get_text()) if soup.title else url
    root = _content_root(soup)

    for selector in JUNK_SELECTORS:
        for node in root.select(selector):
            node.decompose()

    # Replace tables with their row lines before flattening the tree.
    for table in root.find_all("table"):
        rendered = _render_table(table)
        table.replace_with(NavigableString("\n" + "\n".join(rendered) + "\n"))

    # Video cards: one line per video instead of three headings per card.
    for listing in root.select(".related-videos"):
        listing.insert(0, NavigableString(f"\n{HEADING_MARK}Videos from ITC Immunity Therapy Center\n"))
    for card in root.select(".related-videos-card"):
        title_node = card.select_one(".title")
        topic_node = card.select_one(".provider-name")
        video_title = _clean(" ".join(title_node.get_text(" ").split())) if title_node else ""
        topic = _clean(topic_node.get_text(" ")) if topic_node else ""
        line = f"\n• Video: {video_title}" + (f" (topic: {topic})" if topic else "") + "\n" if video_title else "\n"
        card.replace_with(NavigableString(line))

    # The sidebar ("About Medical Center": price range, location, packages,
    # videos) has no heading of its own on some pages; give it one so its
    # facts don't get attributed to whatever section came last.
    sidebar = root.select_one(".col-md-4")
    if sidebar is not None:
        sidebar.insert(0, NavigableString(f"\n{HEADING_MARK}Clinic facts (sidebar)\n"))

    for heading in root.find_all(["h1", "h2", "h3", "h4"]):
        text = _clean(heading.get_text(" "))
        heading.replace_with(NavigableString(f"\n{HEADING_MARK}{text}\n" if text else "\n"))

    for item in root.find_all("li"):
        item.insert(0, NavigableString("\n• "))

    for br in root.find_all("br"):
        br.replace_with(NavigableString("\n"))

    raw_lines = [_clean(line) for line in root.get_text("\n").split("\n")]
    lines = _join_bullets([line for line in raw_lines if line])
    lines = _join_labels([line for line in lines if line != "•"])

    sections: list[Section] = [Section(heading=title)]
    for line in lines:
        if line.startswith(HEADING_MARK):
            sections.append(Section(heading=line[len(HEADING_MARK):]))
            continue
        current = sections[-1]
        # Collapse "Breast Cancer\nBreast Cancer"-style duplicates.
        if current.lines and current.lines[-1] == line:
            continue
        current.lines.append(line)

    sections = [s for s in sections if s.lines]
    return Page(url=url, page_type=page_type, title=title, sections=sections)


def _join_bullets(lines: list[str]) -> list[str]:
    """A bare "•" line followed by its text becomes one bullet line."""
    out: list[str] = []
    for line in lines:
        if out and out[-1] == "•":
            out[-1] = f"• {line}"
        else:
            out.append(line)
    return out


def _join_labels(lines: list[str]) -> list[str]:
    """Join "Label:" lines with the value on the next line."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        # "Stomach Cancers" / ": Cancer in places like..." -> one line.
        if line.startswith(":") and out and not out[-1].startswith(HEADING_MARK):
            out[-1] = f"{out[-1]}{line}"
            i += 1
            continue
        # Sidebar lists render as "A" / "," / "B" / "," -> "A, B".
        if line == "," and out and not out[-1].startswith(HEADING_MARK):
            if nxt is not None and not nxt.startswith(HEADING_MARK) and not nxt.endswith(":"):
                out[-1] = f"{out[-1]}, {nxt}"
                i += 2
            else:
                i += 1
            continue
        is_label = line.endswith(":") and len(line) <= 80 and not line.startswith(HEADING_MARK)
        if is_label and nxt is not None and not nxt.startswith(HEADING_MARK) and not nxt.endswith(":"):
            out.append(f"{line} {nxt.lstrip('• ')}")
            i += 2
            continue
        out.append(line)
        i += 1
    return out
