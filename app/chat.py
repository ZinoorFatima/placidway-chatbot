"""One chat turn: route -> retrieve -> answer -> verify -> respond.

    message + history
        │  router model: language, standalone English question, search queries, intent
        ▼
    BM25 over chunks (one search per query, best score per chunk)
        │  top passages, numbered [1]..[n] for this turn only
        ▼
    answer model: JSON {status, answer, citations, medical_disclaimer, offer_quote}
        │
        ▼  checks in code (app/guards.py)
    citations must exist · money amounts must appear in cited passages
        │  fail → one corrective retry → safe fallback
        ▼
    reply + source links (URLs come from our KB, never from the model)
"""

from __future__ import annotations

import html
import logging
import time
from dataclasses import dataclass, field

from app import prompts
from app.config import QUOTE_URL, Settings
from app.guards import clean_citations, unsupported_amounts
from app.kb import KnowledgeBase
from app.llm import JSONModel, LLMError
from app.store import Store

log = logging.getLogger(__name__)

TOP_K = 10
ANSWERING_STATUSES = {"answered", "partial"}
GAP_STATUSES = {"not_in_content", "partial", "fallback"}

DISCLAIMERS = {
    "en": "This information is general and comes from PlacidWay's pages; it is not medical advice. Please discuss your situation with your own doctor.",
    "es": "Esta información es general y proviene de las páginas de PlacidWay; no es un consejo médico. Consulte su situación con su propio médico.",
    "ar": "هذه المعلومات عامة ومأخوذة من صفحات PlacidWay، وليست نصيحة طبية. يرجى مناقشة حالتك مع طبيبك.",
    "fr": "Ces informations sont générales et proviennent des pages de PlacidWay ; elles ne constituent pas un avis médical. Parlez-en à votre médecin.",
    "pt": "Estas informações são gerais e vêm das páginas da PlacidWay; não são aconselhamento médico. Converse com o seu médico.",
}

FALLBACKS = {
    "en": "I couldn't find that in the PlacidWay pages I have, so I don't want to guess. PlacidWay can give you accurate details in a free, personalized quote.",
    "es": "No encontré esa información en las páginas de PlacidWay que tengo y no quiero adivinar. PlacidWay puede darle los detalles exactos en una cotización gratuita y personalizada.",
    "ar": "لم أجد هذه المعلومة في صفحات PlacidWay المتاحة لدي، ولا أريد التخمين. يمكن لـ PlacidWay تزويدك بالتفاصيل الدقيقة في عرض سعر مجاني ومخصص.",
    "fr": "Je n'ai pas trouvé cette information dans les pages PlacidWay dont je dispose, et je ne veux pas deviner. PlacidWay peut vous donner des détails précis dans un devis gratuit et personnalisé.",
    "pt": "Não encontrei essa informação nas páginas da PlacidWay que tenho e não quero adivinhar. A PlacidWay pode dar detalhes exatos num orçamento gratuito e personalizado.",
}

UNAVAILABLE = {
    "en": "Sorry, I'm having trouble answering right now. Please try again in a moment, or contact PlacidWay directly for a free quote.",
}


@dataclass
class ChatRequest:
    message: str
    history: list[dict] = field(default_factory=list)
    disclaimer_shown: bool = False
    session_id: str = ""


@dataclass
class ChatResponse:
    answer: str
    status: str
    language: str
    sources: list[dict]
    offer_quote: bool
    quote_url: str
    disclaimer: str | None
    disclaimer_shown: bool
    debug: dict

    def to_dict(self, include_debug: bool = False) -> dict:
        data = {
            "answer": self.answer,
            "status": self.status,
            "language": self.language,
            "sources": self.sources,
            "offer_quote": self.offer_quote,
            "quote_url": self.quote_url,
            "disclaimer": self.disclaimer,
            "disclaimer_shown": self.disclaimer_shown,
        }
        if include_debug:
            data["debug"] = self.debug
        return data


def _lang(code: str) -> str:
    return (code or "en").lower()[:2]


class ChatEngine:
    def __init__(self, kb: KnowledgeBase, llm: JSONModel, store: Store, settings: Settings):
        self.kb, self.llm, self.store, self.settings = kb, llm, store, settings

    async def _route(self, req: ChatRequest) -> dict:
        try:
            routed = await self.llm.complete_json(
                self.settings.router_model,
                prompts.ROUTER_SYSTEM,
                prompts.router_user_prompt(req.history, req.message),
                prompts.ROUTER_SCHEMA,
            )
        except LLMError as exc:
            # Degrade gracefully: search with the raw message.
            log.warning("router failed, using raw message: %s", exc)
            routed = {}
        queries = [q for q in routed.get("search_queries", []) if isinstance(q, str) and q.strip()][:3]
        standalone = str(routed.get("standalone_question") or req.message)
        return {
            "language": _lang(str(routed.get("language", "en"))),
            "standalone_question": standalone,
            "search_queries": queries or [standalone],
            "intent": routed.get("intent", "information"),
        }

    async def _answer(self, req: ChatRequest, route: dict, passages: list[dict], feedback: str = "") -> dict:
        return await self.llm.complete_json(
            self.settings.answer_model,
            prompts.ANSWER_SYSTEM,
            prompts.answer_user_prompt(
                passages, req.history, req.message, route["standalone_question"], route["language"], feedback
            ),
            prompts.ANSWER_SCHEMA,
        )

    def _check(self, reply: dict, passages: list[dict], user_message: str) -> tuple[dict, str]:
        """Return (cleaned reply, problem). An empty problem means it passed."""
        valid = set(range(1, len(passages) + 1))
        raw_citations = [c for c in reply.get("citations", []) if isinstance(c, int)]
        # Models occasionally HTML-escape accents ("c&#225;ncer"); the UI escapes
        # text itself, so decode them here.
        text = html.unescape(str(reply.get("answer", "")))
        answer, citations = clean_citations(text, raw_citations, valid)
        reply = {**reply, "answer": answer, "citations": citations}
        status = reply.get("status", "answered")

        if status in ANSWERING_STATUSES and not citations:
            return reply, "The answer states facts but cites no source. Cite the sources you used, or say the information is not in the content."
        # The model sees each passage's page title and section heading too,
        # and headings carry prices ("Included in the In-Patient Program ($30,000 USD)").
        cited_texts = [
            f"{passages[n - 1]['page_title']}\n{passages[n - 1]['heading']}\n{passages[n - 1]['text']}" for n in citations
        ]
        bad = unsupported_amounts(answer, cited_texts, user_message)
        if bad:
            amounts = ", ".join(f"{a:,.0f}" for a in sorted(bad))
            return reply, (
                f"These amounts are not in the sources you cited: {amounts}. "
                "Use only prices that appear in the cited sources, exactly as written, or say the price is not listed."
            )
        if not answer:
            return reply, "The answer was empty."
        return reply, ""

    async def handle(self, req: ChatRequest) -> ChatResponse:
        started = time.perf_counter()
        await self.kb.ensure_fresh()
        route = await self._route(req)
        hits = self.kb.index.search(route["search_queries"] + [route["standalone_question"]], k=TOP_K)
        passages = [h.chunk for h in hits]
        language = route["language"]

        reply: dict | None = None
        problem = ""
        try:
            reply = await self._answer(req, route, passages)
            reply, problem = self._check(reply, passages, req.message)
            if problem:
                log.info("answer failed checks (%s); retrying once", problem)
                reply = await self._answer(req, route, passages, feedback=problem)
                reply, problem = self._check(reply, passages, req.message)
        except LLMError as exc:
            log.error("answer model failed: %s", exc)
            return ChatResponse(
                answer=UNAVAILABLE["en"],
                status="error",
                language=language,
                sources=[],
                offer_quote=True,
                quote_url=QUOTE_URL,
                disclaimer=None,
                disclaimer_shown=req.disclaimer_shown,
                debug={"error": str(exc)},
            )

        if problem:
            # Still failing after a retry: never show an unverified answer.
            status = "fallback"
            answer = FALLBACKS.get(language, FALLBACKS["en"])
            citations: list[int] = []
            offer_quote = True
            medical = False
        else:
            status = reply.get("status", "answered")
            answer = reply["answer"]
            citations = reply["citations"]
            offer_quote = bool(reply.get("offer_quote")) or status in {"not_in_content", "cannot_do"}
            # The router classifies intent independently; a personal medical
            # question always gets the medical handling, whatever the answer model said.
            if route["intent"] == "medical_advice":
                status = "medical_advice"
            medical = bool(reply.get("medical_disclaimer")) or status == "medical_advice"

        # One link per page; "ns" lists every passage number that points at
        # it, so inline [n] markers in the answer can all become links.
        sources: list[dict] = []
        by_url: dict[str, dict] = {}
        for n in citations:
            chunk = passages[n - 1]
            if chunk["url"] in by_url:
                by_url[chunk["url"]]["ns"].append(n)
                continue
            entry = {"n": n, "ns": [n], "title": chunk["page_title"], "url": chunk["url"], "section": chunk["heading"]}
            by_url[chunk["url"]] = entry
            sources.append(entry)

        disclaimer = None
        if medical and not req.disclaimer_shown:
            disclaimer = DISCLAIMERS.get(language, DISCLAIMERS["en"])

        latency_ms = int((time.perf_counter() - started) * 1000)
        if status in GAP_STATUSES:
            await self.store.append(
                "unanswered",
                {
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "question": req.message[:500],
                    "standalone_question": route["standalone_question"][:500],
                    "language": language,
                    "status": status,
                    "problem": problem,
                    "top_sections": [f"{p['page_title']} > {p['heading']}" for p in passages[:3]],
                    "kb_version": self.kb.version,
                },
            )

        return ChatResponse(
            answer=answer,
            status=status,
            language=language,
            sources=sources,
            offer_quote=offer_quote,
            quote_url=QUOTE_URL,
            disclaimer=disclaimer,
            disclaimer_shown=req.disclaimer_shown or disclaimer is not None,
            debug={
                "intent": route["intent"],
                "standalone_question": route["standalone_question"],
                "search_queries": route["search_queries"],
                "retrieved": [f"{p['page_title']} > {p['heading']}" for p in passages],
                "latency_ms": latency_ms,
                "kb_version": self.kb.version,
            },
        )
