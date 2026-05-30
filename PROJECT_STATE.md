# Pharma Competitor Intelligence — Project State / Handoff

A B2B GTM competitive-intelligence platform for pharma commercial / market-access
teams. Tracks competitor drugs across 4 pillars + generates sales battlecards.

## Stack
- **Backend:** Python + FastAPI (`backend/app.py`), run with uvicorn.
- **Frontend:** plain HTML/CSS/JS in `frontend/` (NO React/build step), served by
  FastAPI StaticFiles at `/`.
- **Data:** Bright Data (Web Unlocker, SERP API, LinkedIn Jobs Scraper, Browser API)
  + native public APIs (ClinicalTrials.gov v2, openFDA, FDA Orange Book).
- **LLM:** AI/ML API (OpenAI-compatible) model `gpt-4o-mini` — primary; Gemini fallback;
  rule-based fallback. All keys are in `backend/config.py`.
- **Storage:** local JSON history files in `data/` (per module) for change detection.
  Optional Cognee memory layer (OFF by default).

## How to run
```
cd backend
python -m uvicorn app:app --port 8000      # NOTE: run WITHOUT --reload
```
Open http://localhost:8000/ . IMPORTANT:
- Run **without `--reload`** (a file save kills background watchlist/scrape threads).
- After ANY backend code change, **restart** the server manually (no auto-reload).
- After CSS/JS changes, bump the `?v=N` query in the `<link>`/`<script>` tags (currently v=5)
  or hard-refresh (Ctrl+F5) — browser caches aggressively.

## API keys (in backend/config.py)
- `BRIGHT_DATA_API_KEY` (zone `web_unlocker1`) — set
- `AIML_API_KEY` (model gpt-4o-mini) — set
- `GEMINI_API_KEY` — set (fallback only)
- `BRIGHT_DATA_LINKEDIN_DATASET = gd_lpfll7v5hcqtkxl6l` — LinkedIn Jobs Scraper
- `BROWSER_CDP_URL` — Bright Data Scraping Browser (fallback for JS pages)

## The 4 pillars + status
| Module | Endpoint | Data source | Status |
|---|---|---|---|
| **Market Access** (Phase 1) | POST `/market-access` | GoodRx (declared URL), PR Newswire list price (SERP), NovoCare copay (declared), formulary tier/restrictions from validated PDFs (curated IBX+UHC, all 7 drugs) + SERP-discovery fallback, procurement (SERP+verify) | LIVE, validated |
| **Messaging** (Phase 2) | POST `/messaging` | Per-drug source MAP (`messaging_sources.py`) — brand-correct savings/safety/product pages; PR Newswire press (SERP); **conference abstracts** ADA/EASD/Obesity Week (SERP). Per-source structured claims + drift (content-hash gated) | LIVE, multi-drug (7) |
| **Hiring** (Phase 3) | POST `/hiring` | **Bright Data LinkedIn Jobs Scraper** (dataset trigger→poll). Title-based classification (sales/medical affairs/market access/manufacturing/quality/clinical), geo clustering, expansion score, change detection. Today-cache (1 paid scrape/company/day) | LIVE |
| **Regulatory** (Phase 4) | POST `/regulatory` | ClinicalTrials.gov v2 + openFDA (native). **FDA Orange Book** patent/LOE (`orange_book.py`, official, conf 0.95; biologics like Trulicity fall back to SERP). Change detection | LIVE, 100% |

## NEW pillars (Phase 5 + 6)
| Module | Endpoint | Data source | Status |
|---|---|---|---|
| **Influence / KOL** (Phase 5) | GET `/open-payments?drug=` | **CMS Open Payments / Sunshine Act** (public federal API, `openpaymentsdata.cms.gov`, 2023 dataset). Filters to speaker/consulting/honoraria; aggregates by_state + top_kols + nature breakdown. NO Bright Data, NO LLM. Cached daily in `data/open_payments_history.json`. Curated mock fallback (`open_payments_mock.py`). | LIVE (real: Ozempic ≈ $625K, top state TX, top KOL Dr. Davidson IL $29K) |
| **Commercial Triggers** (Phase 6) | GET `/triggers?drug=` | Deterministic cross-module correlation over stored snapshots (no scrape/LLM): VULNERABILITY (PA/ST × affordability messaging), PREDICTIVE (hiring spike × regulatory move), INFLUENCE (Open Payments concentration), RUNWAY (LOE distance). Severity-ranked. | LIVE |

## Cross-module
- **Overview** GET `/overview?drug=` — unified per-drug: all module snapshots + cross-module
  timeline (deduped) + source panel. Reads stored snapshots (no re-scrape).
- **Battlecard** GET `/battlecard?drug=` — pulls overview → LLM generates friction-first
  (PA/Step-Therapy) talking points with explicit doctor-facing rep SCRIPTS + threat level.
- **Watchlist** (Market Access, 7 drugs) GET `/watchlist`, POST `/watchlist/refresh` (background).
- **Messaging Watchlist** GET `/messaging-watchlist`, POST `/messaging-watchlist/refresh`.

## Watchlist drugs (config.WATCHLIST_DRUGS)
Ozempic, Wegovy, Mounjaro, Zepbound, Rybelsus, Trulicity, Victoza

## Backend file map
- `app.py` — FastAPI routes
- `market_access.py`, `pdf_parser.py` (pdfplumber table extraction), `ma_mock.py`
- `messaging.py`, `messaging_sources.py` (per-drug URL map), `messaging_parser.py`, `messaging_scraper.py`, `messaging_mock.py`
- `hiring.py`, `hiring_mock.py`
- `regulatory.py`, `regulatory_mock.py`, `orange_book.py` (FDA Orange Book parser)
- `gtm.py` (hiring+regulatory brief), `overview.py`, `battlecard.py` (in-memory daily cache)
- `open_payments.py` (CMS Open Payments / KOL) + `open_payments_mock.py`, `triggers.py` (commercial triggers)
- `scraper.py` (Web Unlocker `scrape_as_markdown`, SERP `search_serp`/`search_engine`)
- `llm.py` (AI/ML API `_chat`/`_chat_json`; claim extraction, drift, gtm, battlecard, market-access why)
- `parser.py` (Phase-1 GoodRx + PR Newswire parsers), `combine.py`
- `store.py` (JSON history: market_access/messaging/hiring/regulatory + watchlist)
- `memory.py` (optional Cognee, off)

## Frontend file map (tabs)
Overview · Battlecard · Market Access (index) · Watchlist · Messaging · Msg Watchlist · Hiring · Regulatory
- `ui.js` — shared premium components: `gauge()`, `tierBadge()`, `sourcesLedger()`, `scriptCard()`, `wireCopyButtons()`
- `battlecard.html/js`, `overview.html/js`, `index.html`+`market.js`, `watchlist.html/js`,
  `messaging.html/js`, `messaging-watchlist.html/js`, `hiring.html`+`gtm.js`, `regulatory.html`+`gtm.js`
- `style.css` (dark slate/blue theme; `style.css.bak` = same baseline backup)

## UI REDESIGN — OVERVIEW DASHBOARD DONE (premium / exec-ready)
`overview.html/js` is now the exec "Verified GTM Data" dashboard (matches the mockup),
loading d3@7 + topojson-client@3 from CDN. Built into `ui.js` (v=9):
- ✅ `speedoGauge()` (multi-color arc + needle + 1/100), `usGeoMap()` (real albersUsa
  choropleth shaded by LinkedIn job count, glow + callouts + region-function summary;
  tile-grid `usHiringMap()` fallback if offline), `lifecycleTimeline()` (dated nodes +
  dashed exclusivity gap), `auditTree()` (expandable [+/-] w/ job drill-down),
  `triggerCards()`, `influencePanel()`.
- ✅ Watchlist **matrix** with tier badges + `[PA/QL]` restriction codes + short payer (IBC).
- ✅ **Strategic Alerts** (triggers) + **Influence & KOL** (Open Payments) panels.
- ✅ **Non-blocking load**: overview+watchlist render instantly; battlecard (gauge+playbook),
  triggers, and open-payments fill in async so the slow/flaky LLM never blocks the page.
- `overview.js` v=10, `style.css` v=10. Bump `?v=` after edits; the browser caches
  overview.html aggressively — use `overview.html?cb=N` or Ctrl+F5 to force fresh HTML.
- ⏳ Still on the old card style (not yet redesigned): Watchlist, Messaging, Hiring,
  Regulatory tabs (Overview is the showcase; others run on existing working code).

## Known limitations / honest gaps
- **Delta indicators need multi-day history** — we only have ~1 day of snapshots, so deltas
  show "NEW" until data accumulates over days.
- **Messaging core_claim/efficacy** now filled via product_page + conference abstract branches,
  but brand product pages are JS-heavy (may be "pending"); Browser API is wired as fallback.
- **Orange Book** covers NDA small-molecules (Ozempic/Mounjaro/Wegovy ✓); biologics (Trulicity =
  BLA) aren't in it → SERP estimate fallback (labeled, conf 0.5).
- First Hiring/GTM call per day is SLOW (~2-3 min live LinkedIn scrape), then cached.

## Verified real data points (sanity anchors)
- Ozempic: list $675 (PR Newswire), GoodRx $149, UHC Tier 2 PA+QL (validated PDF), Orange Book LOE **Feb 1, 2039**.
- Mounjaro LOE 2041, Wegovy LOE 2041. LinkedIn returned ~160-175 real Novo Nordisk jobs.
