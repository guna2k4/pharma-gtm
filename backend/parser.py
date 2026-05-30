"""
parser.py
Turns raw scraped markdown / search results into structured fields.
Tuned against the REAL GoodRx page and REAL Google/PR Newswire results.
"""

import re

# Pharmacies GoodRx commonly lists. We detect which are present on the page.
KNOWN_PHARMACIES = [
    "Walgreens Specialty Pharmacy",
    "Walgreens",
    "CVS Pharmacy",
    "Walmart",
    "Costco",
    "Target (CVS)",
    "Kroger",
    "Rite Aid",
    "Sam's Club",
    "Albertsons",
]


def parse_goodrx(markdown: str) -> dict:
    """
    Extract the key pricing facts from a real GoodRx drug page.

    The real page renders per-pharmacy prices via JS in an unstable order,
    so we rely on the stable summary sentence:
      "...for as low as $149.00, which is 88% off the average retail
       price of $1,218.80 for the most common version..."
    plus the list of pharmacy names shown on the page.
    """
    result = {
        "drug_name": None,
        "manufacturer": None,
        "dosage": None,
        "lowest_price": None,     # best price with a GoodRx coupon
        "retail_price": None,     # average retail (no coupon)
        "discount": None,         # e.g. "88%"
        "pharmacies": [],         # names available on the page
        "savings": None,          # manufacturer / coupon savings note
    }

    # Drug name from the page title: "Ozempic 2026 Prices, Coupons ..."
    m = re.search(r"^([A-Za-z0-9\-]+)\s+\d{4}\s+Prices", markdown, re.MULTILINE)
    if m:
        result["drug_name"] = m.group(1).strip()

    # Core summary sentence (stable across requests).
    money = r"(\d[\d,]*(?:\.\d+)?)"
    m = re.search(
        rf"for as low as \${money},?\s*which is\s*(\d{{1,3}})%\s*off "
        rf"the average retail price of \${money}",
        markdown,
    )
    if m:
        result["lowest_price"] = f"${m.group(1)}"
        result["discount"] = f"{m.group(2)}%"
        result["retail_price"] = f"${m.group(3)}"

    # Pharmacies present on the page (preserve list order, dedupe).
    seen = set()
    for name in KNOWN_PHARMACIES:
        if re.search(re.escape(name), markdown):
            # Avoid double-counting "Walgreens" inside "Walgreens Specialty".
            short = name.split(" Specialty")[0]
            if short in seen:
                continue
            seen.add(name)
            result["pharmacies"].append(name)

    # Manufacturer savings / copay note, e.g.
    # "Maximum savings of $100 per 1-month, $200 per 2-month..."
    m = re.search(r"(Maximum savings of \$[\d,]+[^<\n]{0,120})", markdown)
    if m:
        result["savings"] = m.group(1).strip()

    return result


# Month names for date extraction.
_MONTHS = (
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
)


def _headline_from_slug(url: str) -> str:
    """Turn a PR Newswire slug into a readable headline."""
    m = re.search(r"/news-releases/([a-z0-9-]+?)(?:-\d{6,})?(?:\.html)?$", url)
    if not m:
        return "Price-related announcement"
    words = m.group(1).replace("-", " ").strip()
    # Title-case, but keep small joining words lowercase for readability.
    small = {"in", "for", "and", "the", "of", "to", "on", "a"}
    out = []
    for i, w in enumerate(words.split()):
        if w == "us":
            out.append("US")
        elif i == 0 or w not in small:
            out.append(w.capitalize())
        else:
            out.append(w)
    return " ".join(out)


def parse_prnewswire(results: list[dict]) -> dict:
    """
    Parse Google search markdown (fetched via the Web Unlocker) to find the
    top PR Newswire press release about pricing, with date + price detail.
    """
    parsed = {
        "headline": None,
        "company": None,
        "date": None,            # when the announcement was published
        "effective_date": None,  # when the new LIST price takes effect
        "price_info": None,      # the new manufacturer LIST price, e.g. "$675 per month"
        "snippet": None,
        "source_url": None,
    }
    if not results:
        return parsed

    md = results[0].get("snippet", "") or ""

    # First real article link (not a Google redirect / category link).
    m = re.search(
        r"https?://[^\s)\"']*prnewswire\.com/news-releases/[a-z0-9-]+(?:-\d{6,})?",
        md,
    )
    if not m:
        return parsed
    url = m.group(0)
    parsed["source_url"] = url.split("&")[0]
    parsed["headline"] = _headline_from_slug(parsed["source_url"])

    # Company from slug: take leading name tokens, stop at a joining word.
    cm = re.search(r"/news-releases/([a-z-]+)", parsed["source_url"])
    if cm:
        stop = {"and", "to", "lowers", "lower", "announces", "launches",
                "introduces", "expands", "agree", "agrees", "us", "the", "for"}
        tokens = []
        for tok in cm.group(1).split("-"):
            if tok in stop:
                break
            tokens.append(tok)
        name = " ".join(tokens).title() if tokens else None
        # Common normalisation.
        if name == "Lilly":
            name = "Eli Lilly"
        parsed["company"] = name

    # Text that appears just after the link in the SERP markdown (the snippet).
    tail = md[m.end(): m.end() + 600]

    # Price detail: "$675 per month" / "$199 per month" / "$499 per month".
    pm = re.search(r"\$[\d,]+(?:\.\d+)?\s*per\s*month", tail, re.I)
    if pm:
        parsed["price_info"] = re.sub(r"\s+", " ", pm.group(0))

    # Publish date: Google shows it as "Feb 24, 2026 — ..." right before the
    # description. Prefer a date immediately followed by a dash; any date
    # *inside* the sentence (e.g. "effective January 1, 2027") is skipped.
    date_re = rf"{_MONTHS}\s+\d{{1,2}},\s+\d{{4}}"
    # Publish date is followed by a separator (dash or a stray U+FFFD) and then
    # the description. Match a date followed by a non-word, non-space char.
    pub = re.search(date_re + r"\s*[^\w\s]\s*[A-Z]", tail)
    if pub:
        parsed["date"] = re.match(date_re, pub.group(0)).group(0)
    else:
        dm = re.search(date_re, tail)
        parsed["date"] = dm.group(0) if dm else None

    # Effective date: the new LIST price often "takes effect" / is "effective"
    # on a FUTURE date (e.g. "effective January 1, 2027"). Capture it so the UI
    # makes clear the cut is not active today.
    em = re.search(rf"(?:effective|takes? effect(?:\s+on)?)\s+({date_re})", tail, re.I)
    if em:
        parsed["effective_date"] = em.group(1)

    # Snippet: anchor on the price sentence so it stays meaningful regardless
    # of how Google orders the result text.
    if pm:
        snip = tail[max(0, pm.start() - 40): pm.end() + 160]
        # Start cleanly at the first capital letter (drop "6 �" style junk).
        cap = re.search(r"[A-Z]", snip)
        if cap:
            snip = snip[cap.start():]
    else:
        snip = tail[:240]
    # Cut at the next search result boundary ("..." or a "[" link).
    snip = re.split(r"\.\.\.|\s\[", snip)[0]
    # Drop markdown emphasis, then whitelist readable chars only. This removes
    # ®, U+FFFD replacement chars, breadcrumb arrows, nbsp, etc. in one pass.
    snip = snip.replace("_", "").replace("*", "")
    snip = "".join(c for c in snip if c.isalnum() or c in " ,.$%()-/&'")
    snip = re.sub(r"\s+", " ", snip).strip(" ,-")
    # Drop a leading publish date if the window happened to include it
    # (with or without the day, e.g. "Feb 24, 2026" or "Feb 2026").
    snip = re.sub(rf"^{_MONTHS}\s+(?:\d{{1,2}},?\s+)?\d{{4}}\s*", "", snip)
    if snip:
        parsed["snippet"] = snip[:240]

    return parsed
