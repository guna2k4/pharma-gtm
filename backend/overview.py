"""
overview.py
Cross-module unifier. Pulls the latest stored snapshot from all 4 modules for a
single drug/product and assembles:
  - a per-module snapshot summary (normalized)
  - a cross-module timeline of change events (from snapshot diffs / history)
  - an aggregated source panel (verified links, de-duped)
  - an explanation layer (what changed, why it matters, confidence) for GTM users

Snapshot history (store.py) is the source of truth. This module only READS and
merges; it does not re-scrape.
"""

import store


def _market_access(drug: str) -> dict | None:
    return store.get_last_market_access(drug)


def _messaging(drug: str) -> dict | None:
    return store.get_last_messaging(drug)


# Low-signal phrasing we don't want cluttering the timeline when a real event
# exists for the same module/date.
_NOISE = ("no change", "no material", "baseline", "unchanged")


def _is_noise(event: str) -> bool:
    low = (event or "").lower()
    return any(n in low for n in _NOISE)


def _dedup_timeline(raw: list[dict]) -> list[dict]:
    """
    Collapse to ONE entry per (module, date): merge duplicate snapshots, drop
    noise events if a meaningful one exists, and join distinct meaningful events.
    """
    groups: dict[tuple, list[dict]] = {}
    for e in raw:
        groups.setdefault((e["module"], e.get("date", "")), []).append(e)

    merged = []
    for (module, dt), evs in groups.items():
        meaningful = [e for e in evs if not _is_noise(e["event"])]
        # If nothing meaningful, show a SINGLE representative noise event (the
        # most recent) rather than joining "baseline; no change; ...".
        chosen = meaningful if meaningful else [evs[-1]]
        # Unique event strings, order-preserved.
        seen, uniq = set(), []
        for e in chosen:
            if e["event"] not in seen:
                seen.add(e["event"])
                uniq.append(e)
        why = next((e["why"] for e in uniq if e.get("why")), "")
        merged.append({
            "module": module,
            "date": dt,
            "event": "; ".join(e["event"] for e in uniq),
            "why": why,
            "confidence": max((e.get("confidence", 0) for e in uniq), default=0),
            "is_change": bool(meaningful),
        })

    merged.sort(key=lambda e: e.get("date", ""), reverse=True)
    return merged


def _timeline_events(drug: str) -> list[dict]:
    """Merge change events from each module's stored history, de-duplicated."""
    events = []

    # Market Access change history.
    for snap in store.get_all_market_access():
        if (snap.get("drug") or "").lower() != drug.lower():
            continue
        cd = snap.get("change_detection", {})
        for ch in cd.get("what_changed", []):
            events.append({
                "module": "Market Access",
                "date": snap.get("captured_at", snap.get("date", "")),
                "event": ch,
                "why": cd.get("why_it_matters", ""),
                "confidence": cd.get("confidence", 0),
            })

    # Messaging drift history.
    for snap in store.get_all_messaging_signals():
        if (snap.get("drug") or "").lower() != drug.lower():
            continue
        dr = snap.get("drift", {})
        for ch in dr.get("what_changed", []):
            events.append({
                "module": "Messaging",
                "date": snap.get("date", ""),
                "event": ch,
                "why": dr.get("why_it_matters", ""),
                "confidence": dr.get("confidence", 0),
            })

    # Hiring change history (stored per drug).
    for snap in store.get_all_hiring():
        if (snap.get("drug") or "").lower() != drug.lower():
            continue
        cd = snap.get("change_detection", {})
        for ch in cd.get("what_changed", []):
            events.append({
                "module": "Hiring",
                "date": snap.get("captured_at", ""),
                "event": ch,
                "why": snap.get("signals", {}).get("strategic_interpretation", ""),
                "confidence": snap.get("confidence", 0),
            })

    # Regulatory change history.
    for snap in store.get_all_regulatory():
        if (snap.get("drug") or "").lower() != drug.lower():
            continue
        cd = snap.get("change_detection", {})
        for ch in cd.get("what_changed", []):
            events.append({
                "module": "Regulatory",
                "date": snap.get("captured_at", ""),
                "event": ch,
                "why": "",
                "confidence": round((snap.get("regulatory_impact_score", 0)) / 100, 2),
            })

    return _dedup_timeline(events)


def _sources(*snaps_with_labels) -> list[dict]:
    """De-duped verified source panel across modules."""
    seen, panel = set(), []
    def add(module, url):
        if url and url not in seen:
            seen.add(url)
            panel.append({"module": module, "url": url})
    for label, snap in snaps_with_labels:
        snap = snap or {}
        for u in snap.get("source_urls", []):
            add(label, u)
        # single-URL fields
        for key in ("source_url", "fda_source_url"):
            add(label, snap.get(key))
    return panel


def build_overview(drug: str = "Ozempic") -> dict:
    ma = _market_access(drug)
    msg = _messaging(drug)
    hir = store.get_last_hiring_by_drug(drug)
    reg = store.get_last_regulatory(drug)

    modules = {
        "market_access": {
            "available": bool(ma),
            "list_price": (ma or {}).get("pricing", {}).get("list_price"),
            "tier": (ma or {}).get("formulary", {}).get("tier"),
            "payer": (ma or {}).get("formulary", {}).get("payer"),
            "restrictions": (ma or {}).get("formulary", {}).get("restrictions", []),
            "confidence": (ma or {}).get("formulary", {}).get("confidence", 0),
            "why_it_matters": (ma or {}).get("change_detection", {}).get("why_it_matters", ""),
            "snapshot": ma,
        },
        "messaging": {
            "available": bool(msg),
            "core_claim": (msg or {}).get("claims", {}).get("core_claim", {}).get("value", ""),
            "sentiment": (msg or {}).get("message_sentiment", ""),
            "drift_detected": (msg or {}).get("drift", {}).get("drift_detected", False),
            "confidence": (msg or {}).get("confidence_score", 0),
            "snapshot": msg,
        },
        "hiring": {
            "available": bool(hir),
            "sales": (hir or {}).get("signals", {}).get("sales_hiring", 0),
            "medical_affairs": (hir or {}).get("signals", {}).get("medical_affairs_hiring", 0),
            "market_access": (hir or {}).get("signals", {}).get("market_access_hiring", 0),
            "manufacturing": (hir or {}).get("signals", {}).get("manufacturing_hiring", 0),
            "geographic_cluster": (hir or {}).get("signals", {}).get("geographic_cluster", ""),
            "confidence": (hir or {}).get("confidence", 0),
            "note": "Run the Hiring tab to populate.",
            "snapshot": hir,
        },
        "regulatory": {
            "available": bool(reg),
            "trial_id": (reg or {}).get("trial_id", ""),
            "trial_phase": (reg or {}).get("trial_phase", ""),
            "trial_status": (reg or {}).get("trial_status", ""),
            "approval_or_label_change": (reg or {}).get("approval_or_label_change", ""),
            "loss_of_exclusivity_year": (reg or {}).get("patent_exclusivity", {}).get("loss_of_exclusivity_year", ""),
            "confidence": round((reg or {}).get("regulatory_impact_score", 0) / 100, 2),
            "note": "Run the Regulatory tab to populate.",
            "snapshot": reg,
        },
    }

    return {
        "drug": drug,
        "modules": modules,
        "timeline": _timeline_events(drug),
        "sources": _sources(("Market Access", ma), ("Messaging", msg),
                            ("Hiring", hir), ("Regulatory", reg)),
    }
