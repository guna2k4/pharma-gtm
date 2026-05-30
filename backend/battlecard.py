"""
battlecard.py
The commercial payoff: turn the 4-module intelligence for a drug into a field
SALES BATTLECARD — what the competitor is doing, why it matters, and what our
rep should say/do. Reads stored snapshots (via overview); does not re-scrape.
"""

from datetime import datetime, date

import llm
import overview

# In-memory daily cache: regenerating the LLM battlecard on every dashboard
# load is slow and hammers the provider. Cache per (drug, day).
_CACHE: dict[str, tuple] = {}


def build_battlecard(drug: str = "Ozempic", competitor: str | None = None) -> dict:
    key = (drug or "").lower()
    today = date.today().isoformat()
    cached = _CACHE.get(key)
    if cached and cached[0] == today and not competitor:
        return cached[1]

    ov = overview.build_overview(drug)
    m = ov["modules"]
    ma, msg, hir, reg = (m["market_access"], m["messaging"],
                         m["hiring"], m["regulatory"])

    if not competitor:
        try:
            import messaging_sources
            src = messaging_sources.get_sources(drug) or {}
            competitor = src.get("manufacturer")
        except Exception:
            competitor = None
    competitor = (competitor
                  or (ma.get("snapshot") or {}).get("competitor")
                  or (msg.get("snapshot") or {}).get("competitor")
                  or "the competitor")

    # Compact facts for grounding (only what's available).
    facts = {
        "market_access": {
            "list_price": ma.get("list_price"),
            "tier": ma.get("tier"),
            "payer": ma.get("payer"),
            "restrictions": ma.get("restrictions", []),
            "change_is_real": bool((ma.get("snapshot") or {})
                                   .get("change_detection", {}).get("what_changed")
                                   and "baseline" not in str((ma.get("snapshot") or {})
                                   .get("change_detection", {})).lower()),
        } if ma.get("available") else {},
        "messaging": {
            "core_claim": msg.get("core_claim"),
            "sentiment": msg.get("sentiment"),
            "safety_message": (msg.get("snapshot") or {}).get("claims", {})
                              .get("safety_message", {}).get("value", ""),
            "drift_detected": msg.get("drift_detected"),
        } if msg.get("available") else {},
        "regulatory": {
            "trial_id": reg.get("trial_id"),
            "trial_status": reg.get("trial_status"),
            "approval_or_label_change": reg.get("approval_or_label_change"),
            "loss_of_exclusivity": reg.get("loss_of_exclusivity_year"),
            "impact": (reg.get("snapshot") or {}).get("regulatory_impact_score", 0),
        } if reg.get("available") else {},
        "hiring": {
            "sales": hir.get("sales"),
            "medical_affairs": hir.get("medical_affairs"),
            "market_access": hir.get("market_access"),
            "manufacturing": hir.get("manufacturing"),
            "geographic_cluster": hir.get("geographic_cluster"),
        } if hir.get("available") else {},
    }

    card = llm.generate_battlecard(facts, drug, competitor)

    # Situation snapshot (raw facts, separate from the talking points).
    situation = []
    if ma.get("available"):
        situation.append({"module": "Market Access",
                          "fact": f"{ma.get('tier','')} on {ma.get('payer','')} · list {ma.get('list_price','')}"})
    if msg.get("available"):
        situation.append({"module": "Messaging",
                          "fact": f"{msg.get('sentiment','').upper()} · {msg.get('core_claim') or 'affordability messaging'}"})
    if reg.get("available"):
        situation.append({"module": "Regulatory",
                          "fact": f"{reg.get('trial_id','')} {reg.get('trial_status','')} · LoE {reg.get('loss_of_exclusivity_year','?')}"})
    if hir.get("available"):
        situation.append({"module": "Hiring",
                          "fact": f"{hir.get('sales',0)} sales / {hir.get('market_access',0)} access in {hir.get('geographic_cluster','')}"})

    result = {
        "drug": drug,
        "competitor": competitor,
        "generated_at": datetime.now().isoformat(timespec="minutes"),
        "threat_level": card.get("threat_level", "MEDIUM"),
        "headline": card.get("headline", ""),
        "situation": situation,
        "talking_points": card.get("talking_points", []),
        "bottom_line": card.get("bottom_line", ""),
        "sources": ov.get("sources", []),
        "modules_available": {k: m[k].get("available", False) for k in m},
    }
    _CACHE[key] = (today, result)
    return result
