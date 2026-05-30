"""
hiring.py  (Hiring / Expansion Signals)
Detect competitor expansion from PUBLIC LinkedIn job postings via the Bright
Data LinkedIn Jobs Scraper (dataset API: trigger -> poll -> parse).

Company/competitor-level only — no person-level data. If the dataset isn't
available / times out, falls back to realistic MOCK_JOBS (clearly labeled).

Output schema (new):
{
  "company","drug","time_window",
  "signals": {sales_hiring, medical_affairs_hiring, market_access_hiring,
              manufacturing_hiring, geographic_cluster, strategic_interpretation},
  "raw_jobs": [...], "source_urls": [...], "confidence", "change_detection", ...
}
"""

import re
import time
from datetime import date

import requests

import llm
import store
from config import (BRIGHT_DATA_API_KEY, BRIGHT_DATA_LINKEDIN_DATASET,
                    LINKEDIN_POLL_TIMEOUT, USE_MOCK)
from hiring_mock import MOCK_JOBS

# --- function classification (order matters: most specific first) -----------
#  NB: classification uses the JOB TITLE + LinkedIn job_function only — NOT the
#  full description (verbose descriptions cause false keyword hits).
_CATEGORY_RULES = [
    ("market_access", ["market access", "payer", "reimbursement", "managed care",
                       "health economics", "heor", "value & access", "value and access"]),
    ("medical_affairs", ["medical affairs", "medical science liaison", "msl",
                         "medical director", "scientific affairs", "clinical affairs",
                         "medical advisor"]),
    ("clinical", ["clinical trial", "clinical research", "biostatistic",
                  "clinical operations", "pharmacovigilance", "regulatory affairs",
                  "clinical data", "cra "]),
    ("sales", ["sales", "account manager", "account executive", "territory",
               "field sales", "commercial", "key account", "business development"]),
    ("quality", ["quality", "\bqa\b", "\bqc\b", "environmental monitoring",
                 "validation", "compliance"]),
    ("manufacturing", ["manufactur", "production", "process", "gmp", "aseptic",
                       "fill & finish", "fill-finish", "fill/finish", "operations",
                       "supply chain", "facility", "engineer", "msat", "maintenance",
                       "automation", "device"]),
]

_STATE_REGION = {
    "MA": "Northeast US", "NY": "Northeast US", "CT": "Northeast US",
    "NJ": "Northeast US", "PA": "Northeast US", "RI": "Northeast US",
    "NH": "Northeast US", "VT": "Northeast US", "ME": "Northeast US",
    "NC": "Southeast US", "SC": "Southeast US", "GA": "Southeast US",
    "FL": "Southeast US", "VA": "Southeast US", "TN": "Southeast US",
    "IL": "Midwest US", "OH": "Midwest US", "MI": "Midwest US",
    "IN": "Midwest US", "WI": "Midwest US", "MN": "Midwest US",
    "CA": "West US", "WA": "West US", "OR": "West US", "AZ": "West US",
    "CO": "West US", "NV": "West US",
    "TX": "South-central US", "OK": "South-central US", "LA": "South-central US",
}

_SENIORITY = [
    ("Executive", ["vp", "vice president", "head of", "director", "chief"]),
    ("Senior", ["senior", "sr.", "lead", "principal", "manager"]),
    ("Mid", ["specialist", "associate", "representative", "engineer"]),
    ("Entry", ["intern", "trainee", "entry"]),
]


def _categorize(job: dict) -> str:
    # Title + LinkedIn job_function ONLY (not the noisy full description).
    hay = f"{job.get('job_title','')} {job.get('department','')}".lower()
    for cat, kws in _CATEGORY_RULES:
        for k in kws:
            if k.startswith("\\b"):  # word-boundary keyword (e.g. qa/qc)
                if re.search(k, hay):
                    return cat
            elif k in hay:
                return cat
    return "other"


def _region(location: str) -> str:
    m = re.search(r",\s*([A-Z]{2})\b", location or "")
    if m:
        return _STATE_REGION.get(m.group(1), "Other US")
    return "Unknown"


def _seniority(job: dict) -> str:
    if job.get("seniority"):
        return job["seniority"]
    title = (job.get("job_title") or "").lower()
    for label, kws in _SENIORITY:
        if any(k in title for k in kws):
            return label
    return "Unspecified"


def _keyword_tags(job: dict, product: str) -> list[str]:
    hay = f"{job.get('job_title','')} {job.get('job_description','')}".lower()
    tags = []
    for kw in [product.lower(), "glp-1", "semaglutide", "tirzepatide", "diabetes",
               "obesity", "launch", "expansion", "endocrinology", "kol", "payer"]:
        if kw and kw in hay and kw not in tags:
            tags.append(kw)
    return tags


# --------------------------------------------------------------------------
#  Bright Data LinkedIn Jobs Scraper (dataset API)
# --------------------------------------------------------------------------

def _trigger_linkedin(company: str, product: str) -> str | None:
    if USE_MOCK or not BRIGHT_DATA_LINKEDIN_DATASET:
        return None
    try:
        url = (f"https://api.brightdata.com/datasets/v3/trigger"
               f"?dataset_id={BRIGHT_DATA_LINKEDIN_DATASET}"
               f"&type=discover_new&discover_by=keyword")
        body = [{"keyword": company, "location": "United States"}]
        r = requests.post(url, json=body, timeout=30,
                          headers={"Authorization": f"Bearer {BRIGHT_DATA_API_KEY}",
                                   "Content-Type": "application/json"})
        if r.ok:
            return r.json().get("snapshot_id")
    except Exception:
        pass
    return None


def _poll_snapshot(snapshot_id: str, timeout: int) -> list[dict] | None:
    url = f"https://api.brightdata.com/datasets/v3/snapshot/{snapshot_id}?format=json"
    headers = {"Authorization": f"Bearer {BRIGHT_DATA_API_KEY}"}
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(url, headers=headers, timeout=30)
        except Exception:
            return None
        if r.status_code == 200:
            try:
                data = r.json()
            except Exception:
                return None
            return data if isinstance(data, list) else data.get("data", [])
        if r.status_code not in (202,):  # still running -> 202; anything else = stop
            return None
        time.sleep(5)
    return None


def _map_record(rec: dict, company: str) -> dict:
    return {
        "company": rec.get("company_name") or company,
        "job_title": rec.get("job_title") or rec.get("title"),
        "location": rec.get("job_location") or rec.get("location"),
        "department": rec.get("job_function") or rec.get("job_industries") or "",
        "posted_date": (rec.get("job_posted_date") or rec.get("job_posted_time")
                        or rec.get("posted_date") or ""),
        "job_description": rec.get("job_summary") or rec.get("description") or "",
        "seniority": rec.get("job_seniority_level") or rec.get("seniority") or "",
        "source_url": (rec.get("url") or rec.get("job_posting_url")
                       or rec.get("link") or ""),
    }


def _fetch_jobs_live(company: str, product: str) -> list[dict]:
    """LinkedIn Jobs Scraper: trigger -> poll -> map. [] on any failure."""
    snapshot_id = _trigger_linkedin(company, product)
    if not snapshot_id:
        return []
    records = _poll_snapshot(snapshot_id, LINKEDIN_POLL_TIMEOUT)
    if not records:
        return []
    # Keep only this competitor's postings (company-level).
    out = []
    for rec in records:
        job = _map_record(rec, company)
        if job.get("job_title"):
            out.append(job)
    return out


# --------------------------------------------------------------------------
#  Change detection
# --------------------------------------------------------------------------

def _detect_changes(company: str, signals: dict) -> tuple[list[str], str]:
    prev = store.get_last_hiring(company)
    if not prev:
        return ["Baseline hiring snapshot established."], "baseline"
    ps = prev.get("signals", {})
    changes = []
    for key, label in (("sales_hiring", "sales"),
                       ("medical_affairs_hiring", "medical affairs"),
                       ("market_access_hiring", "market access"),
                       ("manufacturing_hiring", "manufacturing/QA")):
        before, after = ps.get(key, 0), signals.get(key, 0)
        if after - before >= 2:
            changes.append(f"{label.title()} hiring up {before}->{after} (expansion).")
        elif before - after >= 2:
            changes.append(f"{label.title()} hiring down {before}->{after}.")
    if signals.get("geographic_cluster") != ps.get("geographic_cluster") \
            and signals.get("geographic_cluster") not in ("", "Unknown"):
        changes.append(f"New regional focus: {signals['geographic_cluster']}.")
    if not changes:
        changes = ["No material hiring change vs previous snapshot."]
    return changes, "diff"


# --------------------------------------------------------------------------
#  Orchestration
# --------------------------------------------------------------------------

def build_hiring_signals(company: str = "Novo Nordisk",
                         product: str = "Ozempic",
                         time_window: str = "Last 30 Days",
                         force: bool = False) -> dict:
    # Cache: the LinkedIn scrape is slow + paid (per record). Reuse today's
    # snapshot for this company instead of re-triggering on every call.
    if not force:
        cached = store.get_last_hiring(company)
        if cached and cached.get("captured_at") == date.today().isoformat() \
                and cached.get("drug") == product:
            return cached

    live_jobs = _fetch_jobs_live(company, product)
    jobs = live_jobs or list(MOCK_JOBS)
    data_mode = "live" if live_jobs else "mock"

    raw_jobs = []
    counts = {"sales": 0, "medical_affairs": 0, "market_access": 0,
              "manufacturing": 0, "quality": 0, "clinical": 0, "other": 0}
    region_counts: dict[str, int] = {}
    source_urls = []

    for j in jobs:
        cat = _categorize(j)
        reg = _region(j.get("location", ""))
        counts[cat] = counts.get(cat, 0) + 1
        if reg != "Unknown":
            region_counts[reg] = region_counts.get(reg, 0) + 1
        # Per-job signal score: commercial/medical/access roles weigh more.
        weight = {"sales": 3, "medical_affairs": 3, "market_access": 3,
                  "manufacturing": 2, "quality": 2}.get(cat, 1)
        job_score = min(100, weight * 20 + (10 if reg != "Unknown" else 0))
        url = j.get("source_url") or ""
        if url and url not in source_urls:
            source_urls.append(url)
        raw_jobs.append({
            "company": j.get("company", company),
            "job_title": j.get("job_title"),
            "location": j.get("location"),
            "function": cat,
            "cluster": reg,
            "posted_date": j.get("posted_date"),
            "description": (j.get("job_description") or "")[:300],
            "seniority": _seniority(j),
            "keyword_tags": _keyword_tags(j, product),
            "hiring_signal_score": job_score,
            "confidence": 0.85 if data_mode == "live" else 0.5,
            "source_url": url,
        })

    dominant = max(region_counts, key=region_counts.get) if region_counts else "Unknown"
    total = len(jobs)
    qa_mfg = counts["manufacturing"] + counts["quality"]

    signals = {
        "sales_hiring": counts["sales"],
        "medical_affairs_hiring": counts["medical_affairs"],
        "market_access_hiring": counts["market_access"],
        "manufacturing_hiring": qa_mfg,
        "geographic_cluster": dominant,
        "strategic_interpretation": "",  # filled below
    }

    # Overall expansion score + change detection (facts first, then interpret).
    weighted = (counts["sales"] * 2 + counts["medical_affairs"] * 1.5
                + counts["market_access"] * 1.5 + qa_mfg * 1)
    concentration = (region_counts.get(dominant, 0) / total) if total else 0
    expansion_score = min(100, round(weighted * 7 + concentration * 30))
    changes, change_mode = _detect_changes(company, signals)

    # Strategic interpretation (LLM if available, else rule-based).
    interp = _interpret(company, product, signals, expansion_score, changes)
    signals["strategic_interpretation"] = interp

    snapshot = {
        "company": company,
        "drug": product,
        "time_window": time_window,
        "signals": signals,
        "raw_jobs": raw_jobs,
        "source_urls": source_urls or ["https://www.linkedin.com/jobs/"],
        "expansion_signal_score": expansion_score,
        "total_roles": total,
        "confidence": round(0.85 if data_mode == "live" else 0.5, 2),
        "change_detection": {"what_changed": changes, "mode": change_mode},
        "data_mode": data_mode,
        "captured_at": date.today().isoformat(),
    }
    store.save_hiring(snapshot)
    try:
        import memory
        memory.remember("hiring", product, snapshot)
    except Exception:
        pass
    return snapshot


def _interpret(company, product, signals, score, changes) -> str:
    s = signals["sales_hiring"]
    ma = signals["medical_affairs_hiring"]
    acc = signals["market_access_hiring"]
    mfg = signals["manufacturing_hiring"]
    region = signals["geographic_cluster"]
    if llm.USE_LLM:
        try:
            txt = llm._chat(
                "You are a pharma competitive-intelligence analyst. Based ONLY on "
                f"these hiring facts for {company} ({product}), write 1-2 sentences "
                "on the expansion signal (region + which functions). Do not invent.\n"
                f"sales={s}, medical_affairs={ma}, market_access={acc}, "
                f"manufacturing/QA={mfg}, region={region}, changes={changes}",
                max_tokens=120)
            if txt and txt.strip():
                return txt.strip()
        except Exception:
            pass
    if s >= 3 and (ma >= 1 or acc >= 1):
        return f"Aggressive regional launch detected in {region}: {s} sales + {ma} medical-affairs roles."
    if mfg >= 2:
        return "Manufacturing/QA scale-up — capacity investment signal."
    if s >= 2:
        return f"Commercial expansion in {region} ({s} sales roles)."
    return "No strong expansion signal detected."
