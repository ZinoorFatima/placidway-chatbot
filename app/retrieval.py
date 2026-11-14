"""BM25 retrieval over the knowledge-base chunks.

Why BM25 and not embeddings: the corpus is ~160 chunks from 7 pages, and
the questions are full of exact terms (treatment names, "In-Patient",
"price", city names) that lexical matching handles well and explainably.
Multilingual questions and follow-ups are handled *before* retrieval: the
router model rewrites every question into a standalone English search
query, so "¿y en Turquía?" becomes "ozone therapy price Turkey".
Each chunk is indexed together with its page title and section heading.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORDS = set(
    """a an and are as at be but by can do does for from has have how i if in into is it its me my
    of on or our so than that the their them then there these they this to us was we what when where
    which who why will with you your about would could should any all also just""".split()
)

SIDEBAR_HEADING = "Clinic facts"
SPECIFIC_IDF = 1.8  # roughly: the word appears in under ~1/6 of chunks

# Words that tell us which page type is likely to hold the answer.
PAGE_TYPE_HINTS = {
    "price_list": {"price", "cost", "costs", "how much", "usd", "$", "fee", "fees", "cheap", "cheaper", "expensive"},
    "price_comparison": {"cheaper", "compare", "comparison", "average", "turkey", "thailand", "abroad", "countries", "ozone"},
    "clinic_videos": {"video", "videos", "watch", "youtube", "testimonial"},
}


# Word families the suffix rules below can't join on their own.
NORMALIZE = {"inclusion": "include", "inclusions": "include", "exclusion": "exclude", "exclusions": "exclude",
             "prices": "price", "pricing": "price", "costs": "cost", "fees": "fee"}


def _stem(token: str) -> str:
    token = NORMALIZE.get(token, token)
    for suffix in ("ies", "ing", "es", "ed", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            token = token[: -len(suffix)] + ("y" if suffix == "ies" else "")
            break
    # include / included / includes -> includ
    return token[:-1] if len(token) > 4 and token.endswith("e") else token


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower().replace(",", ""))
    return [_stem(t) for t in tokens if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


@dataclass
class Hit:
    chunk: dict
    score: float


class BM25Index:
    def __init__(self, chunks: list[dict], k1: float = 1.4, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.docs: list[Counter] = []
        for c in chunks:
            # Title and heading are repeated so they weigh more than body text.
            # The title matters most for the three package pages, whose
            # sections have identical headings ("Included in the In-Patient
            # Program") and differ only by which cancer the page is about.
            fielded = f"{c['page_title']} {c['page_title']} {c['heading']} {c['heading']} {c['text']}"
            self.docs.append(Counter(tokenize(fielded)))
        self.title_terms = [set(tokenize(c["page_title"])) for c in chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_len = (sum(self.lengths) / len(self.lengths)) if self.lengths else 1.0
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def _score(self, query_terms: list[str], i: int) -> float:
        doc, length = self.docs[i], self.lengths[i]
        score = 0.0
        for term in query_terms:
            tf = doc.get(term)
            if not tf:
                continue
            norm = tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / self.avg_len))
            score += self.idf.get(term, 0.0) * norm
        return score

    def search(self, queries: list[str], k: int = 8) -> list[Hit]:
        """Score each query separately and keep each chunk's best score.

        Several short queries ("adrenal package price", "in-patient program
        includes") retrieve better than one long query, where common words
        drown out the specific ones.
        """
        best: dict[int, float] = {}
        joined = " ".join(queries).lower()
        # Rare query words that name a page ("anal", "adrenal", "videos")
        # pull that page's chunks up, so a generic sub-query ("what is
        # included") can't fill the results with another page's sections.
        all_terms = {t for q in queries for t in tokenize(q)}
        specific = {t for t in all_terms if self.idf.get(t, 0) >= SPECIFIC_IDF}
        for query in queries:
            terms = tokenize(query)
            if not terms:
                continue
            for i in range(len(self.docs)):
                s = self._score(terms, i)
                if s > 0 and s > best.get(i, 0.0):
                    best[i] = s
        for i in list(best):
            chunk = self.chunks[i]
            hints = PAGE_TYPE_HINTS.get(chunk["page_type"], set())
            if any(h in joined for h in hints):
                best[i] *= 1.25
            if specific & self.title_terms[i]:
                best[i] *= 1.5
            # The sidebar is a list of every package and video title, so it
            # matches almost any query; it should win only when nothing better does.
            if chunk["heading"].startswith(SIDEBAR_HEADING):
                best[i] *= 0.55
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)[:k]
        return [Hit(self.chunks[i], score) for i, score in ranked]
