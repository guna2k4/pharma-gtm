"""
app.py
FastAPI backend for Phase 1 pricing intelligence.

Run:  uvicorn app:app --reload --port 8000   (from the backend/ folder)
Docs: http://localhost:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import battlecard
import combine
import gtm
import market_access
import messaging
import overview
import parser
import scraper
import store
import watchlist

app = FastAPI(title="Pharma Pricing Intelligence - Phase 1")

# Allow the HTML frontend (opened from file:// or another port) to call us.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ScrapeRequest(BaseModel):
    drug: str


class MessagingRequest(BaseModel):
    drug: str = "Ozempic"
    competitor: str = "Novo Nordisk"


class GtmRequest(BaseModel):
    competitor: str = "Novo Nordisk"
    product: str = "Ozempic"
    time_window: str = "Last 30 Days"


def _goodrx_url(drug: str) -> str:
    return f"https://www.goodrx.com/{drug.strip().lower().replace(' ', '-')}"


@app.get("/health")
def health():
    return {"status": "ok", "mock_mode": scraper.USE_MOCK}


@app.post("/scrape")
def scrape(req: ScrapeRequest):
    """Scrape GoodRx + PR Newswire for one drug, combine, store, return."""
    drug = req.drug

    # 1. GoodRx pharmacy prices
    goodrx_md = scraper.scrape_as_markdown(_goodrx_url(drug))
    goodrx = parser.parse_goodrx(goodrx_md)
    if not goodrx.get("drug_name"):
        goodrx["drug_name"] = drug

    # 2. PR Newswire price-change announcement.
    #    Google SERP markdown is non-deterministic, so retry a couple of times
    #    if the first response doesn't yield a parseable press release.
    query = f'{drug} price announcement site:prnewswire.com'
    prnews = {}
    for _ in range(3):
        results = scraper.search_engine(query)
        prnews = parser.parse_prnewswire(results)
        if prnews.get("source_url"):
            break

    # 3. Combine + store
    signal = combine.combine(goodrx, prnews)
    store.save_signal(signal)
    return signal


@app.get("/signals")
def signals(q: str | None = None):
    return store.search_signals(q) if q else store.get_all_signals()


@app.post("/messaging")
def messaging_scrape(req: MessagingRequest):
    """Scrape Novo Nordisk public messaging -> one messaging card.
    (build_messaging_card persists the snapshot itself.)"""
    return messaging.build_messaging_card(req.drug, req.competitor)


@app.get("/messaging-signals")
def messaging_signals():
    return store.get_all_messaging_signals()


@app.post("/market-access")
def market_access_endpoint(req: MessagingRequest):
    """Phase 1 (upgraded): multi-source market-access intelligence brief."""
    return market_access.build_market_access(req.drug)


@app.get("/battlecard")
def battlecard_get(drug: str = "Ozempic"):
    """Sales battlecard: competitor moves -> why it matters -> rep counter."""
    return battlecard.build_battlecard(drug)


@app.get("/overview")
def overview_get(drug: str = "Ozempic"):
    """Unified per-drug view: all module snapshots + timeline + source panel."""
    return overview.build_overview(drug)


@app.get("/open-payments")
def open_payments_get(drug: str = "Ozempic"):
    """Influence / KOL intelligence from CMS Open Payments (cached daily)."""
    import open_payments
    return open_payments.build_open_payments(drug)


@app.get("/triggers")
def triggers_get(drug: str = "Ozempic"):
    """Commercial triggers: cross-module correlated, field-ready alerts."""
    import triggers
    return triggers.build_triggers(drug)


@app.get("/events")
def events_get(limit: int = 50, drug: str | None = None, format: str = "full"):
    """TriggerWare automation feed: recent live-data-change / trigger events.
    format=table returns a flat array of rows for a TriggerWare Custom Connector
    to map directly to a SQL virtual table; format=full returns the rich object."""
    import triggerware
    if format == "table":
        return triggerware.get_events_table(limit=limit, drug=drug)
    return triggerware.get_events(limit=limit, drug=drug)


@app.get("/triggerware/hospitals")
def triggerware_hospitals(state: str = "TX", limit: int = 12):
    """KOL Target Finder: US teaching hospitals in a state, via TriggerWare
    (CMS Open Payments connector). Drives 'where to target KOLs' off the
    competitor's hot hiring region."""
    import tw_client
    return tw_client.teaching_hospitals(state, limit)


@app.post("/triggerware/test")
def triggerware_test(req: ScrapeRequest):
    """Emit a manual test event (verifies the local feed + webhook wiring)."""
    import triggerware
    return triggerware.emit_event(
        "test", req.drug, "MEDIUM",
        title=f"Manual test event for {req.drug}",
        summary="TriggerWare connectivity test from the dashboard.",
        payload={"manual": True})


@app.get("/watchlist")
def watchlist_get():
    """Multi-drug Market Access watchlist (served from cache, instant)."""
    return watchlist.get_watchlist()


@app.post("/watchlist/refresh")
def watchlist_refresh():
    """Kick off a background re-scrape of all watchlist drugs."""
    return watchlist.start_refresh()


@app.get("/watchlist/status")
def watchlist_status():
    return watchlist.get_status()


@app.get("/messaging-watchlist")
def messaging_watchlist_get():
    """Multi-drug Messaging watchlist (served from cache)."""
    return watchlist.get_messaging_watchlist()


@app.post("/messaging-watchlist/refresh")
def messaging_watchlist_refresh():
    return watchlist.start_messaging_refresh()


@app.get("/messaging-watchlist/status")
def messaging_watchlist_status():
    return watchlist.get_messaging_status()


@app.post("/gtm-brief")
def gtm_brief(req: GtmRequest):
    """PART 1 + PART 2 combined GTM intelligence brief (hiring + regulatory)."""
    return gtm.build_gtm_brief(req.competitor, req.product, req.time_window)


@app.post("/hiring")
def hiring_endpoint(req: GtmRequest):
    """Hiring / expansion signals only."""
    import hiring as hiring_mod
    return hiring_mod.build_hiring_signals(req.competitor, req.product)


@app.post("/regulatory")
def regulatory_endpoint(req: GtmRequest):
    """Regulatory / clinical-trial signals only."""
    import regulatory as reg_mod
    return reg_mod.build_regulatory_signals(req.competitor, req.product)


# Serve the frontend at the root URL.
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
