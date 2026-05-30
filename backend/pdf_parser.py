"""
pdf_parser.py
Fetch a formulary PDF, VERIFY it is the right document, then extract structured
market-access fields. The verification gate is the important part: unvalidated
extractions must NOT be promoted to the final answer.

Fetch order: direct request -> Bright Data Web Unlocker (anti-bot hosts).
Parsing uses pdfplumber (lazy-imported). Returns a record with a `validation`
block; callers should only trust records where validation["valid"] is True.
"""

import io
import re
from urllib.parse import urlparse

import requests

from config import (BRIGHT_DATA_API_KEY, BRIGHT_DATA_UNLOCKER_URL,
                    BRIGHT_DATA_ZONE, USE_MOCK)

_MONTHS = ("January|February|March|April|May|June|July|August|September|"
           "October|November|December")

# Domains we treat as official / trusted formulary sources.
_TRUSTED = ("cms.gov", "medicaid.gov", "uhc.com", "caremark.com", "cvshealth.com",
            "express-scripts.com", "optumrx.com", "cigna.com", "aetna.com",
            "humana.com", "bcbs.com", "anthem.com", "myprime.com", "magellanrx.com",
            "navitus.com")


# Simple in-process cache so the same formulary PDF isn't re-downloaded once
# per drug during a watchlist refresh.
_PDF_CACHE: dict[str, bytes] = {}


def _fetch_pdf_bytes(url: str) -> bytes | None:
    if url in _PDF_CACHE:
        return _PDF_CACHE[url]
    result = _fetch_pdf_bytes_uncached(url)
    if result:
        _PDF_CACHE[url] = result
    return result


def _fetch_pdf_bytes_uncached(url: str) -> bytes | None:
    try:
        r = requests.get(url, timeout=40, headers={"User-Agent": "Mozilla/5.0"})
        if r.ok and r.content[:4] == b"%PDF":
            return r.content
    except Exception:
        pass
    if not USE_MOCK:
        try:
            payload = {"zone": BRIGHT_DATA_ZONE, "url": url, "format": "raw"}
            headers = {"Authorization": f"Bearer {BRIGHT_DATA_API_KEY}",
                       "Content-Type": "application/json"}
            r = requests.post(BRIGHT_DATA_UNLOCKER_URL, json=payload,
                              headers=headers, timeout=60)
            if r.ok and r.content[:4] == b"%PDF":
                return r.content
        except Exception:
            pass
    return None


def _flags(text: str) -> list[str]:
    low = text.lower()
    out = []
    if re.search(r"prior auth|\bpa\b|\bp/a\b", low):
        out.append("Prior Authorization")
    if re.search(r"step therapy|\bst\b", low):
        out.append("Step Therapy")
    if re.search(r"quantity limit|\bql\b", low):
        out.append("Quantity Limit")
    if re.search(r"excluded|not covered|\bnf\b|non-formulary", low):
        out.append("Excluded / Non-formulary")
    return out


def _flags_from_notes(notes: str) -> list[str]:
    """Map a formulary 'Notes' cell (e.g. 'PA; ST; QL' or 'SP') to restrictions."""
    tokens = re.split(r"[;,/\s]+", (notes or "").strip())
    tok = {t.upper() for t in tokens if t}
    low = (notes or "").lower()
    out = []
    if "PA" in tok or "prior" in low:
        out.append("Prior Authorization")
    if "ST" in tok or "step" in low:
        out.append("Step Therapy")
    if "QL" in tok or "quantity" in low:
        out.append("Quantity Limit")
    if "SP" in tok or "specialty" in low:
        out.append("Specialty Pharmacy")
    if "AGE" in tok:
        out.append("Age Restriction")
    if {"NF", "NC"} & tok or "not covered" in low or "excluded" in low:
        out.append("Excluded / Non-formulary")
    return out


def _norm_tier(raw: str) -> str:
    """Normalise a Drug Tier cell: '2' -> 'Tier 2', 'E' -> 'Tier E (Specialty)'."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    if raw.isdigit():
        return f"Tier {raw}"
    letters = {"E": "Tier E (Specialty)", "S": "Specialty",
               "SP": "Specialty", "NF": "Non-formulary"}
    if raw.upper() in letters:
        return letters[raw.upper()]
    m = re.search(r"\b([1-6])\b", raw)
    return f"Tier {m.group(1)}" if m else raw


def _parse_via_tables(pdf, drug: str) -> dict | None:
    """
    Robust extraction using pdfplumber tables. Formulary PDFs are usually real
    tables: [Drug Name, Drug Tier, Notes]. This associates the tier with the
    correct drug row even in dense multi-column layouts.
    """
    drug_low = drug.lower()
    for i, page in enumerate(pdf.pages, start=1):
        try:
            tables = page.extract_tables()
        except Exception:
            continue
        for tbl in tables or []:
            if not tbl or len(tbl) < 2:
                continue
            # Locate columns from a header row if present; else assume 3-col.
            name_i, tier_i, notes_i = 0, 1, 2
            header = [(c or "").lower() for c in tbl[0]]
            if any("drug" in h for h in header):
                for j, h in enumerate(header):
                    if "name" in h or h.strip() == "drug name":
                        name_i = j
                    elif "tier" in h:
                        tier_i = j
                    elif any(k in h for k in ("note", "require", "limit", "coverage")):
                        notes_i = j
            for row in tbl[1:]:
                if not row or name_i >= len(row):
                    continue
                cell = row[name_i] or ""
                if drug_low in cell.lower():
                    tier_raw = row[tier_i] if tier_i is not None and tier_i < len(row) else ""
                    notes = row[notes_i] if notes_i is not None and notes_i < len(row) else ""
                    return {
                        "tier": _norm_tier(tier_raw) or "Not stated",
                        "restrictions": _flags_from_notes(notes or ""),
                        "page_number": i,
                    }
    return None


def _tier(line: str) -> str | None:
    m = re.search(r"tier\s*([1-6])", line, re.I)
    if m:
        return f"Tier {m.group(1)}"
    m = re.search(r"\b([1-6])\b", line)
    return f"Tier {m.group(1)}" if m else None


def _tier_from_row(line: str, drug: str) -> str | None:
    """
    Formulary rows look like 'B OZEMPIC 2 PA, QL' where the leading letter is a
    coverage code and the number AFTER the drug name is the tier. Extract that
    number so we don't mistake the coverage-code letter for the tier.
    """
    low = line.lower()
    idx = low.find(drug.lower())
    after = line[idx + len(drug):] if idx >= 0 else line
    m = re.search(r"\b([1-6])\b", after)
    return f"Tier {m.group(1)}" if m else None


def _doc_title(first_text: str) -> str:
    """Pick the real document title (e.g. '2026 Prescription Drug List'),
    skipping nav headers like 'Pharmacy | PDL'."""
    lines = [ln.strip() for ln in (first_text or "").splitlines() if ln.strip()]
    for ln in lines:
        if re.search(r"prescription drug list|formulary|drug list", ln, re.I) \
                and "pharmacy | pdl" not in ln.lower() and len(ln) > 8:
            return ln[:120]
    for ln in lines:
        if "pharmacy | pdl" not in ln.lower():
            return ln[:120]
    return "Formulary"


def _validate(record: dict, drug: str, full_text: str, url: str) -> dict:
    """Gate: confirm this really is the right, usable formulary document."""
    low_text = full_text.lower()
    title = (record.get("document_title") or "").lower()
    host = urlparse(url).netloc.lower()

    checks = {
        "drug_match": drug.lower() in low_text or drug.lower() in title,
        "tier_found": bool(record.get("tier")) and record["tier"] != "Not stated",
        "restriction_found": bool(record.get("restrictions")),
        "date_found": bool(record.get("effective_date")),
        "trusted_source": any(d in host for d in _TRUSTED) or url.lower().endswith(".pdf"),
    }
    # Must identify the drug AND have at least tier or a restriction to be usable.
    valid = checks["drug_match"] and (checks["tier_found"] or checks["restriction_found"])

    weights = {"drug_match": 0.40, "tier_found": 0.20, "restriction_found": 0.15,
               "date_found": 0.10, "trusted_source": 0.15}
    score = round(min(0.95, sum(w for k, w in weights.items() if checks[k])), 2)

    reasons = [k for k, ok in checks.items() if not ok]
    return {"valid": valid, "checks": checks, "score": score,
            "failed_checks": reasons}


def parse_formulary_pdf(url: str, drug: str) -> dict | None:
    """Fetch + verify + parse a formulary PDF for `drug`. Returns a record with
    a `validation` block, or None if the PDF can't be fetched/parsed."""
    data = _fetch_pdf_bytes(url)
    if not data:
        return None
    try:
        import pdfplumber
    except ImportError:
        return None

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if not pdf.pages:
                return None
            first_text = pdf.pages[0].extract_text() or ""
            doc_title = _doc_title(first_text)

            # Allow "Effective:" with a colon (e.g. "Effective: January 1, 2026").
            # NB: _MONTHS must be a NON-capturing group so the date suffix binds
            # to the whole alternation (not just the last month).
            eff = re.search(rf"effective:?\s+((?:{_MONTHS})\s+\d{{1,2}},\s+\d{{4}})",
                            first_text, re.I)
            effective_date = eff.group(1) if eff else ""

            drug_low = drug.lower()

            # Pass 1: line-based scan (for full_text + a fallback tier/row).
            full_text_parts = [first_text]
            line_record = None
            matched_page_text = ""
            for i, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                full_text_parts.append(text)
                if line_record is None and drug_low in text.lower():
                    matched_page_text = text
                    matched_line = next(
                        (ln for ln in text.splitlines() if drug_low in ln.lower()), "")
                    line_record = {
                        "tier": _tier_from_row(matched_line, drug)
                                or _tier(matched_line) or "Not stated",
                        "restrictions": _flags(matched_line) or _flags(text),
                        "page_number": i,
                    }
            full_text = "\n".join(full_text_parts)

            # Pass 2: TABLE extraction (most reliable for formulary grids).
            table_res = _parse_via_tables(pdf, drug)

            if line_record is None and table_res is None:
                # Drug not in this document -> wrong PDF. Fail validation.
                return {
                    "source_url": url, "document_title": doc_title,
                    "data_mode": "live", "tier": "", "restrictions": [],
                    "validation": {"valid": False, "checks": {"drug_match": False},
                                   "score": 0.0, "failed_checks": ["drug_match"]},
                }

            # Prefer the table result; fall back to the line result.
            chosen = table_res or line_record or {}
            record = {
                "payer": doc_title.split("Formulary")[0].strip() or "Unknown payer",
                "plan_name": doc_title,
                "tier": chosen.get("tier", "Not stated"),
                "restrictions": chosen.get("restrictions")
                                or (line_record or {}).get("restrictions") or [],
                "effective_date": effective_date,
                "document_title": doc_title,
                "page_number": chosen.get("page_number")
                               or (line_record or {}).get("page_number"),
                "source_url": url,
                "data_mode": "live",
                "extracted_by": "table" if table_res else "regex",
            }
            # If the table couldn't read a tier but the line did, use the line's.
            if record["tier"] in (None, "", "Not stated") and line_record \
                    and line_record.get("tier") not in (None, "", "Not stated"):
                record["tier"] = line_record["tier"]

            # LLM refine: clean up payer/plan (grounded in the matched page).
            try:
                import llm
                clean = llm.extract_formulary(matched_page_text or first_text,
                                              doc_title, drug)
            except Exception:
                clean = None
            if clean:
                if clean.get("payer"):
                    record["payer"] = clean["payer"]
                if clean.get("plan_name"):
                    record["plan_name"] = clean["plan_name"]
                ct = clean.get("tier", "")
                if re.search(r"\d", ct) and record["tier"] in (None, "", "Not stated"):
                    record["tier"] = ct
                if not record["restrictions"] and clean.get("restrictions"):
                    record["restrictions"] = clean["restrictions"]
                ed = clean.get("effective_date", "")
                if re.search(r"\d{4}", ed):
                    record["effective_date"] = ed
                record["extracted_by"] += "+llm"

            record["validation"] = _validate(record, drug, full_text, url)
            return record
    except Exception:
        return None
