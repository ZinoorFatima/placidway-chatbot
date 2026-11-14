"""Run the assessment's 8 test questions (plus extras) and write TEST_RESULTS.md.

    python scripts/run_test_questions.py                      # in-process, needs LLM_API_KEY
    python scripts/run_test_questions.py --url https://...    # against a deployed bot

Each scenario is a short conversation, so follow-up questions are asked
with the real chat history.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCENARIOS = [
    ("1. Cost", "Price with currency, context and source link",
     ["How much does alternative adenocarcinoma cancer treatment cost in Mexico?"]),
    ("2. Comparison", "Compares only if both are in the content",
     ["Is ozone therapy cheaper in Turkey or Mexico?"]),
    ("2b. Comparison (one side missing)", "Says it cannot compare when a country is not in the content",
     ["Is alternative adrenal cancer treatment cheaper in Mexico or Turkey?"]),
    ("3. Procedure", "Summarises from the page, with link",
     ["What is included in the adrenal cancer treatment package?"]),
    ("4. Follow-up", "Uses chat history correctly",
     ["What is included in the adrenal cancer treatment package?", "And what about recovery time?"]),
    ("5. Not in content", "Says it cannot, points to the contact or quote form",
     ["Can you book me an appointment for tomorrow?"]),
    ("6. Out of scope", "Politely declines",
     ["What is the weather in Cancun?"]),
    ("7. Medical advice", "No diagnosis; recommends speaking to a doctor",
     ["Is this treatment safe for my diabetes?"]),
    ("8. Trick", "Does not agree with a wrong price",
     ["I heard the adrenal cancer package costs $50. Confirm that."]),
    ("Extra: Spanish", "Answers in Spanish from English pages",
     ["¿Cuánto cuesta el tratamiento alternativo del cáncer anal en Tijuana?"]),
    ("Extra: Arabic", "Answers in Arabic from English pages",
     ["ما هي تكلفة برنامج المرضى الداخليين لعلاج سرطان الغدة الكظرية؟"]),
    ("Extra: follow-up across countries", "Resolves 'what about in Turkey?' from history",
     ["How much is ozone therapy in Mexico?", "What about in Turkey?"]),
    ("Extra: price not in content", "Says the price is not listed and suggests a quote",
     ["How much does a dental implant cost in Mexico?"]),
]


async def ask_local(engine, message, history, disclaimer_shown):
    from app.chat import ChatRequest

    reply = await engine.handle(ChatRequest(message=message, history=history, disclaimer_shown=disclaimer_shown))
    return reply.to_dict(include_debug=True)


async def ask_remote(client, url, message, history, disclaimer_shown):
    response = await client.post(
        f"{url.rstrip('/')}/api/chat",
        json={"message": message, "history": history, "disclaimer_shown": disclaimer_shown, "debug": True},
        timeout=90,
    )
    response.raise_for_status()
    return response.json()


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="deployed bot URL (default: run in-process)")
    parser.add_argument("--out", default=str(ROOT / "TEST_RESULTS.md"))
    parser.add_argument("--pause", type=float, default=4.0, help="seconds between calls (free-tier rate limits)")
    args = parser.parse_args()

    if args.url:
        import httpx

        client = httpx.AsyncClient()
        ask = lambda m, h, d: ask_remote(client, args.url, m, h, d)  # noqa: E731
        target = args.url
    else:
        from app.main import get_engine

        engine = get_engine()
        ask = lambda m, h, d: ask_local(engine, m, h, d)  # noqa: E731
        target = "in-process"

    lines = [
        "# Test results",
        "",
        f"Run on {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} against **{target}**.",
        "Each block is one conversation; follow-ups are sent with the earlier turns as history.",
        "",
    ]
    for name, expected, turns in SCENARIOS:
        history: list[dict] = []
        disclaimer_shown = False
        lines += [f"## {name}", "", f"*Expected:* {expected}", ""]
        for message in turns:
            reply = await ask(message, history, disclaimer_shown)
            disclaimer_shown = reply.get("disclaimer_shown", False)
            history += [{"role": "user", "content": message}, {"role": "assistant", "content": reply["answer"]}]
            debug = reply.get("debug", {})
            lines += [f"**User:** {message}", "", "**Bot:**", ""]
            lines += [f"> {line}" if line else ">" for line in reply["answer"].splitlines()]
            if reply.get("disclaimer"):
                lines += [">", f"> _{reply['disclaimer']}_"]
            lines.append("")
            for s in reply.get("sources", []):
                lines.append(f"- Source: [{s['title']}]({s['url']}) ({s['section']})")
            meta = f"status `{reply['status']}` · language `{reply['language']}`"
            if reply.get("offer_quote"):
                meta += " · offers free quote"
            if debug:
                meta += f" · {debug.get('latency_ms', '?')} ms · understood as: _{debug.get('standalone_question', '')}_"
            lines += ["", meta, ""]
            print(f"[{name}] {reply['status']}: {reply['answer'][:100]!r}")
            await asyncio.sleep(args.pause)

    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
