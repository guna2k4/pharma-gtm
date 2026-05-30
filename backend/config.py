"""
Configuration for the pharma pricing intelligence backend.

Secrets are loaded from the project-root .env file via python-dotenv.
Copy .env.example to .env and paste your keys. Do NOT commit .env.
"""

import os
from pathlib import Path

# Load .env from project root (parent of backend/) so `python -m uvicorn app:app`
# from inside backend/ still finds it.
try:
    from dotenv import load_dotenv
    _ROOT_ENV = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(_ROOT_ENV)
except ImportError:
    # python-dotenv not installed — keys must be set as real environment vars.
    pass


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# =============================================================================
#  BRIGHT DATA — Web Unlocker / SERP / LinkedIn Jobs
# =============================================================================
BRIGHT_DATA_API_KEY = _env("BRIGHT_DATA_API_KEY")
BRIGHT_DATA_UNLOCKER_URL = _env("BRIGHT_DATA_UNLOCKER_URL",
                                "https://api.brightdata.com/request")
BRIGHT_DATA_ZONE = _env("BRIGHT_DATA_ZONE", "web_unlocker1")

# True when no Bright Data key is configured -> use mock data.
USE_MOCK = not bool(BRIGHT_DATA_API_KEY)

# Where scraped pricing signals are stored (local JSON, no Cognee).
DATA_FILE = "data/pricing_signals.json"

# =============================================================================
#  PHASE 2 — MESSAGING INTELLIGENCE  (AI/ML API: GPT-4o-mini + Claude + embeds)
# =============================================================================
AIML_API_KEY = _env("AIML_API_KEY")
AIML_BASE_URL = _env("AIML_BASE_URL", "https://api.aimlapi.com/v1")

# Tiered model routing — right model for the right job.
AIML_MODEL_FAST = "gpt-4o-mini"
AIML_MODEL_REASONING = "claude-sonnet-4-5-20250929"
AIML_EMBED_MODEL = "text-embedding-3-small"
AIML_VISION_MODEL = "gpt-4o"
AIML_MODEL = AIML_MODEL_FAST  # back-compat alias

AIML_TIMEOUT_FAST = 22
AIML_TIMEOUT_REASONING = 55

# Google Gemini — legacy fallback (only if AI/ML key is empty).
GEMINI_API_KEY = _env("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-flash-lite-latest"

USE_LLM = bool(AIML_API_KEY) or bool(GEMINI_API_KEY)

# --- Bright Data Browser API (CDP websocket for JS-rendered pages) ---------
BROWSER_CDP_URL = _env("BROWSER_CDP_URL")
USE_BROWSER = bool(BROWSER_CDP_URL)

# Where scraped messaging signals are stored.
MESSAGING_DATA_FILE = "data/messaging_signals.json"

# =============================================================================
#  PHASE 1 (upgraded) — MARKET ACCESS INTELLIGENCE
# =============================================================================
FORMULARY_PDF_URL = ""
MARKET_ACCESS_DATA_FILE = "data/market_access_history.json"

# --- Bright Data LinkedIn Jobs Scraper (dataset API) -----------------------
BRIGHT_DATA_LINKEDIN_DATASET = "gd_lpfll7v5hcqtkxl6l"
LINKEDIN_POLL_TIMEOUT = 180
HIRING_DATA_FILE = "data/hiring_history.json"

# Regulatory / clinical change-detection history.
REGULATORY_DATA_FILE = "data/regulatory_history.json"

# FDA Orange Book (legal source of truth for patent / loss-of-exclusivity).
ORANGE_BOOK_URL = "https://www.fda.gov/media/76860/download"
ORANGE_BOOK_CACHE = "data/orange_book_cache.json"

# =============================================================================
#  PHASE 5 — INFLUENCE / KOL INTELLIGENCE  (CMS Open Payments — public, no key)
# =============================================================================
OPEN_PAYMENTS_DATASETS = {
    2023: "fb3a65aa-c901-4a38-a813-b04b00dfa2a9",
    2022: "df01c2f8-dc1f-4e79-96cb-8208beaf143c",
    2021: "0380bbeb-aea1-58b6-b708-829f92a48202",
}
OPEN_PAYMENTS_YEAR = 2023
OPEN_PAYMENTS_DATA_FILE = "data/open_payments_history.json"
OPEN_PAYMENTS_SOURCE = "https://openpaymentsdata.cms.gov/"

# Optional Cognee semantic-memory layer (off by default).
USE_COGNEE = False

# =============================================================================
#  AUTOMATION — TriggerWare.ai  (event-driven workflows over live web data)
# =============================================================================
TRIGGERWARE_WEBHOOK_URL = _env("TRIGGERWARE_WEBHOOK_URL")
TRIGGERWARE_ENABLED = bool(TRIGGERWARE_WEBHOOK_URL)
EVENTS_DATA_FILE = "data/events.json"

TRIGGERWARE_API_KEY = _env("TRIGGERWARE_API_KEY")
TRIGGERWARE_WS_URL = _env("TRIGGERWARE_WS_URL")
TRIGGERWARE_MIN_SEVERITY = "MEDIUM"

# Drugs tracked in the multi-drug Market Access watchlist (edit freely).
WATCHLIST_DRUGS = [
    "Ozempic", "Wegovy", "Mounjaro", "Zepbound",
    "Rybelsus", "Trulicity", "Victoza",
]
