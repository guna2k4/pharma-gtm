"""
messaging.py
Phase 2 orchestrator: scrape Novo Nordisk public messaging, parse it into
typed signals, score sentiment/confidence (Gemini or rule-based), and return
ONE clean messaging card.
"""

import hashlib
import re
from datetime import date

import llm
import messaging_parser as mp
import scraper
import store
from messaging_scraper import fetch_page
from messaging_sources import get_sources


def _strip_competitors(text: str | None, drug: str) -> str | None:
    """
    Final safety net: remove any competing-drug brand names from a string so a
    drug card stays strictly on-brand (e.g. drop 'Wegovy', 'Rybelsus' from an
    Ozempic card). Tidies up the leftover punctuation/spacing.
    """
    if not text:
        return text
    cleaned = text
    for brand in mp.competitor_drugs(drug):
        cleaned = re.sub(rf"\b{re.escape(brand)}\b", "", cleaned, flags=re.I)
    # Collapse artifacts like ",  and" / double spaces / leading separators.
    cleaned = re.sub(r"\s*,\s*(and\b)?\s*", lambda m: ", " if m.group(1) is None else " and ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;])", r"\1", cleaned)
    cleaned = re.sub(r"(^[\s,;-]+|[\s,;-]+$)", "", cleaned)
    return cleaned or None

def _brand_ok(text: str, drug: str) -> bool:
    """A page is only usable for `drug` if the drug name actually appears."""
    return bool(text) and drug.lower() in text.lower() and len(text.strip()) > 200


def _first_valid(urls: list[str], drug: str) -> tuple[str, str]:
    """Fetch candidate URLs in order; return (url, text) of the first that is
    fetchable AND brand-matches the drug. ('', '') if none."""
    for u in urls or []:
        try:
            text = fetch_page(u) or ""
        except Exception:
            text = ""
        if _brand_ok(text, drug):
            return u, text
    return "", ""


def _press_via_serp(drug: str, competitor: str) -> dict:
    """
    Find a DRUG-SPECIFIC press release via the validated PR Newswire search.
    Manufacturer-aware and direction-aware (never hardcodes 'Novo'/'reduced').
    """
    empty = {"launch_or_announcement_text": None, "publish_date": None,
             "source_url": None}
    try:
        import parser as pricing_parser
        query = f'{drug} announcement site:prnewswire.com'
        pr = {}
        for _ in range(3):
            results = scraper.search_engine(query)
            pr = pricing_parser.parse_prnewswire(results)
            if pr.get("source_url"):
                break

        headline = pr.get("headline") or ""
        if drug.lower() not in headline.lower():
            return empty

        blob = f"{headline} {pr.get('snippet','')}".lower()
        if re.search(r"reduc|lower|cut|slash", blob):
            verb = "announces a reduced U.S. list price for"
        elif re.search(r"increas|rais|hike", blob):
            verb = "announces a U.S. list price increase for"
        else:
            verb = "issues a pricing announcement for"
        sentence = f"{competitor} {verb} {drug}"
        if pr.get("price_info"):
            sentence += f": {pr['price_info']}"
        if pr.get("effective_date"):
            sentence += f", effective {pr['effective_date']}"
        sentence += "."

        return {
            "launch_or_announcement_text": _strip_competitors(sentence, drug),
            "publish_date": pr.get("date"),
            "source_url": pr.get("source_url"),
        }
    except Exception:
        return empty


_HASH_FIELDS = ("claim_text", "savings_text", "access_text", "safety_text",
                "launch_or_announcement_text")


def _extract_conclusions(text: str) -> str:
    """Pull the 'Conclusions' section from an abstract page, if present."""
    m = re.search(r"conclusion[s]?\s*[:\-]?\s*(.{40,400})", text or "", re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


# Conferences relevant to diabetes / obesity (NOT oncology's ASCO).
_CONF_HINTS = ("abstract", "ada ", "easd", "diabetes", "obesity", "endocrine",
               "nih.gov", "pubmed", "nejm", "thelancet", "diabetesjournals")


def _conference_abstract(drug: str) -> dict | None:
    """Find a recent ADA/EASD/Obesity-Week abstract for the drug; extract the
    Conclusions. Returns a signal dict or None."""
    try:
        query = (f'{drug} (ADA OR EASD OR "Obesity Week") abstract '
                 f'results conclusion phase 3')
        results = scraper.search_serp(query)
        for r in (results or [])[:6]:
            link = (r.get("link") or "")
            title = (r.get("title") or "")
            snippet = (r.get("snippet") or "")
            hay = f"{link} {title}".lower()
            if not any(k in hay for k in _CONF_HINTS):
                continue
            if drug.lower() not in f"{title} {snippet}".lower():
                continue
            conclusion = snippet
            try:
                page = fetch_page(link) or ""
                c = _extract_conclusions(page)
                if c:
                    conclusion = c
            except Exception:
                pass
            return {
                "source_type": "conference_abstract",
                "claim_text": _strip_competitors(conclusion[:400], drug),
                "conference": title[:90],
                "source_url": link,
            }
    except Exception:
        pass
    return None


def _content_hash(signals: list[dict]) -> str:
    """Stable hash of the raw scraped facts (normalized), ignoring order/whitespace."""
    parts = []
    for s in signals:
        for k in _HASH_FIELDS:
            v = s.get(k)
            if v:
                parts.append(re.sub(r"\s+", " ", str(v).strip().lower()))
    return hashlib.sha1(" || ".join(sorted(parts)).encode("utf-8")).hexdigest()


def build_messaging_card(drug: str = "Ozempic",
                         competitor: str | None = None) -> dict:
    src_map = get_sources(drug)

    # Unknown drug -> no brand sources mapped: return a clearly PENDING snapshot
    # rather than scraping the wrong brand.
    if not src_map:
        return {
            "type": "messaging", "competitor": competitor or "Unknown",
            "drug": drug, "date": date.today().isoformat(),
            "status": "pending",
            "executive_summary": f"No messaging source pages mapped for {drug} yet.",
            "claims": {}, "signals": [], "drift": {
                "drift_detected": False, "what_changed": ["No sources mapped."],
                "why_it_matters": "", "confidence": 0.0},
            "message_sentiment": "neutral", "confidence_score": 0.0,
            "scored_by": "n/a", "source_urls": [], "source_status": {},
        }

    competitor = competitor or src_map.get("manufacturer", "Unknown")
    signals: list[dict] = []
    source_status: dict[str, str] = {}

    # 0. PRODUCT page -> core claim / efficacy / proof (processed first so the
    #    product page wins the core_claim over weaker secondary mentions).
    p_url, p_text = _first_valid(src_map.get("product", []), drug)
    if p_url:
        prose = " ".join(mp._sentences(p_text)[:8])
        signals.append({"source_type": "product_page",
                        "claim_text": prose, "source_url": p_url})
        source_status["product"] = "live"
    else:
        source_status["product"] = "pending"

    # 1. SAVINGS / access.
    s_url, s_text = _first_valid(src_map.get("savings", []), drug)
    if s_url:
        sav = mp.parse_savings(s_text, drug=drug)
        signals.append({
            "source_type": "savings_offer",
            "claim_text": sav.get("claim_text"),
            "savings_text": sav.get("savings_text"),
            "access_text": sav.get("access_text"),
            "source_url": s_url,
        })
        source_status["savings"] = "live"
    else:
        source_status["savings"] = "pending"

    # 2. SAFETY / prescribing.
    sf_url, sf_text = _first_valid(src_map.get("safety", []), drug)
    if sf_url:
        pres = mp.parse_prescribing(sf_text, drug=drug)
        signals.append({
            "source_type": "prescribing_info",
            "claim_text": pres.get("claim_text"),
            "safety_text": pres.get("safety_text"),
            "source_url": sf_url,
        })
        source_status["safety"] = "live"
    else:
        source_status["safety"] = "pending"

    # 3. PRESS / announcement (drug-aware via PR Newswire SERP).
    press = _press_via_serp(drug, competitor)
    if press.get("launch_or_announcement_text"):
        signals.append({
            "source_type": "press_release",
            "launch_or_announcement_text": press.get("launch_or_announcement_text"),
            "publish_date": press.get("publish_date"),
            "source_url": press.get("source_url"),
        })
        source_status["press"] = "live"
    else:
        source_status["press"] = "pending"

    # 3.5 CONFERENCE ABSTRACT (ADA / EASD / Obesity Week) — "pre-website"
    #     scientific intel: the efficacy story that drops at medical congresses
    #     months before brand pages update.
    conf = _conference_abstract(drug)
    if conf:
        signals.append(conf)
        source_status["conference"] = "live"
    else:
        source_status["conference"] = "pending"

    # Final safety net: scrub any leftover competing-drug names from every
    # text field so the card is strictly about `drug`.
    _TEXT_FIELDS = ("claim_text", "savings_text", "access_text", "safety_text",
                    "launch_or_announcement_text")
    for sig in signals:
        for f in _TEXT_FIELDS:
            if f in sig:
                sig[f] = _strip_competitors(sig[f], drug)

    # 4. Sentiment + confidence + analyst summary (LLM or rule-based)
    scored = llm.score_messaging(signals, drug)

    # 5. Structured marketing claims (grounded in the scraped signals).
    claims = llm.extract_claims(signals, drug) or {}

    # 6. Message DRIFT vs the last stored snapshot.
    #    Gate on a content hash of the RAW scraped facts: if the source content
    #    is unchanged we deterministically report "stable" and never invoke the
    #    semantic drift LLM — this prevents false drift from extraction noise
    #    (alert only when MEANING changes, not wording).
    content_hash = _content_hash(signals)
    prev = store.get_last_messaging(drug)
    if prev and prev.get("content_hash") == content_hash:
        drift = {"drift_detected": False,
                 "what_changed": ["No change in source content since last snapshot."],
                 "why_it_matters": "Competitor messaging sources are unchanged.",
                 "confidence": 0.9}
    else:
        drift = llm.detect_message_drift((prev or {}).get("claims"), claims, drug)

    # Aggregated source URLs (every fact is traceable).
    source_urls = []
    for s in signals:
        u = s.get("source_url")
        if u and u not in source_urls:
            source_urls.append(u)
    for f in (claims or {}).values():
        u = f.get("source_url")
        if u and u not in source_urls:
            source_urls.append(u)

    snapshot = {
        "type": "messaging",
        "competitor": competitor,
        "drug": drug,
        "date": date.today().isoformat(),
        "executive_summary": scored.get("executive_summary"),
        "claims": claims,                 # structured interpretation (grounded)
        "signals": signals,               # raw extracted facts
        "content_hash": content_hash,     # for deterministic drift gating
        "drift": drift,                   # change detection AFTER validation
        "message_sentiment": scored["message_sentiment"],
        "confidence_score": scored["confidence_score"],
        "scored_by": scored.get("scored_by", "rule_based"),
        "source_status": source_status,
        "source_urls": source_urls,
    }
    store.save_messaging_signal(snapshot)
    try:
        import memory
        memory.remember("messaging", drug, snapshot)
    except Exception:
        pass

    # Automation: a real messaging-MEANING change is a live-data event — push it
    # to the TriggerWare workflow (best-effort; never breaks the card).
    try:
        if drift.get("drift_detected"):
            import triggerware
            triggerware.emit_event(
                "data_change", drug, "MEDIUM",
                title=f"{drug}: competitor messaging drift detected",
                summary="; ".join(drift.get("what_changed") or [])[:240],
                payload={"competitor": competitor,
                         "semantic_similarity": drift.get("semantic_similarity"),
                         "why_it_matters": drift.get("why_it_matters", ""),
                         "source": "messaging scrape + embeddings"})
    except Exception:
        pass
    return snapshot
