"""
orange_book.py
FDA Orange Book = the legal source of truth for NDA/ANDA patent expirations and
exclusivity (Loss of Exclusivity / LOE). The FDA publishes it as a ZIP of
tilde-delimited text files (products.txt, patent.txt, exclusivity.txt) — there
is no JSON API, so we download + parse + cache it.

lookup(drug) -> {loss_of_exclusivity, patents[], exclusivity[], source, confidence}
Falls back to {} if unavailable (caller then uses the SERP estimate).
"""

import io
import json
import os
import zipfile
from datetime import datetime

import requests

from config import (BRIGHT_DATA_API_KEY, BRIGHT_DATA_UNLOCKER_URL,
                    BRIGHT_DATA_ZONE, ORANGE_BOOK_CACHE, ORANGE_BOOK_URL, USE_MOCK)

# In-process cache: {appl_no -> {...}}, plus a trade_name index.
_DB: dict | None = None


def _download_zip() -> bytes | None:
    try:
        r = requests.get(ORANGE_BOOK_URL, timeout=60,
                         headers={"User-Agent": "Mozilla/5.0"})
        if r.ok and r.content[:2] == b"PK":      # ZIP magic
            return r.content
    except Exception:
        pass
    # Anti-bot fallback via Web Unlocker.
    if not USE_MOCK:
        try:
            payload = {"zone": BRIGHT_DATA_ZONE, "url": ORANGE_BOOK_URL, "format": "raw"}
            r = requests.post(BRIGHT_DATA_UNLOCKER_URL, json=payload, timeout=90,
                              headers={"Authorization": f"Bearer {BRIGHT_DATA_API_KEY}",
                                       "Content-Type": "application/json"})
            if r.ok and r.content[:2] == b"PK":
                return r.content
        except Exception:
            pass
    return None


def _parse_rows(text: str) -> list[dict]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    header = lines[0].split("~")
    rows = []
    for ln in lines[1:]:
        parts = ln.split("~")
        rows.append({h: (parts[i] if i < len(parts) else "")
                     for i, h in enumerate(header)})
    return rows


def _build_db() -> dict:
    """Download + parse the Orange Book into {appl_no: {...}} keyed maps."""
    data = _download_zip()
    if not data:
        return {}
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        names = {n.lower(): n for n in zf.namelist()}

        def read(fragment):
            for low, real in names.items():
                if fragment in low:
                    return zf.read(real).decode("latin-1", errors="replace")
            return ""

        products = _parse_rows(read("products"))
        patents = _parse_rows(read("patent"))
        exclus = _parse_rows(read("exclusivity"))
    except Exception:
        return {}

    # Index patents + exclusivity by application number.
    pat_by_appl: dict[str, list] = {}
    for p in patents:
        appl = p.get("Appl_No") or p.get("ApplNo") or ""
        pat_by_appl.setdefault(appl, []).append({
            "patent_no": p.get("Patent_No", ""),
            "expire_date": p.get("Patent_Expire_Date_Text", ""),
            "drug_substance": p.get("Drug_Substance_Flag", ""),
            "drug_product": p.get("Drug_Product_Flag", ""),
        })
    exc_by_appl: dict[str, list] = {}
    for e in exclus:
        appl = e.get("Appl_No") or ""
        exc_by_appl.setdefault(appl, []).append({
            "code": e.get("Exclusivity_Code", ""),
            "date": e.get("Exclusivity_Date", ""),
        })

    # Trade name -> set of application numbers.
    name_index: dict[str, set] = {}
    for pr in products:
        tn = (pr.get("Trade_Name") or "").strip().lower()
        appl = pr.get("Appl_No") or ""
        if tn and appl:
            name_index.setdefault(tn, set()).add(appl)

    return {
        "name_index": {k: sorted(v) for k, v in name_index.items()},
        "patents": pat_by_appl,
        "exclusivity": exc_by_appl,
        "fetched_at": datetime.now().isoformat(timespec="minutes"),
    }


def _load_db() -> dict:
    global _DB
    if _DB is not None:
        return _DB
    # Disk cache (Orange Book updates monthly).
    if os.path.exists(ORANGE_BOOK_CACHE):
        try:
            with open(ORANGE_BOOK_CACHE, "r", encoding="utf-8") as f:
                _DB = json.load(f)
                return _DB
        except Exception:
            pass
    _DB = _build_db()
    if _DB:
        try:
            os.makedirs(os.path.dirname(ORANGE_BOOK_CACHE), exist_ok=True)
            with open(ORANGE_BOOK_CACHE, "w", encoding="utf-8") as f:
                json.dump(_DB, f)
        except Exception:
            pass
    return _DB or {}


def _latest_date(dates: list[str]) -> str:
    best, best_dt = "", None
    for d in dates:
        for fmt in ("%b %d, %Y", "%Y-%m-%d", "%m/%d/%Y"):
            try:
                dt = datetime.strptime(d.strip(), fmt)
                if best_dt is None or dt > best_dt:
                    best_dt, best = dt, d.strip()
                break
            except (ValueError, AttributeError):
                continue
    return best


def lookup(drug: str) -> dict:
    db = _load_db()
    if not db:
        return {}
    appls = db.get("name_index", {}).get((drug or "").strip().lower(), [])
    if not appls:
        return {}
    patents, exclus = [], []
    for a in appls:
        patents += db.get("patents", {}).get(a, [])
        exclus += db.get("exclusivity", {}).get(a, [])
    if not patents and not exclus:
        return {"application_numbers": appls, "patents": [], "exclusivity": [],
                "loss_of_exclusivity": "", "source": "FDA Orange Book",
                "confidence": 0.6,
                "note": "Listed in Orange Book; no active patents found."}
    loe = _latest_date([p["expire_date"] for p in patents if p.get("expire_date")])
    return {
        "application_numbers": appls,
        "patents": patents[:10],
        "exclusivity": exclus[:10],
        "loss_of_exclusivity": loe,
        "source": "FDA Orange Book (official)",
        "source_url": "https://www.accessdata.fda.gov/scripts/cder/ob/",
        "confidence": 0.95,
    }
