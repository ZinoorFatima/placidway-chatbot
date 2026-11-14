"""The chat pipeline with a scripted fake model: no network, no key."""

import asyncio

from app.chat import FALLBACKS, ChatEngine, ChatRequest
from app.config import get_settings
from app.kb import KnowledgeBase
from app.llm import LLMError
from app.store import FileStore


class ScriptedLLM:
    """Returns the router reply, then each scripted answer in turn."""

    def __init__(self, answers, router=None):
        self.router = router or {
            "language": "en",
            "standalone_question": "How much does the adrenal cancer package cost?",
            "search_queries": ["adrenal cancer package price", "adrenal program cost"],
            "intent": "price",
        }
        self.answers = list(answers)
        self.calls = []

    async def complete_json(self, model, system, user, schema):
        self.calls.append(user)
        if "LATEST USER MESSAGE:\n" in user:  # router prompt
            return self.router
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def run(engine, message, **kw):
    return asyncio.run(engine.handle(ChatRequest(message=message, **kw)))


def make_engine(tmp_path, llm):
    store = FileStore(tmp_path)
    return ChatEngine(KnowledgeBase(store), llm, store, get_settings()), store


def _cited_price_answer(n=1, text="The Out-Patient Program costs $18,995 USD for 3 weeks [1]."):
    return {"status": "answered", "answer": text, "citations": [n], "medical_disclaimer": False, "offer_quote": False}


def _passage_number_with(llm_user_prompt: str, needle: str) -> int:
    for block in llm_user_prompt.split("\n\n["):
        if needle in block:
            return int(block.split("]", 1)[0].lstrip("["))
    raise AssertionError(f"{needle!r} not in any passage")


def test_grounded_answer_returns_source_links(tmp_path):
    class Answering(ScriptedLLM):
        async def complete_json(self, model, system, user, schema):
            if "SOURCES:" in user:
                n = _passage_number_with("\n\n" + user.split("SOURCES:\n", 1)[1], "$18,995")
                return _cited_price_answer(n, f"The Out-Patient Program costs $18,995 USD [{n}].")
            return await super().complete_json(model, system, user, schema)

    engine, _ = make_engine(tmp_path, Answering([]))
    reply = run(engine, "How much is the adrenal package?")
    assert reply.status == "answered"
    assert "$18,995" in reply.answer
    assert reply.sources and reply.sources[0]["url"].startswith("https://www.placidway.com/")


def test_invented_price_is_retried_then_replaced_by_fallback(tmp_path):
    invented = _cited_price_answer(1, "It costs $9,999 [1].")
    engine, store = make_engine(tmp_path, ScriptedLLM([invented, invented]))
    reply = run(engine, "How much is the adrenal package?")
    assert reply.status == "fallback"
    assert reply.answer == FALLBACKS["en"]
    assert "9,999" not in reply.answer and reply.offer_quote
    logged = asyncio.run(store.recent("unanswered"))
    assert logged and logged[0]["status"] == "fallback"


def test_answer_without_citations_is_not_shown(tmp_path):
    uncited = {"status": "answered", "answer": "It is very affordable.", "citations": [],
               "medical_disclaimer": False, "offer_quote": False}
    engine, _ = make_engine(tmp_path, ScriptedLLM([uncited, uncited]))
    assert run(engine, "Is it affordable?").status == "fallback"


def test_not_in_content_is_logged_and_offers_quote(tmp_path):
    reply_json = {"status": "not_in_content", "answer": "That isn't on the PlacidWay pages I have.",
                  "citations": [], "medical_disclaimer": False, "offer_quote": False}
    engine, store = make_engine(tmp_path, ScriptedLLM([reply_json]))
    reply = run(engine, "How much is a dental implant in Mexico?")
    assert reply.status == "not_in_content" and reply.offer_quote
    assert asyncio.run(store.recent("unanswered"))[0]["question"].startswith("How much is a dental")


def test_medical_disclaimer_is_shown_once(tmp_path):
    medical = {"status": "medical_advice", "answer": "I can't advise on that; please ask your doctor.",
               "citations": [], "medical_disclaimer": True, "offer_quote": False}
    engine, _ = make_engine(tmp_path, ScriptedLLM([medical, medical]))
    first = run(engine, "Is this safe for my diabetes?")
    assert first.disclaimer and first.disclaimer_shown
    second = run(engine, "And with high blood pressure?", disclaimer_shown=True)
    assert second.disclaimer is None and second.disclaimer_shown


def test_model_outage_gives_friendly_error(tmp_path):
    engine, _ = make_engine(tmp_path, ScriptedLLM([LLMError("timeout")]))
    reply = run(engine, "How much is the adrenal package?")
    assert reply.status == "error" and reply.offer_quote
