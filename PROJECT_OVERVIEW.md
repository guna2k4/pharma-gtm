# PROJECT TECHNICAL BRIEF — for building a presentation

> **Instruction to the AI reading this (e.g. Gemini):** You are an expert presentation designer.
> Below is the COMPLETE technical description of a software project built for a hackathon.
> Assume the reader/audience knows nothing. Using ONLY the facts below, produce a full
> presentation plan: a slide-by-slide outline, speaker notes, an architecture-diagram
> description, a live-demo script, and the judging/value talking points. Do not invent
> features that are not described here. Keep pharma and technical terms explained simply.

---

## 0. WHAT THIS PROJECT IS (in one paragraph)
This is a **Dynamic Go-To-Market (GTM) Decision Engine for the pharmaceutical industry** — a
competitor-intelligence platform. Pharma companies need to know what their rivals are doing:
how they price drugs, what marketing claims they make, where they are hiring, what clinical
trials they are running, and which doctors (KOLs — Key Opinion Leaders) they pay. This project
**automatically collects that public information from the web and government databases,
analyzes it with AI, detects changes over time, and turns it into prioritized, field-ready
business decisions.** It is not just a dashboard that shows data — it is a "decision engine"
that correlates signals across categories and tells a sales/strategy team *what to do next.*

---

## 1. THE PROBLEM IT SOLVES
- Pharma competitive intelligence today is **manual, slow, and scattered**: analysts check
  pricing sites, formulary PDFs, press releases, LinkedIn, clinical-trial registries, and
  federal payment databases one by one.
- By the time a human notices "the competitor just added a coverage restriction" or "they
  started hiring 40 sales reps in Texas," the opportunity to react is often gone.
- Raw data alone is useless — the value is in **correlating** signals (e.g. "new access barrier
  + affordability marketing + sales-rep hiring spike = launch push you must counter now").

## 2. THE SOLUTION (what we built)
A platform with **6 intelligence modules** + a unifying dashboard that:
1. **Scrapes live public web data** (pricing, marketing, jobs) using Bright Data.
2. **Pulls structured government data** (drug payments to doctors, patents, clinical trials).
3. **Uses AI** to extract facts, interpret them, and detect meaning changes.
4. **Detects changes** vs. previous snapshots (deterministic, auditable).
5. **Correlates** across all modules into ranked "Commercial Triggers" (the decision engine).
6. **Presents** everything in a premium dashboard with drill-downs, US maps, and AI rep scripts.

## 3. WHO USES IT (target users)
- Pharma **commercial / market-access teams** (pricing & coverage strategy).
- **Field sales reps & MSLs** (Medical Science Liaisons) who need talking points and KOL targets.
- **Competitive-intelligence analysts** and brand managers.

---

## 4. SYSTEM ARCHITECTURE (technical)
- **Backend:** Python, **FastAPI** web framework, run with **uvicorn** on `localhost:8000`.
  Exposes a REST API and also serves the frontend files.
- **Frontend:** Plain **HTML + CSS + JavaScript** (no build tools, no React) for zero-friction
  hosting. JavaScript calls the backend REST endpoints with `fetch()`.
- **Maps:** **d3.js v7 + topojson + us-atlas** (loaded from CDN) render real geographic US
  choropleth maps (states shaded by data). Falls back to a tile-grid map if offline.
- **Data storage:** **Local JSON files** in a `data/` folder (no database). Each module saves a
  timestamped "snapshot"; comparing today's snapshot to the last one powers change detection.
- **HTTP clients:** Python `requests` and `httpx` for all external API calls.
- **Concurrency:** A `ThreadPoolExecutor` refreshes the 7-drug watchlist in parallel (not one by one).

### Backend modules (Python files) and their jobs
- `app.py` — FastAPI app; defines all REST endpoints; mounts the frontend.
- `scraper.py` — wraps Bright Data (Web Unlocker, SERP, Browser API).
- `market_access.py`, `orange_book.py`, `parser.py`, `pdf_parser.py` — Phase 1 pricing/formulary.
- `messaging.py`, `messaging_parser.py`, `messaging_scraper.py`, `messaging_sources.py` — Phase 2.
- `hiring.py` — Phase 3 LinkedIn jobs analysis.
- `regulatory.py` — Phase 4 trials/patents.
- `open_payments.py` — Phase 5 KOL payments (CMS Sunshine Act).
- `triggers.py` — Phase 6 cross-module correlation + AI decision brief.
- `battlecard.py` — AI-generated sales battlecard.
- `overview.py` — unifies all module snapshots for one drug.
- `watchlist.py` — multi-drug tracking, parallel refresh.
- `triggerware.py` + `tw_client.py` — TriggerWare automation + KOL Target Finder.
- `llm.py` — all AI calls (model routing, fallbacks).
- `store.py`, `memory.py` — JSON snapshot persistence + change history.
- `config.py` — API keys and settings.
- `*_mock.py` files — offline fallback data so the demo never breaks.

### Main REST endpoints
`/overview`, `/battlecard`, `/open-payments`, `/triggers`, `/watchlist`,
`/messaging`, `/messaging-watchlist`, `/hiring`, `/regulatory`,
`/events` (automation feed), `/triggerware/hospitals` (KOL Target Finder), `/health`.

---

## 5. THE 6 INTELLIGENCE MODULES (detailed)

### Phase 1 — Market Access Intelligence
- **Purpose:** Track a competitor drug's **list price, cash price (GoodRx), formulary tier, and
  coverage restrictions** (Prior Authorization = PA, Step Therapy = ST, Quantity Limits = QL).
- **Data sources:** Bright Data scrapes GoodRx, payer/PBM formulary PDFs, PR Newswire price
  announcements; FDA Orange Book for drug identity.
- **AI:** extracts clean fields from messy scraped text; writes a "why it matters" line.
- **Use case:** "Competitor moved to Tier 3 with Prior Authorization → access just got harder."

### Phase 2 — Messaging Intelligence
- **Purpose:** Capture the competitor's **marketing claims, savings offers, safety messaging,
  press releases, and medical-conference abstracts**, and detect **message drift** (when their
  positioning *meaning* changes, not just wording).
- **Data sources:** Bright Data scrapes brand pages (e.g. NovoCare), newsroom/PR, ADA/EASD
  conference abstracts.
- **AI:** extracts structured marketing claims; scores sentiment; **uses text embeddings to
  compare today's message vs last time and flag a real meaning shift** (e.g. "switched from
  affordability messaging to efficacy/cardiovascular claims").
- **Use case:** "Competitor pivoted their story from price to clinical outcomes — adjust counter-messaging."

### Phase 3 — Hiring / Expansion Signals
- **Purpose:** Detect where the competitor is **building sales/medical teams** — an early launch
  or market-push signal — and which US states are "hot."
- **Data source:** **Bright Data LinkedIn Jobs Scraper** (dataset `gd_lpfll7v5hcqtkxl6l`).
- **AI:** interprets role mix (sales vs medical-affairs vs market-access) into a confidence signal.
- **Output:** a **US map** shaded by open roles per state; the hottest region.
- **Use case:** "40 new sales roles clustered in the Southeast → they're prepping a regional push."

### Phase 4 — Regulatory / Clinical-Trial Signals
- **Purpose:** Track **clinical trials, label/approval changes, and patent expiry (Loss of
  Exclusivity = LOE)** — the product lifecycle.
- **Data sources:** clinicaltrials.gov (trials) + FDA Orange Book (patents/LOE).
- **AI:** interprets the signals into a lifecycle timeline and threat contribution.
- **Output:** a dated **lifecycle timeline** (trial → label → today → exclusivity gap → patent expiry).

### Phase 5 — Open Payments / KOL Influence
- **Purpose:** Reveal the **competitor's KOL network** — which US physicians they pay (speaker
  fees, consulting), how much, in which states and specialties.
- **Data source:** **CMS Open Payments** (the federal "Sunshine Act" public database). No API key.
- **NO AI is used here on purpose** — pure deterministic aggregation so the dollar figures are
  fully auditable. (2023 dataset id `fb3a65aa-c901-4a38-a813-b04b00dfa2a9`.)
- **Output:** total disclosed spend, top states, top KOLs, payment-type breakdown.
  *(Confirmed live data: Ozempic ≈ $624,978 disclosed speaker/consulting spend, 12 ranked KOLs.)*
- **Compliance:** public records only (name, state, specialty, $, payment type). **No scraping of
  doctors' personal or social-media data. No influence inferences on named individuals.**

### Phase 6 — Commercial Triggers (THE DECISION ENGINE)
- **Purpose:** Independent signals are weak alone; this layer **correlates them across modules**
  into prioritized, field-ready alerts. This is the project's core differentiator.
- **Trigger types:**
  - **VULNERABILITY** (Market Access × Messaging): new access barrier while they still market "easy access."
  - **PREDICTIVE** (Hiring × Regulatory): sales-rep build-out + recent approval/trial → launch acceleration.
  - **INFLUENCE** (Open Payments): concentrated KOL spend in a region → locking up local prescribers.
  - **RUNWAY** (Regulatory): long patent exclusivity → durable competitor.
- **How it works:** deterministic rules compute the triggers from stored snapshots (the *numbers*
  are not AI-generated), then an **AI "decision brief" (Claude)** writes the prioritized
  "do this first / why" narrative on top.
- **Output:** severity-ranked alert cards + an AI brief with an ACT / PREPARE / MONITOR decision.

### Plus: Sales Battlecard
- AI turns all module facts into **field rep talking points + a spoken counter-script + threat
  level**. Carries a disclaimer: *"AI-drafted starting point a rep edits — not an approved
  medical claim."* Cached daily so it's fast.

---

## 6. EXTERNAL SERVICES — WHAT EACH ONE DOES (deep dive)

### A) Bright Data (hackathon sponsor) — LIVE WEB DATA ACQUISITION
The web-scraping engine. Used in **Phases 1–3**:
- **Web Unlocker** (`scrape_as_markdown`): fetches and unblocks pages → GoodRx prices, brand/
  savings pages, PBM formulary PDFs.
- **SERP API** (`search_serp`): Google-style search → finds press releases and conference abstracts.
- **LinkedIn Jobs Scraper** (dataset API): structured competitor job postings.
- **Browser API** (CDP): renders JavaScript-heavy pages.
- **Honest attribution rule:** Bright Data powers Phases 1–3 only. Phases 4–5 are government APIs.

### B) AIML API (hackathon sponsor) — THE INTELLIGENCE LAYER (one key, three model tiers)
An OpenAI-compatible API that gives access to many AI models through one key. ALL AI reasoning
in the project runs through it, using "the right model for each job":
- **Fast tier — `gpt-4o-mini`:** high-volume, cheap extraction (parse claims, formularies),
  summaries, interpretations (Phases 1–4).
- **Reasoning tier — `claude-sonnet-4-5-20250929` (Anthropic Claude):** the high-value synthesis —
  the **Battlecard rep script** and the **Phase 6 decision brief**. Chosen for strong grounding,
  instruction-following, and clean JSON output (less hallucination).
- **Embedding tier — `text-embedding-3-small`:** powers **semantic message-drift** in Phase 2
  (compares meaning of two texts via cosine similarity).
- **Reliability:** every AI call has a short timeout → falls back to **Google Gemini**
  (`gemini-flash-lite-latest`) → then a **rule-based fallback**, so the app never hangs.

### C) TriggerWare.ai (hackathon sponsor) — AUTOMATION / LIVE-DATA CORRELATION
A platform that connects to live data sources as SQL "virtual tables," runs queries, and can fire
scheduled "triggers" that return what changed. Used for the **KOL Target Finder** (working live):
- Takes the competitor's **hot hiring state** (from Phase 3) → queries TriggerWare's
  `openpayments_hospitals` connector → returns **US teaching hospitals in that state** =
  the concrete institutions to prioritize for KOL/MSL coverage.
- This links two modules (Hiring → KOL targeting) through TriggerWare.
- **Honest status:** TriggerWare's US clinical-trials connector is currently broken on their side
  (returns 403 from clinicaltrials.gov), so an automated "new-trial alert" trigger is designed but
  not live; the working integration is the KOL Target Finder (hospitals by state).

### D) Government APIs (free, no key) — TRUSTED STRUCTURED DATA
- **CMS Open Payments / Sunshine Act:** physician payment data (Phase 5).
- **FDA Orange Book:** patents & loss-of-exclusivity (Phases 1 & 4).
- **clinicaltrials.gov:** clinical-trial registry (Phase 4).

---

## 7. AI STRATEGY (why it's credible, not gimmicky)
- **Facts vs. interpretation separation:** all *numbers* (prices, dollars, dates, counts) come
  from scraping or government data and are stored deterministically. The AI only **extracts,
  interprets, and prioritizes** — it never invents figures. This keeps the platform **auditable**,
  which matters in regulated pharma.
- **Three-tier model routing** (cheap extraction, strong reasoning, embeddings) = efficient + smart.
- **Graceful degradation:** timeouts → Gemini → rule-based, so demos never freeze.

---

## 8. END-TO-END DATA FLOW
```
1. Bright Data scrapes web (pricing, messaging, jobs)  +  Gov APIs (payments, patents, trials)
2. Parse raw content; AIML (gpt-4o-mini) extracts structured fields
3. Save a timestamped JSON snapshot to data/
4. Change detection: compare to last snapshot (embeddings detect MEANING change in messaging)
5. Phase 6 correlates signals across modules into ranked triggers
6. AIML (Claude) writes the "act now / why" decision brief
7. Frontend renders: Overview dashboard, detail pages, US maps, KOL profile, AI rep scripts
8. TriggerWare KOL Target Finder maps hot hiring state -> teaching hospitals
9. Optional automation feed (/events) for trigger-driven workflows
```

---

## 9. FRONTEND / UX
- **Overview dashboard (hub):** threat gauge, strategic-alert triggers + AI brief, market-access /
  messaging / hiring KPI cards, a real US field-expansion map, multi-competitor watchlist matrix,
  product-lifecycle timeline, AI rep playbook, KOL/influence panel, and a data-verification audit trail.
- **Beta KOL Profile page:** combines all module data + KOL/Open Payments detail + live activity +
  a combined hiring-and-KOL "pressure" map + the **TriggerWare KOL Target Finder**.
- **Detail pages:** Market Access, Messaging, Hiring, Regulatory, Battlecard, Watchlist — all reachable
  by clicking from the Overview (single-hub navigation with a "Back to Overview" link).
- **Honest provenance labels everywhere:** "Bright Data" vs "Gov API" vs "AI/ML API" vs "via TriggerWare,"
  shown with a source legend and an audit trail, so data origin is never misrepresented.

---

## 10. WHAT'S LIVE vs. BLOCKED (honest status)
- ✅ Live: Bright Data scraping, AIML AI (all 3 tiers), CMS Open Payments, FDA Orange Book,
  TriggerWare KOL Target Finder (teaching hospitals by state), full dashboard + maps.
- ⚠️ Blocked (sponsor-side bug): TriggerWare's US clinical-trials connector returns 403 → automated
  new-trial alerts not live (design ready). KOL payment-$ is NOT available through TriggerWare
  (no such connector exists) — it comes from our own CMS Open Payments pipeline instead.

---

## 11. SPONSOR PRIZE MAPPING (3 sponsor tools, each used meaningfully)
- **Bright Data — "best use of web data":** powers all live web acquisition (Phases 1–3).
- **AIML API — "best use of the AI/ML API":** the entire intelligence layer; 3-tier model routing
  (gpt-4o-mini extraction, Claude reasoning, embeddings for semantic drift).
- **TriggerWare.ai — "best automated workflow":** KOL Target Finder (hiring state → teaching hospitals).

---

## 12. KEY DIFFERENTIATORS (why it wins)
- A **decision engine, not a dashboard** — Phase 6 cross-module correlation + AI "act-first" brief.
- **Auditable AI** — deterministic numbers, AI only interprets; battlecard carries a disclaimer.
- **Compliance-first** — public records only; no personal/social scraping of doctors.
- **Three sponsor technologies integrated meaningfully**, not bolted on.
- **Resilient** — multi-level fallbacks so it never breaks on stage.

---

## 13. SUGGESTED DEMO SCRIPT (for the live walkthrough)
1. Open the **Overview** for "Ozempic" → point out the threat gauge + the AI decision brief.
2. Show the **Strategic Alerts** (Phase 6 triggers) — "this is the decision engine correlating signals."
3. Click the **field-expansion US map** → Hiring detail (Bright Data LinkedIn data).
4. Click **KOL Profile (Beta)** → show real CMS Open Payments KOL spend ($624,978, top states/KOLs),
   the combined pressure map, and the **TriggerWare KOL Target Finder** (teaching hospitals in the hot state).
5. Show the **audit trail / source legend** → "every figure is traceable and labeled by source."

---

## 14. GLOSSARY (so any audience follows along)
- **GTM:** Go-To-Market (how a product is sold/launched).
- **KOL:** Key Opinion Leader — an influential physician.
- **MSL:** Medical Science Liaison — a field scientist who engages KOLs.
- **Formulary / Tier:** an insurer's covered-drug list; tier affects patient cost.
- **PA / ST / QL:** Prior Authorization / Step Therapy / Quantity Limit — coverage restrictions.
- **LOE:** Loss of Exclusivity — when a drug's patent expires and generics can enter.
- **Open Payments / Sunshine Act:** US law/database disclosing company payments to physicians.
- **Embeddings:** numeric representation of text meaning, used to compare semantic similarity.
- **Choropleth:** a map where regions are shaded by a data value.
```
