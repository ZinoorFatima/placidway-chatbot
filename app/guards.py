"""Deterministic checks on the model's answer.

The prompt asks the model to be grounded; these checks *verify* it, in
code, before anything reaches the patient:

* every citation must point at a passage we actually gave the model;
* every money amount in the answer must appear in a cited passage (or be
  the user's own figure being corrected, as in "I heard it costs $50").

An answer that fails is regenerated once with the problem spelled out,
then replaced by the safe "I don't have that, ask for a free quote" reply.
"""

from __future__ import annotations

import re
import unicodedata

CURRENCY = r"(?:US\$|USD|U\.S\.\s?dollars?|dollars?|dólares|dolares|\$|€|EUR|euros?|£|GBP|MXN|TRY|THB|دولار(?:اً|ا)?|ريال|درهم)"
NUMBER = r"\d{1,3}(?:[ ,.  ٬]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
MONEY = re.compile(
    rf"(?:{CURRENCY})\s?(?P<a>{NUMBER})|(?P<b>{NUMBER})\s?(?:{CURRENCY})",
    re.IGNORECASE,
)
ANY_NUMBER = re.compile(NUMBER)
CITATION_MARK = re.compile(r"\[(\d{1,2})\]")


def _ascii_digits(text: str) -> str:
    """Arabic-Indic and other Unicode digits -> 0-9 (Arabic answers)."""
    out = []
    for ch in text:
        if ch.isdigit() and not ch.isascii():
            out.append(str(unicodedata.digit(ch)))
        else:
            out.append(ch)
    return "".join(out)


def parse_amount(raw: str) -> float:
    s = raw.replace(" ", " ").replace(" ", " ").replace("٬", ",").strip()
    # "18,995" / "18.995" / "18 995" -> grouping separators; "1,5" -> decimal.
    if re.fullmatch(r"\d{1,3}(?:[ ,.]\d{3})+(?:[.,]\d{1,2})?", s):
        m = re.fullmatch(r"(.*?)([.,]\d{1,2})?", s)
        whole, frac = m.group(1), m.group(2)
        whole = re.sub(r"[ ,.]", "", whole)
        return float(whole + (("." + frac[1:]) if frac else ""))
    return float(s.replace(",", "."))


def money_amounts(text: str) -> set[float]:
    text = _ascii_digits(text)
    found = set()
    for m in MONEY.finditer(text):
        raw = m.group("a") or m.group("b")
        try:
            found.add(parse_amount(raw))
        except ValueError:
            continue
    return found


def all_numbers(text: str) -> set[float]:
    text = _ascii_digits(text)
    out = set()
    for m in ANY_NUMBER.finditer(text):
        try:
            out.add(parse_amount(m.group(0)))
        except ValueError:
            continue
    return out


def unsupported_amounts(answer: str, cited_texts: list[str], user_message: str) -> set[float]:
    """Money amounts in the answer that no cited passage (or the user) stated."""
    allowed: set[float] = set()
    for text in cited_texts:
        allowed |= all_numbers(text)
    allowed |= all_numbers(user_message)
    return {a for a in money_amounts(answer) if a not in allowed}


GROUPED_MARKS = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})+)\]")


def clean_citations(answer: str, citations: list[int], valid: set[int]) -> tuple[str, list[int]]:
    """Keep only citations that exist; drop inline [n] markers that don't."""
    # "[1, 2]" -> "[1][2]" so each marker can become its own link.
    answer = GROUPED_MARKS.sub(lambda m: "".join(f"[{n.strip()}]" for n in m.group(1).split(",")), answer)
    kept = [n for n in dict.fromkeys(citations) if n in valid]
    inline = [int(n) for n in CITATION_MARK.findall(answer)]
    kept += [n for n in dict.fromkeys(inline) if n in valid and n not in kept]
    answer = CITATION_MARK.sub(lambda m: m.group(0) if int(m.group(1)) in valid else "", answer)
    return answer.strip(), kept
