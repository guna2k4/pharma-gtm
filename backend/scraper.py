"""
scraper.py
Talks to Bright Data to (1) scrape a URL as markdown and (2) run a search.

If no API key is set in config.py, it returns realistic MOCK markdown/results
so the whole pipeline works offline during the hackathon.
"""

import requests

from config import (
    BRIGHT_DATA_API_KEY,
    BRIGHT_DATA_UNLOCKER_URL,
    BRIGHT_DATA_ZONE,
    USE_MOCK,
)
from mock_data import MOCK_GOODRX_MARKDOWN, MOCK_PRNEWSWIRE_RESULTS


def scrape_as_markdown(url: str) -> str:
    """Return the page at `url` as markdown text."""
    if USE_MOCK:
        # No key -> serve mock so the pipeline still runs.
        return MOCK_GOODRX_MARKDOWN

    headers = {
        "Authorization": f"Bearer {BRIGHT_DATA_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "zone": BRIGHT_DATA_ZONE,
        "url": url,
        "format": "raw",
        "data_format": "markdown",
    }
    resp = requests.post(
        BRIGHT_DATA_UNLOCKER_URL, json=payload, headers=headers, timeout=60
    )
    resp.raise_for_status()
    return resp.text


def search_engine(query: str, engine: str = "google") -> list[dict]:
    """
    Run a search and return a list of {title, url, snippet} results.
    Uses Bright Data SERP via the Web Unlocker request endpoint.
    """
    if USE_MOCK:
        return MOCK_PRNEWSWIRE_RESULTS

    # Force US English locale (&hl=en&gl=us) so results aren't localized by the
    # proxy's exit country (which can return e.g. Thai Buddhist-era dates).
    search_url = (
        f"https://www.google.com/search?q={requests.utils.quote(query)}"
        f"&hl=en&gl=us&lr=lang_en"
    )
    headers = {
        "Authorization": f"Bearer {BRIGHT_DATA_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "zone": BRIGHT_DATA_ZONE,
        "url": search_url,
        "format": "raw",
        "data_format": "markdown",
    }
    resp = requests.post(
        BRIGHT_DATA_UNLOCKER_URL, json=payload, headers=headers, timeout=60
    )
    resp.raise_for_status()
    # Real SERP parsing would go here. For now return the raw markdown wrapped
    # as a single result so the parser can still read it.
    return [{"title": "search_result", "url": search_url, "snippet": resp.text}]


def search_serp(query: str, num: int = 10) -> list[dict]:
    """
    Bright Data SERP API: return STRUCTURED organic results as a list of
    {title, link, snippet, source}. Uses &brd_json=1 to get parsed JSON instead
    of raw HTML. Returns [] on failure (caller can fall back).
    """
    if USE_MOCK:
        return []
    try:
        search_url = (
            f"https://www.google.com/search?q={requests.utils.quote(query)}"
            f"&hl=en&gl=us&num={num}&brd_json=1"
        )
        payload = {"zone": BRIGHT_DATA_ZONE, "url": search_url, "format": "raw"}
        headers = {"Authorization": f"Bearer {BRIGHT_DATA_API_KEY}",
                   "Content-Type": "application/json"}
        resp = requests.post(BRIGHT_DATA_UNLOCKER_URL, json=payload,
                             headers=headers, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        out = []
        for r in (data.get("organic") or []):
            out.append({
                "title": r.get("title", ""),
                "link": r.get("link", ""),
                "snippet": r.get("description", "") or "",
                "source": r.get("source", ""),
            })
        return out
    except Exception:
        return []
