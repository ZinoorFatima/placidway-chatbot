# Write-up: limitations and next steps

## Known limitations

* **The price check covers money, not every fact.** Amounts in an answer are verified against the cited text in code. Other claims (what a package includes, eligibility, durations) rely on the prompt, the citations and temperature 0. A wrong but cited sentence about inclusions would not be caught automatically.
* **Lexical retrieval.** BM25 works well for this small, term-heavy corpus, but a paraphrase that shares no words with the page ("Do they feed you?" vs "three nutritious meals daily") depends on the router's query rewriting to bridge the gap.
* **The comparison page shows six clinics.** Its "Load More" list comes from `/ajax/`, which robots.txt disallows, so the bot only knows the clinics in the page HTML and says so when asked about others.
* **Source content quirks are kept as published.** One price-list row has a price but no treatment name (dropped). The price-list page shows a blank price range caused by a template bug (the tag is removed). The three package pages are near-identical, so mixing them up is the main retrieval risk. Page titles are weighted to prevent it, and the answer prompt shows each passage's page title.
* **Free-tier model limits.** Gemini's free tier caps requests per minute and per day. Each question uses two calls (three if a check triggers a retry). Heavy testing can hit the limit; the bot then shows a friendly error with the quote link rather than failing silently.
* **Lead capture stores requests; it does not send them anywhere.** In production it would post to PlacidWay's CRM.
* **Rate limiting is per serverless instance**, not global.

## With another week

1. **Claim-level verification.** Split each answer into claims and check each against its cited passage with a small entailment step, as is already done for prices. Then remove or rewrite unsupported sentences instead of falling back to "I don't know" for the whole answer.
2. **An evaluation set.** About 60 questions with expected facts and source pages: the 8 assessment types, paraphrases, Spanish and Arabic, and adversarial wrong-premise questions. Run it in CI so prompt or retrieval changes can't silently regress accuracy.
3. **Hybrid retrieval.** Add multilingual embeddings next to BM25 and fuse the two rankings with Reciprocal Rank Fusion, for paraphrased questions.
4. **Structured price table.** Extract every price into typed records (treatment, program, amount, currency, qualifier, page). Then answer cost questions straight from those records, and run comparisons over them deterministically instead of in the model.
5. **Streaming replies** for perceived speed, and a small admin page for the gap log and leads instead of JSON endpoints.
6. **Change detection.** Diff each refresh and alert when a price changes or a page layout breaks extraction (e.g. a page suddenly yields far fewer chunks).
