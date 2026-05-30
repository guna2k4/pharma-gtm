# Pharma GTM Decision Engine

A deterministic GTM (Go-To-Market) decision engine for pharma competitive intelligence. Correlates live signals across **market access, messaging, hiring, regulatory, and KOL influence** into prioritized field actions — *ACT / PREPARE / MONITOR*.

Built on **Bright Data** (live web), **AI/ML API** (Claude Sonnet 4.5 + GPT-4o-mini + embeddings), **TriggerWare.ai** (event bus + hospital connector), and free government APIs (CMS Open Payments, FDA Orange Book, openFDA, ClinicalTrials.gov).

---

## Architecture (3 layers)

| Layer | What it does |
|---|---|
| **1. Data Acquisition** | Bright Data Web Unlocker · SERP · LinkedIn Jobs Scraper + free government APIs |
| **2. Processing & Intelligence** | Deterministic snapshot storage (JSON + timestamp diffing) → AI/ML Gateway routes 3 tiers (fast / reasoning / embedding) |
| **3. Actionable Output** | Phase 6 Decision Engine → Overview Hub · Beta KOL Profile · Sales Battlecards |
| **Automation rail** | TriggerWare.ai — events pushed on change; hospital connector queried for KOL Target Finder |

## Six modules (phases)

1. **Market Access** — pricing, formulary tier, restrictions (Bright Data + Orange Book + GPT-4o-mini)
2. **Messaging** — claims extraction + semantic drift (Bright Data + GPT-4o-mini + text-embedding-3-small)
3. **Hiring & Expansion** — LinkedIn Jobs by region & function (Bright Data dataset + GPT-4o-mini)
4. **Regulatory** — trials, approvals, patent runway (ClinicalTrials.gov + openFDA + Orange Book, deterministic, no LLM)
5. **Open Payments / KOL** — physician spend by state (CMS Sunshine Act, deterministic, no LLM)
6. **Commercial Triggers / Decision Engine** — cross-module correlation → Claude Sonnet 4.5 writes ACT/PREPARE/MONITOR brief

---

## Quick start

```bash
# 1. Clone + install
git clone <this-repo-url>
cd GTM
pip install -r requirements.txt
python -m playwright install chromium      # for JS-rendered pages

# 2. Configure secrets
cp .env.example .env                       # then paste your keys

# 3. Run the backend
cd backend
python -m uvicorn app:app --port 8000 --host 127.0.0.1
#   (do NOT use --reload — it kills background scraping threads)

# 4. Open the UI
#   http://localhost:8000/overview.html
```

## Required keys (in `.env`)

| Key | Where to get it | Required? |
|---|---|---|
| `BRIGHT_DATA_API_KEY` | brightdata.com → Settings → API | Yes (else mock mode) |
| `BROWSER_CDP_URL` | Bright Data Browser zone | Yes for messaging |
| `AIML_API_KEY` | aimlapi.com | Yes |
| `TRIGGERWARE_API_KEY` | triggerware.com instance | Optional (KOL Target Finder) |
| `GEMINI_API_KEY` | aistudio.google.com | Optional fallback |

Empty / missing keys gracefully degrade to mock data labelled in the UI.

---

## Project structure

```
backend/        FastAPI app (one file per phase + orchestrators)
frontend/       Static HTML/CSS/JS served by FastAPI at /
data/           Runtime snapshots + change history (gitignored)
.env            Secrets (gitignored — see .env.example)
```

## Endpoints

| Endpoint | Module |
|---|---|
| `GET /market-access?drug=` | Phase 1 |
| `GET /messaging?drug=` | Phase 2 |
| `GET /hiring?company=&product=` | Phase 3 |
| `GET /regulatory?competitor=&product=` | Phase 4 |
| `GET /open-payments?drug=` | Phase 5 |
| `GET /triggers?drug=` | Phase 6 |
| `GET /overview?drug=` | Unified hub |
| `GET /battlecard?drug=` | Sales-rep field card |
| `GET /events` | TriggerWare event feed |
| `GET /triggerware/hospitals?state=` | KOL Target Finder |

---

## Notes

- **Cache is daily** (`captured_at == today`). First load of the day is live; every click after is instant from `store.py`.
- **Watchlist refresh** fans 7 drugs across a thread pool — pre-warm before recording demos.
- **Phase 4 & 5 are 100% deterministic** (no LLM). Numbers are auditable by judges. LLM only writes the narrative brief in Phase 6.
