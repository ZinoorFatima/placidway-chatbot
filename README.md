# PlacidWay Website Knowledge Chatbot

A chatbot that answers visitor questions **only** from 7 assigned PlacidWay pages, cites the page every answer came from, and says "I don't know, request a free quote" instead of guessing.

**Live demo:** `<your-vercel-url>` · **Test answers:** [TEST_RESULTS.md](TEST_RESULTS.md) · **Write-up:** [WRITEUP.md](WRITEUP.md)

The design priority is **accuracy over breadth**. Grounding isn't just requested in the prompt: it's **checked in code** before an answer is shown.

---

## How it works

```
                      ┌──────────────── ingestion (python -m app.ingest / admin refresh / weekly Action) ───────────────┐
 7 source URLs ──► polite fetcher ──► extractor ──► chunker ──► data/kb.json (+ Redis copy after a live refresh)
                   robots.txt (RFC 9309)  content only,   1 chunk per section,
                   clear User-Agent       tables → rows   page title + heading kept
                   1 request / second     "Label: value"  duplicates removed

 chat turn:
 user message + history
   │ 1. ROUTER (gemini-3.1-flash-lite) → language, standalone English question, 1-3 search queries, intent
   ▼
 2. BM25 search over 141 chunks → top 8 passages, numbered [1]..[8] for this turn
   ▼
 3. ANSWER (gemini-3.5-flash-lite) → JSON {status, answer, citations, medical_disclaimer, offer_quote}
   ▼
 4. CHECKS IN CODE (app/guards.py)
    · every citation must be one of the passages we sent
    · every money amount in the answer must appear in a cited passage
      (or be the user's own figure being corrected: "I heard it costs $50")
    · factual answers must cite something
    fail → one retry with the problem spelled out → still failing → safe "not in my pages, ask for a free quote"
   ▼
 5. reply + source links (URLs come from our knowledge base, never from the model)
    + disclaimer (once per chat) + "Get a free quote" lead form when relevant
    + unanswered questions logged as content gaps
```

### Why these choices

| Choice | Why |
|---|---|
| **Python + FastAPI** | Small, readable, typed request validation for free. One process serves the API and the chat page. |
| **Gemini Flash-Lite** (via the OpenAI-compatible API) | Fast (about 3-5 s per answer), strong in Spanish and Arabic, and has a usable free quota. On these questions it was as accurate as Gemini Flash at about half the latency; Flash's free tier allows only 20 requests a day. Each model setting is a fallback list (`ANSWER_MODEL=a,b,c`): a model that is overloaded or out of quota is skipped for the time the API says to wait. Any OpenAI-compatible provider (OpenAI, Groq, OpenRouter, local Ollama) works by changing `LLM_BASE_URL` and the model names; no code changes. |
| **Two model calls** (router + answer) | The router turns "¿y en Turquía?" into "ozone therapy price Turkey" using the chat history. That handles follow-ups *and* multilingual questions before retrieval, so retrieval can stay English-only. The router is the cheap model. |
| **BM25, not embeddings** | 141 chunks from 7 pages, full of exact terms (treatment names, "In-Patient", cities). Lexical search is accurate here, needs no vector DB or embedding calls, and its results are easy to explain. Chunks are indexed with their page title and section heading, which matters because the three package pages have identical section headings. |
| **Section-based chunking** | PlacidWay sections are self-contained ("Included in the In-Patient Program ($30,000 USD)"). Tables become one line per row ("Program Type: In-Patient Program \| Duration: 3 Weeks \| Total Cost (USD): $30,000"), so a price can never be separated from what it's the price of. |
| **Code-level checks** | The rubric says a bot that invents a price fails. A prompt can't guarantee that; a deterministic check that every amount exists in the cited text can. |
| **Stateless server, history in the browser** | Fits serverless hosting (Vercel). The client sends the last turns with each message. |
| **Vercel + optional Upstash Redis** | Free, always-on public URL. Redis (Vercel's Upstash integration, free tier) stores the gap log, leads and refreshed content so they survive across serverless instances. Without Redis the app falls back to local files. |

### Ingestion details

* **Only the 7 URLs** in [`app/config.py`](app/config.py). Links are never followed.
* **robots.txt**: [`app/ingest/robots.py`](app/ingest/robots.py) implements RFC 9309 longest-match. Python's `urllib.robotparser` applies rules in file order; PlacidWay's file starts with `Allow: /`, so the standard library would wrongly allow `/rfi/` and `/ajax/`.
* **User-Agent**: `PlacidWayKnowledgeBot/1.0 (AI Automation Engineer assessment; …)`. **Rate**: one request per second, including the robots.txt request; retries back off on 5xx/429.
* **Extraction** ([`app/ingest/extract.py`](app/ingest/extract.py)) keeps `.package-dt-main-row` (main column and clinic sidebar). It drops the menu, the video-call modal (about 150 time-zone options), quote forms, related-clinic widgets and the footer. It repairs stray Windows-1252 bytes in UTF-8 pages ("patient's", not "patient�s") and removes an unrendered template tag (`=$priceRange?>`). It also drops a price-list row that has a price but no procedure name, instead of letting the bot attribute that price to something.
* **Duplicates**: the clinic sidebar and reviews repeat on several pages; only the first copy is kept.

### Refreshing content

Three ways, all using the same code path ([`app/ingest/build.py`](app/ingest/build.py)):

1. **CLI:** `python -m app.ingest` rewrites `data/kb.json` only if a page's content hash changed.
2. **Live, no redeploy:** `POST /api/admin/refresh` with `Authorization: Bearer $ADMIN_TOKEN` re-fetches the pages (~10 s) and stores the new knowledge base in Redis. Every instance picks it up within 60 s.
3. **Scheduled:** [`.github/workflows/refresh-content.yml`](.github/workflows/refresh-content.yml) runs weekly (and on demand), commits `data/kb.json` if it changed, and Vercel redeploys.

If a page fails to fetch, its previous content is kept, so one bad request can't empty the bot's knowledge of that page.

### Nice-to-haves implemented

* **Answers in the user's language** (Spanish, Arabic, …) from English pages; right-to-left layout for Arabic.
* **Follow-ups** via chat history ("And what about recovery time?", "What about in Turkey?").
* **Medical disclaimer** once per conversation, only when the topic is medical.
* **Lead capture**: a "Get a free quote" button opens a name/email/message form with a consent checkbox. Leads are saved (`GET /api/admin/leads`).
* **Content-gap log**: every `not_in_content`, `partial` or failed-check answer is logged with the question and what was retrieved (`GET /api/admin/unanswered`).

---

## Run it locally

Requires Python 3.11+.

```bash
python -m venv .venv
```

```bash
.venv/Scripts/activate        # Windows; on macOS/Linux: source .venv/bin/activate
```

```bash
pip install -r requirements-dev.txt
```

```bash
cp .env.example .env          # then set LLM_API_KEY (free key: https://aistudio.google.com/apikey) and ADMIN_TOKEN
```

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. The knowledge base is already built (`data/kb.json`). To re-fetch the pages: `python -m app.ingest`.

```bash
pytest -q                                   # 19 offline tests, no key needed
```

```bash
python scripts/run_test_questions.py        # the 8 assessment questions → TEST_RESULTS.md
```

## Deploy to Vercel

1. Push this repository to GitHub and import it in Vercel (framework preset: **Other**). `vercel.json` routes every request to the FastAPI app in `api/index.py`.
2. In **Settings → Environment Variables** set `LLM_API_KEY` and `ADMIN_TOKEN`.
3. Recommended: **Storage → Upstash for Redis** (free) and connect it to the project. This adds `KV_REST_API_URL` and `KV_REST_API_TOKEN`, so the gap log, leads and live refreshes persist.
4. Deploy, then check `https://<your-app>.vercel.app/api/health`.

## API

| Method & path | Purpose |
|---|---|
| `GET /` | Chat page |
| `POST /api/chat` | `{message, history[], disclaimer_shown}` → `{answer, status, sources[], offer_quote, quote_url, disclaimer, language}`. Add `"debug": true` to see the rewritten question and retrieved sections. |
| `POST /api/lead` | `{name, email, message, consent}` |
| `GET /api/health` | Status, knowledge-base version and the source pages |
| `POST /api/admin/refresh` | Re-fetch the pages (Bearer `ADMIN_TOKEN`) |
| `GET /api/admin/unanswered` | Content-gap log (Bearer `ADMIN_TOKEN`) |
| `GET /api/admin/leads` | Saved quote requests (Bearer `ADMIN_TOKEN`) |
| `GET /api/docs` | OpenAPI docs |

`status` is one of `answered`, `partial`, `not_in_content`, `out_of_scope`, `medical_advice`, `cannot_do`, `greeting`, `fallback` (a failed check replaced the answer) and `error` (the model was unreachable).

## Project layout

```
app/
  config.py          source URLs, settings from env (no secrets in code)
  ingest/            fetch.py (polite HTTP), robots.py, extract.py, chunk.py, build.py (CLI + refresh)
  retrieval.py       BM25 index
  prompts.py         router and answer prompts + JSON schemas
  llm.py             OpenAI-compatible JSON client (Gemini by default)
  guards.py          citation and price checks
  chat.py            the chat turn pipeline
  kb.py              in-memory knowledge base, live refresh propagation
  store.py           Upstash Redis REST or local-file storage
  main.py            FastAPI routes, rate limiting, admin auth
static/              chat UI (plain HTML/CSS/JS, no build step)
api/index.py         Vercel entry point
data/kb.json         the built knowledge base (141 chunks)
scripts/run_test_questions.py
tests/               offline tests: ingestion, guards, retrieval, pipeline with a fake model
```

## Tools and models

* **LLM:** Google Gemini `gemini-3.5-flash-lite` (answers) and `gemini-3.1-flash-lite` (query routing), each with fallbacks, temperature 0, JSON-schema output, low reasoning effort.
* **Libraries:** FastAPI, httpx, BeautifulSoup + lxml, the OpenAI Python SDK (as a client for Gemini's OpenAI-compatible endpoint), pytest.
* **Hosting:** Vercel (Python serverless function) + Upstash Redis.
* **AI coding assistant:** Claude Code helped write this code; every part is explained above.
