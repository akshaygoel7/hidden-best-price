# Hidden Best Price

**Gemini-powered smart deal assistant — find the real best deal, not just the lowest listed price.**

Online shoppers compare *listed* prices, but the real payable amount is hidden across coupon codes, bank offers, minimum-spend rules, vouchers, exclusions and cashback scattered across Amazon, Flipkart, Croma, Reliance Digital and Paytm. **Hidden Best Price** computes the actual effective price *for your context* (bank, card type, payment method, new user, exchange) and explains which deal wins and why.

- **Public demo (GitHub Pages):** https://akshaygoel7.github.io/hidden-best-price/
- **Demo video:** [`demo/demo.mp4`](demo/demo.mp4) (also attached to the Kaggle writeup)
- **Pitch deck:** see the Kaggle writeup / project submission

## What it does

1. You type a natural-language query ("iPhone 17 256 GB black") and pick your context (HDFC / credit / card / not new user / no exchange).
2. **Gemini 3.5 Flash** parses the query and reads the messy offer fine print for each retailer, returning strict schema-validated JSON: benefit type, value, percent/amount, cap, minimum spend, bank, card type, payment method, new-user flag, exclusions, clubbable, validity, confidence.
3. A **deterministic pricing engine** (pure Python, no LLM math) checks eligibility against your context, applies caps/min-spend/exclusions, keeps **cashback separate from payable-now**, and ranks stores by effective price with a full savings breakdown and per-check ✓/✗ reasoning.
4. The **Offer Lab** lets you paste any offer text and see Gemini's structured extraction live.

## Why this design

- **Gemini extracts; code calculates.** Hallucinated numbers cannot change a price result.
- **Cashback ≠ instant discount.** `effective_price = payable_now − cashback`, so comparisons can't double-count.
- **Prompt-injection defense.** Offer text and queries are treated as untrusted data; the schema constrains outputs; the eval suite includes injection attempts (E16, E17); the engine clamps discounts to the listed price.
- **Uncertain fields are flagged, never invented** (0/empty/false defaults + `confidence`).

## Run locally

```bash
printf '%s' 'YOUR_GEMINI_API_KEY' > ~/.gemini_api_key && chmod 600 ~/.gemini_api_key
python3 app.py            # http://127.0.0.1:8000  (zero dependencies)
```

Or pass the key via `GEMINI_API_KEY` env var. Model defaults to `gemini-3.5-flash` (`GEMINI_MODEL` to override).
Successful extractions are cached in `data/extract_cache.json` for fast, repeatable demos.

### API

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | status, model, key presence, counts |
| `GET /api/search?q=&bank=&card=&payment=&new_user=&exchange=` | product match → Gemini extraction → deterministic ranking |
| `POST /api/extract {"text": "..."}` | Offer Lab: Gemini structured extraction of one offer |

## Tests & evaluation

```bash
python3 tests/test_pricing.py     # 12 deterministic engine unit tests
python3 eval/run_eval.py          # 24 eval cases: extraction, query parsing, engine, prompt-injection
```

- `eval/eval_cases.json`: 17 offer-extraction cases (incl. 2 prompt-injection), 3 query-parsing cases, 4 engine cases.
- Eval uses live Gemini when a text isn't cached, and the cache otherwise.

## Project layout

```
app.py                  zero-dependency server + Gemini client + pricing engine
static/index.html       single-page UI (search, context controls, cards, Offer Lab)
data/offers.json        labelled illustrative sample feed: 4 products, 17 offers, 5 retailers
data/extract_cache.json Gemini extractions cached at build time (also used by the static demo)
eval/eval_cases.json    24 eval cases  ·  eval/run_eval.py harness
tests/test_pricing.py   12 unit tests for the pricing engine
scripts/build_pages.py  builds docs/index.html (static GitHub Pages demo with a JS port of the engine)
docs/index.html         self-contained static demo (GitHub Pages)
docs/cover.png          cover image
demo/demo.mp4           demo video
DECISIONS.md            engineering decisions
```

## Google stack

- **Gemini API (Gemini 3.5 Flash)** — query understanding + offer extraction (structured output via `responseSchema`, temperature 0). Used live in this MVP.
- **Google AI Studio / Cloud Run / Firebase (Firestore + Hosting) / Google Search grounding** — planned deployment path: containerize `app.py` on Cloud Run, serve the UI + offer/price data from Firebase, use grounding to verify offer freshness. (Not deployed in this sprint: the event sandbox account and Cloud Run were unavailable on the build machine.)

## Limitations (honest)

- The 4 products / 17 offers are an **illustrative labelled sample feed**; prices are timestamped and marked illustrative. No retailer scraping — a pluggable connector would use permitted APIs/affiliate feeds.
- Final payable price can vary by account, city and offer T&C — the UI tells users to confirm at checkout.
- The GitHub Pages demo is a static snapshot: it reuses Gemini extractions cached at build time and runs the pricing engine in the browser; the live server calls Gemini for every new offer text.
