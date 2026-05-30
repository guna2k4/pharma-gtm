"""
messaging_scraper.py
Fetches a public page as text for Phase 2 (messaging intelligence).

Strategy per URL:
  1. Try the Web Unlocker (scrape_as_markdown)  -> fast, cheap, static pages.
  2. If that returns too little text, fall back to the Bright Data Browser API
     (CDP via Playwright) to render JS-heavy pages.
  3. If everything fails / no key, return realistic MOCK markdown so the demo
     always renders a card.
"""

from config import USE_BROWSER, BROWSER_CDP_URL, USE_MOCK
from scraper import scrape_as_markdown
from messaging_mock import MOCK_PAGES

# A page shorter than this (after stripping) is treated as "empty" -> escalate
# to the Browser API.
_MIN_USEFUL_CHARS = 400


def _scrape_with_browser(url: str) -> str:
    """Render a page with the Bright Data Browser API (CDP via Playwright)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        # Playwright not installed -> caller will fall back to mock.
        return ""

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(BROWSER_CDP_URL, timeout=60000)
            page = browser.new_page()
            page.goto(url, timeout=60000, wait_until="domcontentloaded")
            page.wait_for_timeout(2500)  # let client-side content settle
            text = page.inner_text("body")
            browser.close()
            return text or ""
    except Exception:
        return ""


def fetch_page(url: str) -> str:
    """Return the best text we can get for `url`."""
    if USE_MOCK:
        return MOCK_PAGES.get(url, "")

    # 1. Static scrape first.
    text = ""
    try:
        text = scrape_as_markdown(url) or ""
    except Exception:
        text = ""

    # 2. Escalate to Browser API if static was too thin.
    if len(text.strip()) < _MIN_USEFUL_CHARS and USE_BROWSER:
        rendered = _scrape_with_browser(url)
        if len(rendered.strip()) > len(text.strip()):
            text = rendered

    # 3. Last resort: mock so the card still renders.
    if len(text.strip()) < _MIN_USEFUL_CHARS:
        text = MOCK_PAGES.get(url, text)

    return text
