"""
market_access.py  (PHASE 1, upgraded — Market Access Intelligence)

A source-driven monitoring engine that:
  1. Gathers RAW FACTS from multiple public sources (kept separate from any
     interpretation):
       - list price / WAC + copay support  (PR Newswire announcement, NovoCare,
         GoodRx market price)
       - formulary tier + restrictions      (payer PDF via pdf_parser, else mock)
       - procurement / RFP signals          (SERP discovery, else mock)
  2. CROSS-VALIDATES the same drug across sources and assigns per-field
     confidence (more corroborating sources -> higher confidence).
  3. Detects CHANGES vs the last stored snapshot (change history over time).
  4. Only THEN produces a market-impact conclusion ('why_it_matters').

Output matches the required schema.
"""

import re
from datetime import date
from urllib.parse import urlparse

import llm
import messaging_parser as msg_parser
import parser as price_parser
import scraper
import store
from config import FORMULARY_PDF_URL
from ma_mock import MOCK_FORMULARY, MOCK_PROCUREMENT
from messaging_scraper import fetch_page
from pdf_parser import parse_formulary_pdf

SAVINGS_URL = "https://www.novocare.com/diabetes/products/ozempic/savings-offer.html"

# Curated, known-OFFICIAL formulary PDFs (verified trusted sources). These are
# tried before open SERP discovery so we parse the correct official document.
KNOWN_FORMULARY_PDFS = [
    # Independence Blue Cross premium formulary — a proper table-format PDF that
    # covers all tracked drugs INCLUDING weight-loss agents (Wegovy/Zepbound).
    "https://www.ibx.com/pdfs/resources/for-providers/formularies/premium-formulary.pdf",
    # UnitedHealthcare commercial PDL — diabetes agents (no weight-loss drugs).
    "https://www.uhcprovider.com/content/dam/provider/docs/public/resources/pharmacy/commercial-pdl-jan-2026.pdf",
]

# Factual mapping of source domain -> payer brand (used only to label the payer
# cleanly when the PDF page text doesn't state the brand; not an invented fact).
_PAYER_BY_DOMAIN = {
    "ibx.com": "Independence Blue Cross (Premium Formulary)",
    "uhcprovider.com": "UnitedHealthcare (Commercial PDL)",
    "uhc.com": "UnitedHealthcare",
    "caremark.com": "CVS Caremark",
    "cvshealth.com": "CVS Caremark",
    "optumrx.com": "OptumRx",
    "express-scripts.com": "Express Scripts",
    "cigna.com": "Cigna",
    "aetna.com": "Aetna",
    "humana.com": "Humana",
    "myprime.com": "Prime Therapeutics",
    "geha.com": "GEHA (Government Employees Health Association)",
    "bcbs": "Blue Cross Blue Shield",
    "anthem.com": "Anthem",
    "cms.gov": "CMS / Medicare",
    "medicaid.gov": "Medicaid",
}


def _payer_from_domain(url: str) -> str | None:
    host = urlparse(url or "").netloc.lower()
    for dom, name in _PAYER_BY_DOMAIN.items():
        if dom in host:
            return name
    return None


_BAD_PAYER_WORDS = ("clinically", "appropriate", "medications", "ensure",
                    "coverage decision", "determination", "formulary are",
                    "safe and", "affordable for", "the member")


def _is_bad_payer(payer: str) -> bool:
    """True if the 'payer' value is junk (a sentence, not a plan/PBM name)."""
    p = (payer or "").strip()
    if not p or len(p) > 55:
        return True
    low = p.lower()
    return p.endswith(".") or any(w in low for w in _BAD_PAYER_WORDS)


def _looks_unbranded(payer: str) -> bool:
    """True if the parsed payer name lacks an actual plan/PBM brand."""
    low = (payer or "").lower()
    if not low or "unknown" in low:
        return True
    generic = ("pharmacy", "pdl", "drug list", "formulary", "prescription")
    has_generic = any(g in low for g in generic)
    has_brand = any(b in low for b in (
        "united", "uhc", "cvs", "caremark", "optum", "express", "cigna",
        "aetna", "humana", "prime", "cms", "medicaid", "blue", "anthem"))
    return has_generic and not has_brand


def _goodrx_url(drug: str) -> str:
    return f"https://www.goodrx.com/{drug.strip().lower().replace(' ', '-')}"


# --------------------------------------------------------------------------
#  RAW FACT GATHERING (no interpretation here)
# --------------------------------------------------------------------------

def _gather_pricing_facts(drug: str) -> tuple[dict, list[dict]]:
    facts: list[dict] = []

    # Official list price / WAC from the PR Newswire announcement.
    list_price = None
    list_src = None
    list_effective = ""
    list_status = ""
    try:
        results = scraper.search_engine(f"{drug} price announcement site:prnewswire.com")
        pr = price_parser.parse_prnewswire(results)
        if pr.get("price_info") and drug.lower() in (pr.get("headline", "")).lower():
            list_price = pr["price_info"]
            list_src = pr.get("source_url")
            list_effective = pr.get("effective_date") or ""
            # Detect the DIRECTION of the change from the announcement text so
            # downstream interpretation never guesses (e.g. calls a cut an
            # "increase").
            blob = f"{pr.get('headline','')} {pr.get('snippet','')}".lower()
            if re.search(r"reduc|lower|cut|slash|decreas", blob):
                direction = "reduction"
            elif re.search(r"increas|rais|hike|higher", blob):
                direction = "increase"
            else:
                direction = ""
            list_status = "announced" + (f" {direction}" if direction else "")
            if list_effective:
                list_status += f", effective {list_effective}"
            facts.append({"field": "list_price", "value": list_price,
                          "source_type": "official_announcement",
                          "source_url": list_src})
    except Exception:
        pass

    # GoodRx market (cash/coupon) price — a corroborating, but DIFFERENT, fact.
    market_price = None
    try:
        g = price_parser.parse_goodrx(scraper.scrape_as_markdown(_goodrx_url(drug)))
        if g.get("lowest_price"):
            market_price = g["lowest_price"]
            facts.append({"field": "market_cash_price", "value": market_price,
                          "source_type": "goodrx", "source_url": _goodrx_url(drug)})
    except Exception:
        pass

    # Copay support / PAP from NovoCare savings page.
    copay = ""
    try:
        sav = msg_parser.parse_savings(fetch_page(SAVINGS_URL), drug=drug)
        copay = sav.get("savings_text") or sav.get("claim_text") or ""
        if copay:
            facts.append({"field": "copay_support", "value": copay,
                          "source_type": "manufacturer_savings",
                          "source_url": SAVINGS_URL})
    except Exception:
        pass

    # Confidence: official source + corroboration raise it.
    conf = 0.0
    if list_price:
        conf += 0.6
    if market_price:
        conf += 0.15
    if copay:
        conf += 0.15
    conf = round(min(conf, 0.95), 2) if facts else 0.0

    pricing = {
        "list_price": list_price,
        "list_price_status": list_status,
        "list_price_effective": list_effective,
        "market_cash_price": market_price,
        "copay_support": copay,
        "confidence": conf,
    }
    return pricing, facts


def _discover_formulary_pdfs(drug: str) -> list[str]:
    """Use SERP to find candidate PUBLIC formulary PDF URLs for this drug."""
    try:
        q = (f'{drug} formulary 2026 prior authorization tier filetype:pdf')
        results = scraper.search_engine(q)
        blob = results[0].get("snippet", "") if results else ""
        urls = re.findall(r"https?://[^\s)\"']+\.pdf", blob, re.I)
        # De-dupe, drop google's own asset links, keep first few candidates.
        out = []
        for u in urls:
            u = u.split("&")[0]
            if "google" in urlparse(u).netloc:
                continue
            if u not in out:
                out.append(u)
        return out[:4]
    except Exception:
        return []


def _gather_formulary_facts(drug: str) -> tuple[dict, list[dict]]:
    """
    Real flow: discover -> fetch -> VERIFY -> parse. A parsed PDF is only
    promoted if it passes validation. Otherwise we fall back to labeled mock so
    the dashboard never shows an unverified extraction as fact.
    """
    # Candidate URLs: explicit config -> curated official PDFs -> SERP discovery.
    candidates = []
    if FORMULARY_PDF_URL.strip():
        candidates.append(FORMULARY_PDF_URL.strip())
    candidates += KNOWN_FORMULARY_PDFS
    candidates += _discover_formulary_pdfs(drug)
    # De-dupe preserving order.
    seen = set()
    candidates = [u for u in candidates if not (u in seen or seen.add(u))]

    validated = None
    attempts = []  # transparency: which URLs we tried + why they passed/failed
    for url in candidates:
        rec = parse_formulary_pdf(url, drug)
        if not rec:
            attempts.append({"url": url, "result": "unfetchable/unparseable"})
            continue
        v = rec.get("validation", {"valid": False, "failed_checks": ["parse"]})
        attempts.append({"url": url, "result": "validated" if v.get("valid")
                         else f"rejected ({', '.join(v.get('failed_checks', []))})"})
        if v.get("valid"):
            validated = rec
            break

    if validated:
        v = validated["validation"]
        # Payer: a KNOWN source domain is authoritative (most reliable). Only
        # fall back to the LLM-extracted payer for unknown domains, and reject
        # junk sentences there.
        src = validated.get("source_url", "")
        domain_payer = _payer_from_domain(src)
        payer = validated.get("payer", "")
        if domain_payer:
            payer = domain_payer
        elif _is_bad_payer(payer):
            payer = "Unknown payer"
        formulary = {
            "payer": payer,
            "plan_name": validated.get("plan_name", ""),
            "tier": validated.get("tier", ""),
            "restrictions": validated.get("restrictions", []),
            "effective_date": validated.get("effective_date", ""),
            "document_title": validated.get("document_title", ""),
            "page_number": validated.get("page_number"),
            "source_url": validated.get("source_url", ""),
            "data_mode": "live",
            "validated": True,
            "validation_score": v.get("score", 0),
            "extracted_by": validated.get("extracted_by", "regex"),
            "discovery_attempts": attempts,
            # confidence is the validation score (more checks passed -> higher)
            "confidence": v.get("score", 0.5),
        }
        facts = [{"field": "formulary_tier", "value": formulary["tier"],
                  "source_type": "formulary_pdf (validated)",
                  "source_url": formulary["source_url"]}]
        return formulary, facts

    # No validated PDF -> labeled mock (NOT promoted as verified fact).
    rec = dict(MOCK_FORMULARY)
    formulary = {
        "payer": rec["payer"], "plan_name": rec["plan_name"], "tier": rec["tier"],
        "restrictions": rec["restrictions"], "effective_date": rec["effective_date"],
        "document_title": rec["document_title"], "page_number": rec["page_number"],
        "source_url": rec["source_url"], "data_mode": "mock", "validated": False,
        "validation_score": 0.0, "discovery_attempts": attempts,
        "confidence": 0.45,
    }
    facts = [{"field": "formulary_tier", "value": formulary["tier"],
              "source_type": "mock (no validated PDF found)",
              "source_url": formulary["source_url"]}]
    return formulary, facts


_PROC_TERMS = ("rfp", "request for proposal", "bid", "solicitation",
               "procurement", "invitation to bid", "contract award",
               "preferred drug list", "single preferred agent")


def _verify_procurement_page(url: str, drug: str) -> dict | None:
    """
    Verify-gate: fetch the candidate page and confirm it actually mentions the
    DRUG and procurement/RFP terms before we call it a real signal.
    Returns {matched_terms, excerpt} on pass, None on fail.
    """
    try:
        text = (fetch_page(url) or "").lower()
    except Exception:
        return None
    if not text or drug.lower() not in text:
        return None
    matched = [t for t in _PROC_TERMS if t in text]
    if not matched:
        return None
    # Pull a short excerpt around the first procurement term for evidence.
    idx = text.find(matched[0])
    excerpt = re.sub(r"\s+", " ", text[max(0, idx - 60): idx + 120]).strip()
    return {"matched_terms": matched[:4], "excerpt": excerpt}


def _gather_procurement_facts(drug: str) -> tuple[dict, list[dict]]:
    """
    Discover -> rank -> VERIFY a real public procurement/RFP signal using the
    Bright Data SERP API (structured results). A signal is only promoted to
    'Detected' if the candidate PAGE is fetched and confirmed to mention the
    drug + procurement terms. Otherwise it is reported as an unverified lead or
    'none found' (never a fabricated signal).
    """
    query = (f'{drug} (medicaid OR hospital OR state) '
             f'(RFP OR "bid notice" OR procurement OR solicitation OR '
             f'"preferred drug list")')
    results = scraper.search_serp(query)

    # Rank organic results by procurement relevance (title/snippet/url + .gov).
    ranked = []
    for r in results:
        link = (r.get("link") or "").strip()
        if not link:
            continue
        host = urlparse(link).netloc.lower()
        hay = f"{r.get('title','')} {r.get('snippet','')} {link}".lower()
        score = 0
        if host.endswith(".gov"):
            score += 2
        score += sum(1 for t in _PROC_TERMS if t in hay)
        if drug.lower() in hay:
            score += 1
        if score >= 1:
            ranked.append((score, r, host))
    ranked.sort(key=lambda x: x[0], reverse=True)

    # Try to VERIFY the top candidates by fetching the actual page.
    for _score, r, host in ranked[:3]:
        verified = _verify_procurement_page(r["link"], drug)
        if verified:
            procurement = {
                "signal_found": True,
                "status": "verified",
                "source_title": r.get("title") or f"Procurement listing - {host}",
                "source_url": r["link"],
                "matched_terms": verified["matched_terms"],
                "evidence": verified["excerpt"],
                "data_mode": "live",
                "confidence": 0.8,
            }
            facts = [{"field": "procurement_signal", "value": procurement["source_title"],
                      "source_type": "serp + page-verified", "source_url": r["link"]}]
            return procurement, facts

    # Nothing verified, but if we had a credible-looking lead, report it as
    # UNVERIFIED (do not claim 'Detected').
    if ranked:
        _score, r, host = ranked[0]
        procurement = {
            "signal_found": False,
            "status": "unverified_lead",
            "source_title": f"Unverified lead: {r.get('title') or host}",
            "source_url": r.get("link", ""),
            "matched_terms": [],
            "evidence": r.get("snippet", ""),
            "data_mode": "live",
            "confidence": 0.4,
        }
        facts = [{"field": "procurement_signal", "value": "unverified lead",
                  "source_type": "serp (page not verified)",
                  "source_url": r.get("link", "")}]
        return procurement, facts

    # Truly nothing.
    procurement = {
        "signal_found": False, "status": "none_found",
        "source_title": "No public procurement/RFP signal found.",
        "source_url": "", "matched_terms": [], "evidence": "",
        "data_mode": "live", "confidence": 0.5,
    }
    facts = [{"field": "procurement_signal", "value": "none found",
              "source_type": "serp (no result)", "source_url": ""}]
    return procurement, facts


# --------------------------------------------------------------------------
#  CHANGE DETECTION (diff vs last snapshot)
# --------------------------------------------------------------------------

def _detect_changes(drug: str, pricing: dict, formulary: dict,
                    procurement: dict) -> tuple[list[str], dict]:
    prev = store.get_last_market_access(drug)
    if not prev:
        return ["Baseline snapshot established."], {}

    changes: list[str] = []
    pp, pf, ppr = (prev.get("pricing", {}), prev.get("formulary", {}),
                   prev.get("procurement", {}))

    if pricing.get("list_price") != pp.get("list_price"):
        changes.append(f"List price changed: {pp.get('list_price')} -> {pricing.get('list_price')}.")
    if pricing.get("copay_support") != pp.get("copay_support"):
        changes.append("Copay-support terms changed.")
    if formulary.get("tier") != pf.get("tier"):
        changes.append(f"Formulary tier changed: {pf.get('tier')} -> {formulary.get('tier')}.")
    if set(formulary.get("restrictions", [])) != set(pf.get("restrictions", [])):
        changes.append(f"Formulary restrictions changed to: {', '.join(formulary.get('restrictions', [])) or 'none'}.")
    if procurement.get("signal_found") and not ppr.get("signal_found"):
        changes.append("New procurement/RFP signal detected.")

    if not changes:
        changes = ["No material change vs previous snapshot."]
    return changes, prev


# --------------------------------------------------------------------------
#  ORCHESTRATION
# --------------------------------------------------------------------------

def build_market_access(drug: str = "Ozempic",
                        time_window: str = "Last 30 Days") -> dict:
    pricing, pricing_facts = _gather_pricing_facts(drug)
    formulary, formulary_facts = _gather_formulary_facts(drug)
    procurement, procurement_facts = _gather_procurement_facts(drug)

    raw_facts = pricing_facts + formulary_facts + procurement_facts

    changes, _prev = _detect_changes(drug, pricing, formulary, procurement)

    # Conclusion ONLY after validation + change detection.
    validated = {"pricing": pricing, "formulary": formulary,
                 "procurement": procurement}
    why = llm.market_access_why(validated, changes, drug)
    change_conf = round(
        min(pricing["confidence"], formulary["confidence"]) if changes and
        changes[0] != "Baseline snapshot established." else 0.5, 2)

    source_urls = []
    for f in raw_facts:
        u = f.get("source_url")
        if u and u not in source_urls:
            source_urls.append(u)

    snapshot = {
        "drug": drug,
        "captured_at": date.today().isoformat(),
        "time_window": time_window,
        "pricing": {
            "list_price": pricing["list_price"],
            "list_price_status": pricing.get("list_price_status", ""),
            "list_price_effective": pricing.get("list_price_effective", ""),
            "copay_support": pricing["copay_support"],
            "confidence": pricing["confidence"],
            # extra detail for UI / transparency
            "market_cash_price": pricing["market_cash_price"],
        },
        "formulary": {
            "payer": formulary["payer"],
            "tier": formulary["tier"],
            "restrictions": formulary["restrictions"],
            "effective_date": formulary["effective_date"],
            "confidence": formulary["confidence"],
            "plan_name": formulary["plan_name"],
            "document_title": formulary["document_title"],
            "page_number": formulary["page_number"],
            "data_mode": formulary["data_mode"],
            "validated": formulary.get("validated", False),
            "validation_score": formulary.get("validation_score", 0),
            "discovery_attempts": formulary.get("discovery_attempts", []),
            "source_url": formulary["source_url"],
        },
        "procurement": {
            "signal_found": procurement["signal_found"],
            "status": procurement.get("status", ""),
            "source_title": procurement["source_title"],
            "matched_terms": procurement.get("matched_terms", []),
            "evidence": procurement.get("evidence", ""),
            "confidence": procurement["confidence"],
            "data_mode": procurement["data_mode"],
            "source_url": procurement["source_url"],
        },
        "change_detection": {
            "what_changed": changes,
            "why_it_matters": why,
            "confidence": change_conf,
        },
        # Raw facts kept explicitly separate from interpretation.
        "raw_facts": raw_facts,
        "source_urls": source_urls,
    }

    store.save_market_access(snapshot)
    try:
        import memory
        memory.remember("market_access", drug, snapshot)
    except Exception:
        pass
    return snapshot
