"""
regulatory.py  (PART 2 — Regulatory / Clinical-Trial Signals)
Pull public clinical-trial data (ClinicalTrials.gov API v2, native/free) and
FDA approval/label data (openFDA, native/free). Detect pipeline moves and
produce the regulatory_signals block.

Bright Data is NOT needed here because both sources expose free public JSON
APIs. Mock data is used only if the APIs are unreachable.
"""

import re

import requests

import store
from regulatory_mock import MOCK_FDA, MOCK_TRIALS

_CT_API = "https://clinicaltrials.gov/api/v2/studies"
_FDA_API = "https://api.fda.gov/drug/drugsfda.json"


def scraper_search(query: str) -> list[dict]:
    """Thin wrapper around the Bright Data SERP API (structured results)."""
    try:
        import scraper
        return scraper.search_serp(query)
    except Exception:
        return []

# Statuses that represent a meaningful pipeline event.
_HIGH_IMPACT_STATUS = {"completed", "approved", "terminated", "suspended"}


def _fetch_trials(competitor: str, product: str) -> list[dict]:
    """Query ClinicalTrials.gov v2 for the competitor's trials on this product."""
    try:
        params = {
            "query.spons": competitor,
            "query.term": product,
            "pageSize": 10,
            "sort": "LastUpdatePostDate:desc",
        }
        r = requests.get(_CT_API, params=params, timeout=30,
                         headers={"Accept": "application/json"})
        r.raise_for_status()
        studies = r.json().get("studies", [])
        out = []
        for s in studies:
            ps = s.get("protocolSection", {})
            idm = ps.get("identificationModule", {})
            stm = ps.get("statusModule", {})
            dsm = ps.get("designModule", {})
            cond = ps.get("conditionsModule", {})
            nct = idm.get("nctId")
            if not nct:
                continue
            phases = dsm.get("phases", []) or []
            out.append({
                "trial_id": nct,
                "product": product,
                "trial_phase": ", ".join(phases) if phases else "N/A",
                "trial_status": stm.get("overallStatus", "Unknown").replace("_", " ").title(),
                "enrollment_count": (dsm.get("enrollmentInfo", {}) or {}).get("count"),
                "completion_date": (stm.get("completionDateStruct", {}) or {}).get("date", ""),
                "indication": ", ".join((cond.get("conditions", []) or [])[:2]),
                "source_url": f"https://clinicaltrials.gov/study/{nct}",
            })
        return out
    except Exception:
        return []


def _fetch_fda(product: str) -> dict:
    """Query openFDA drugsfda for the most recent approval / submission."""
    try:
        params = {"search": f'openfda.brand_name:"{product}"', "limit": 1}
        r = requests.get(_FDA_API, params=params, timeout=30)
        r.raise_for_status()
        results = r.json().get("results", [])
        if not results:
            return {}
        rec = results[0]
        subs = rec.get("submissions", []) or []
        latest = subs[-1] if subs else {}
        appnum = rec.get("application_number", "")
        return {
            "approval_or_label_change": (
                f"{latest.get('submission_type','Submission')} "
                f"{latest.get('submission_status','')} "
                f"({latest.get('submission_status_date','')})"
            ).strip(),
            "indication_change": "",
            "source_url": (
                f"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?"
                f"event=overview.process&ApplNo={appnum.replace('NDA','').replace('BLA','')}"
            ),
        }
    except Exception:
        return {}


def _pick_headline_trial(trials: list[dict]) -> dict:
    """Choose the most strategically interesting trial to headline."""
    if not trials:
        return {}

    def rank(t):
        status = (t.get("trial_status") or "").lower()
        impact = 2 if any(h in status for h in _HIGH_IMPACT_STATUS) else 0
        phase = t.get("trial_phase") or ""
        phase_w = 1 if "3" in phase else 0
        return impact + phase_w

    return sorted(trials, key=rank, reverse=True)[0]


def _fetch_patent_exclusivity(product: str) -> dict:
    """
    Patent expiry / loss-of-exclusivity. PRIMARY = FDA Orange Book (official,
    legal source of truth). FALLBACK = SERP estimate (clearly labeled) only if
    the drug isn't found in the Orange Book.
    """
    # 1. Orange Book — official.
    try:
        import orange_book
        ob = orange_book.lookup(product)
        if ob and ob.get("loss_of_exclusivity"):
            return {
                "loss_of_exclusivity_year": ob["loss_of_exclusivity"],
                "patents": ob.get("patents", []),
                "exclusivity": ob.get("exclusivity", []),
                "application_numbers": ob.get("application_numbers", []),
                "note": ob.get("source", "FDA Orange Book (official)"),
                "source_url": ob.get("source_url", ""),
                "confidence": ob.get("confidence", 0.95),
            }
    except Exception:
        pass

    # 2. SERP estimate fallback.
    try:
        results = scraper_search(f'{product} patent expiration loss of exclusivity year')
        blob = " ".join(f"{r.get('title','')} {r.get('snippet','')}" for r in results)
        # Find a plausible future year mentioned near patent/exclusivity wording.
        m = re.search(r"(?:patent|exclusivit|loss of exclusivity|generic)[^.]{0,80}?(20[2-4]\d)",
                      blob, re.I)
        if not m:
            m = re.search(r"(20[2-4]\d)[^.]{0,40}?(?:patent|exclusivit|generic)", blob, re.I)
        if m:
            src = results[0].get("link", "") if results else ""
            return {"loss_of_exclusivity_year": m.group(1),
                    "note": "SERP-derived estimate (not official Orange Book)",
                    "source_url": src, "confidence": 0.5}
    except Exception:
        pass
    return {"loss_of_exclusivity_year": "", "note": "not found",
            "source_url": "", "confidence": 0.0}


def _detect_changes(product: str, headline: dict, trials: list[dict],
                    approval: str) -> tuple[list[str], str]:
    prev = store.get_last_regulatory(product)
    if not prev:
        return ["Baseline regulatory snapshot established."], "baseline"

    changes = []
    # Trial status changes (per NCT).
    prev_status = {t.get("trial_id"): (t.get("trial_status") or "")
                   for t in prev.get("trials", [])}
    for t in trials:
        nid, st = t.get("trial_id"), (t.get("trial_status") or "")
        if nid in prev_status and prev_status[nid] and prev_status[nid] != st:
            changes.append(f"{nid}: trial status {prev_status[nid]} -> {st}.")
        elif nid not in prev_status:
            changes.append(f"New trial detected: {nid} ({t.get('trial_phase','')}, {st}).")
    # Approval / label change.
    if approval and approval != prev.get("approval_or_label_change", ""):
        changes.append(f"Approval/label update: {approval}.")
    if not changes:
        changes = ["No material regulatory change vs previous snapshot."]
    return changes, "diff"


def build_regulatory_signals(competitor: str = "Novo Nordisk",
                             product: str = "Ozempic",
                             time_window: str = "Last 30 Days") -> dict:
    from datetime import date

    trials = _fetch_trials(competitor, product)
    fda = _fetch_fda(product)

    data_mode = "live"
    if not trials:
        trials = list(MOCK_TRIALS)
        data_mode = "mock"
    if not fda:
        fda = dict(MOCK_FDA)
        if data_mode == "live":
            data_mode = "partial"

    headline = _pick_headline_trial(trials)
    status = (headline.get("trial_status") or "").lower()
    approval = fda.get("approval_or_label_change", "")

    score = 20
    if any(h in status for h in ("completed", "approved")):
        score += 45
    if "terminated" in status or "suspended" in status:
        score += 35
    if "3" in (headline.get("trial_phase") or ""):
        score += 15
    if fda.get("indication_change") or approval:
        score += 20
    score = min(100, score)

    patent = _fetch_patent_exclusivity(product)
    changes, change_mode = _detect_changes(product, headline, trials[:6], approval)

    snapshot = {
        "competitor": competitor,
        "drug": product,
        "time_window": time_window,
        "trial_id": headline.get("trial_id", ""),
        "product": headline.get("product", product),
        "trial_phase": headline.get("trial_phase", ""),
        "trial_status": headline.get("trial_status", ""),
        "enrollment_count": headline.get("enrollment_count"),
        "completion_date": headline.get("completion_date", ""),
        "indication_change": fda.get("indication_change", "")
                             or headline.get("indication", ""),
        "approval_or_label_change": approval,
        "patent_exclusivity": patent,
        "regulatory_impact_score": score,
        "trials": trials[:6],
        "change_detection": {"what_changed": changes, "mode": change_mode},
        "source_url": headline.get("source_url", _CT_API),
        "fda_source_url": fda.get("source_url", ""),
        "data_mode": data_mode,
        "captured_at": date.today().isoformat(),
    }
    store.save_regulatory(snapshot)
    try:
        import memory
        memory.remember("regulatory", product, snapshot)
    except Exception:
        pass
    return snapshot
