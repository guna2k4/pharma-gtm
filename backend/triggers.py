"""
triggers.py
PHASE 6 — Commercial Triggers (the "decision engine").

Independent module signals are low value on their own. This layer CORRELATES
them across pillars into prioritized, field-ready alerts — the difference
between a dashboard and a decision engine.

Trigger types:
  - VULNERABILITY  (Market Access x Messaging): a new utilization-management
    gate (PA / Step Therapy) while the brand still markets "easy access".
  - PREDICTIVE     (Hiring x Regulatory): a regional sales-rep build-out paired
    with a recent label/approval or active trial -> launch acceleration.
  - INFLUENCE      (Open Payments): concentrated speaker/consulting spend in a
    region -> competitor locking up the local KOL/prescriber base.
  - RUNWAY         (Regulatory): long patent exclusivity -> durable competitor.

Reads stored snapshots (via overview) + the cached Open Payments snapshot.
Never re-scrapes. Deterministic + auditable (no LLM inference in the numbers).
"""

import json
from datetime import date, datetime

import llm
import overview
import store

_SEV_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}

# Daily cache for the reasoning-tier brief (keyed by drug+day+trigger signature)
# so the slow REASONING model is called at most once per drug per day.
_BRIEF_CACHE: dict[tuple, dict] = {}
_AFFORDABILITY = ("save", "saving", "afford", "access", "low cost", "$0", "as little as",
                  "easy", "covered", "copay", "co-pay")
_UM_CODES = ("prior authorization", "step therapy")


def _restrictions(ma: dict) -> list[str]:
    return [str(r) for r in (ma.get("restrictions") or [])]


def _has_um(ma: dict) -> list[str]:
    found = []
    for r in _restrictions(ma):
        low = r.lower()
        if any(c in low for c in _UM_CODES):
            found.append(r)
    return found


def _affordability_claim(msg: dict) -> str:
    snap = msg.get("snapshot") or {}
    claims = snap.get("claims") or {}
    for field in ("savings_offer", "core_claim", "price_announcement"):
        val = (claims.get(field) or {}).get("value", "")
        if val and any(k in val.lower() for k in _AFFORDABILITY):
            return val
    # fall back to core_claim text the overview already surfaced
    cc = msg.get("core_claim") or ""
    return cc if any(k in cc.lower() for k in _AFFORDABILITY) else ""


def _vulnerability(ma: dict, msg: dict) -> dict | None:
    if not (ma.get("available") and msg.get("available")):
        return None
    um = _has_um(ma)
    claim = _affordability_claim(msg)
    if not (um and claim):
        return None
    sev = "HIGH" if len(um) >= 2 else "MEDIUM"
    return {
        "type": "VULNERABILITY",
        "severity": sev,
        "title": "Access–messaging contradiction",
        "summary": f"Payer applies {', '.join(um)} on {ma.get('payer','the plan')}, "
                   f"yet the brand still markets easy access/affordability.",
        "evidence": [
            f"Formulary: {ma.get('tier','')} · {', '.join(um)} ({ma.get('payer','')})",
            f"Marketing claim: “{claim[:140]}”",
        ],
        "recommended_action": "Expose the friction in detail aids: contrast their PA/Step-Therapy "
                              "gate against our first-line/unrestricted coverage so reps win the "
                              "'time-to-therapy' argument.",
    }


_FUNC_LABEL = {"sales": "Sales", "medical_affairs": "Medical Affairs",
               "market_access": "Market Access", "manufacturing": "Manufacturing",
               "quality": "Quality", "clinical": "Clinical", "regulatory": "Regulatory"}


def _predictive(hir: dict, reg: dict) -> dict | None:
    if not hir.get("available"):
        return None
    total_sales = hir.get("sales") or 0          # NATIONAL sales-role count
    region = hir.get("geographic_cluster") or ""
    snap = hir.get("snapshot") or {}
    expansion = snap.get("expansion_signal_score", 0)
    reg_event = reg.get("approval_or_label_change") or reg.get("trial_status") or ""
    strong_hiring = total_sales >= 5 or expansion >= 55
    if not (strong_hiring and region and region != "Unknown"):
        return None

    # Break the HOT region down by function so the narrative matches the data
    # (don't call a manufacturing build-out a "sales offensive").
    region_jobs = [j for j in (snap.get("raw_jobs") or []) if j.get("cluster") == region]
    region_total = len(region_jobs)
    fcount: dict[str, int] = {}
    for j in region_jobs:
        f = j.get("function") or "other"
        fcount[f] = fcount.get(f, 0) + 1
    region_sales = fcount.get("sales", 0)
    dominant = max(fcount, key=fcount.get) if fcount else ""
    dom_label = _FUNC_LABEL.get(dominant, dominant.replace("_", " ").title() or "mixed")

    sev = "HIGH" if (total_sales >= 10 and reg_event) else "MEDIUM"

    if region_total == 0:                        # cluster labels didn't line up
        title = f"Regional expansion — {region}"
        summary = (f"Competitor is staffing up ({total_sales} sales roles nationally), "
                   f"focused on {region}" + (", alongside a regulatory move." if reg_event else "."))
        ev = [f"Hiring: {total_sales} sales roles nationally · expansion score {expansion} · focus {region}"]
        action = (f"Brief the field team on {region}; lock key accounts before their reps ramp.")
    elif region_sales >= 5:                       # genuine sales build-out in region
        title = f"Regional launch acceleration — {region}"
        summary = (f"Competitor is building a {region_sales}-rep sales presence in {region}"
                   + (", alongside a regulatory move." if reg_event else "."))
        ev = [f"Hiring: {region_sales} sales roles in {region} of {total_sales} nationally · "
              f"{region_total} total {region} roles · expansion score {expansion}"]
        action = (f"Deploy the defensive playbook in {region} now — brief the field team and lock "
                  "key accounts before their reps ramp.")
    else:                                         # region is led by a non-sales function
        title = f"Regional operations build-out — {region}"
        summary = (f"Competitor is scaling {dom_label}-led operations in {region} "
                   f"({region_total} roles; {region_sales} sales)"
                   + (", alongside a regulatory move." if reg_event else "."))
        ev = [f"Hiring: {region_total} {region} roles (mostly {dom_label}) · {region_sales} sales here · "
              f"{total_sales} sales nationally · expansion score {expansion}"]
        action = (f"Watch {region} for a supply/capacity or pre-launch build-out; pre-position "
                  "field and medical coverage before a sales ramp follows.")

    if reg.get("available") and reg_event:
        ev.append(f"Regulatory: {reg.get('trial_id','')} {reg_event}".strip())

    return {
        "type": "PREDICTIVE",
        "severity": sev,
        "title": title,
        "summary": summary,
        "evidence": ev,
        "recommended_action": action,
    }


def _influence(op: dict) -> dict | None:
    if not op or not op.get("by_state"):
        return None
    states = op["by_state"]
    top = states[0]
    total = op.get("total_amount", 0) or 1
    share = top["amount"] / total
    if top["amount"] < 50000 and share < 0.25:
        return None
    sev = "HIGH" if share >= 0.30 else "MEDIUM"
    kol = (op.get("top_kols") or [None])[0]
    ev = [f"${top['amount']:,} in speaker/consulting spend across {top['payments']} "
          f"payments in {top['state']} ({round(share*100)}% of national total)"]
    if kol:
        ev.append(f"Top KOL: {kol['name']} ({kol['state']}, {kol['specialty']}) — ${kol['amount']:,}")
    return {
        "type": "INFLUENCE",
        "severity": sev,
        "title": f"Influence spend concentrated in {top['state']}",
        "summary": f"{op.get('manufacturer','Competitor')} is concentrating KOL spend in "
                   f"{top['state']} — buying local prescriber influence.",
        "evidence": ev,
        "recommended_action": f"Prioritize medical/KOL engagement in {top['state']} before the "
                              "competitor locks in these speakers; align MSL coverage to the same prescribers.",
    }


def _runway(reg: dict) -> dict | None:
    if not reg.get("available"):
        return None
    loe = reg.get("loss_of_exclusivity_year")
    import re
    yr = re.search(r"\d{4}", str(loe or ""))
    if not yr:
        return None
    years = int(yr.group()) - datetime.now().year
    if years < 5:
        return None
    return {
        "type": "RUNWAY",
        "severity": "LOW",
        "title": f"Long exclusivity runway — {years} years",
        "summary": f"Patent protection runs to {loe}; no near-term generic/biosimilar relief.",
        "evidence": [f"Loss of exclusivity: {loe} (FDA Orange Book)"],
        "recommended_action": "Compete on access, service and KOL share — do not wait out the patent.",
    }


def _deterministic_brief(triggers: list[dict]) -> dict:
    """Rule-based brief when the reasoning model is unavailable."""
    if not triggers:
        return {"decision": "MONITOR",
                "headline": "No correlated triggers firing — signals are steady.",
                "priority_action": "Maintain current coverage; re-check on next refresh.",
                "rationale": "No cross-module contradictions or expansion signals detected.",
                "generated_by": "rule_based"}
    top = triggers[0]
    return {"decision": "ACT" if top["severity"] == "HIGH" else "PREPARE",
            "headline": top["title"],
            "priority_action": top["recommended_action"],
            "rationale": top["summary"],
            "generated_by": "rule_based"}


def _ai_brief(drug: str, triggers: list[dict]) -> dict:
    """REASONING-tier synthesis over the deterministic triggers.

    The numbers/evidence stay deterministic; the model only PRIORITIZES and
    explains the 'so what' — the decision-engine narrative. Grounded strictly
    in the triggers (no invented data). Cached once per drug per day.
    """
    sig = tuple(sorted((t["type"], t["severity"]) for t in triggers))
    key = (drug, date.today().isoformat(), sig)
    if key in _BRIEF_CACHE:
        return _BRIEF_CACHE[key]

    if not triggers or not llm.USE_LLM:
        brief = _deterministic_brief(triggers)
        _BRIEF_CACHE[key] = brief
        return brief

    prompt = (
        "You are a pharma competitive-intelligence DECISION ENGINE. Below are "
        f"deterministically-computed commercial triggers for the drug '{drug}', "
        "already ranked by severity. Using ONLY these triggers (do NOT invent "
        "numbers, drugs, or facts), decide what the field/brand team should do "
        "FIRST and why. Describe ONLY what the evidence states — do NOT exaggerate "
        "(e.g. if hiring is mostly manufacturing/operations, do not call it a sales "
        "offensive; use the region-specific counts exactly as given). Frame the action "
        "as a suggested starting point a human reviews — not medical or investment advice.\n"
        'Return ONLY compact JSON: {"decision":"ACT|PREPARE|MONITOR", '
        '"headline":"one line naming the single most important signal", '
        '"priority_action":"the one action to take first", '
        '"rationale":"2-3 sentences connecting the triggers across modules '
        '(why these signals together matter)"}\n\n'
        f"TRIGGERS:\n{json.dumps(triggers, default=str)[:5000]}"
    )
    d = llm.reason_json(prompt, max_tokens=900)
    if d and d.get("priority_action"):
        dec = str(d.get("decision", "PREPARE")).upper()
        d["decision"] = dec if dec in ("ACT", "PREPARE", "MONITOR") else "PREPARE"
        d["generated_by"] = "llm_reasoning"
        d["model"] = llm.AIML_MODEL_REASONING
        _BRIEF_CACHE[key] = d
        return d

    brief = _deterministic_brief(triggers)
    _BRIEF_CACHE[key] = brief
    return brief


def build_triggers(drug: str = "Ozempic") -> dict:
    ov = overview.build_overview(drug)
    m = ov["modules"]
    ma, msg, hir, reg = m["market_access"], m["messaging"], m["hiring"], m["regulatory"]
    op = store.get_last_open_payments(drug)  # cached only; never blocks

    candidates = [
        _vulnerability(ma, msg),
        _predictive(hir, reg),
        _influence(op),
        _runway(reg),
    ]
    triggers = [t for t in candidates if t]
    triggers.sort(key=lambda t: _SEV_RANK.get(t["severity"], 0), reverse=True)

    return {
        "drug": drug,
        "generated_at": datetime.now().isoformat(timespec="minutes"),
        "count": len(triggers),
        "triggers": triggers,
        "ai_brief": _ai_brief(drug, triggers),
    }
