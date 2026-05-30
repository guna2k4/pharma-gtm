"""
watchlist.py
Multi-drug Market Access watchlist. Runs the SAME market_access engine for each
drug in config.WATCHLIST_DRUGS, caches the latest snapshot per drug (in the
history file), and refreshes in a background thread so the UI stays responsive.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import market_access
import messaging
import store
from config import WATCHLIST_DRUGS

# Background refresh status (in-process).
_status = {"running": False, "done": 0, "total": len(WATCHLIST_DRUGS),
           "started_at": None, "finished_at": None, "current": None}
_lock = threading.Lock()


def _summarize(drug: str, snap: dict | None) -> dict:
    """Compact summary for a watchlist grid card."""
    if not snap:
        return {"drug": drug, "has_data": False}
    p = snap.get("pricing", {})
    f = snap.get("formulary", {})
    pr = snap.get("procurement", {})
    cd = snap.get("change_detection", {})
    return {
        "drug": drug,
        "has_data": True,
        "captured_at": snap.get("captured_at", ""),
        "list_price": p.get("list_price"),
        "list_price_status": p.get("list_price_status", ""),
        "market_cash_price": p.get("market_cash_price"),
        "tier": f.get("tier", ""),
        "restrictions": f.get("restrictions", []),
        "payer": f.get("payer", ""),
        "formulary_verified": f.get("validated", False),
        "formulary_confidence": f.get("confidence", 0),
        "procurement_status": pr.get("status", ""),
        "procurement_found": pr.get("signal_found", False),
        "what_changed": cd.get("what_changed", []),
        # full snapshot for the details view (served from cache, no re-scrape)
        "snapshot": snap,
    }


def get_watchlist() -> dict:
    drugs = [_summarize(d, store.get_last_market_access(d)) for d in WATCHLIST_DRUGS]
    with _lock:
        status = dict(_status)
    return {"status": status, "drugs": drugs}


def get_status() -> dict:
    with _lock:
        return dict(_status)


def _refresh_one(drug: str, force: bool) -> None:
    """Refresh a single drug unless it's already captured today (resumable).
    Emits a TriggerWare event when change-detection finds a material change."""
    today = date.today().isoformat()
    existing = store.get_last_market_access(drug)
    if not force and existing and existing.get("captured_at") == today:
        return
    try:
        snap = market_access.build_market_access(drug)
        try:
            import triggerware
            triggerware.emit_market_access_change(drug, snap)
        except Exception:
            pass  # automation must never break the scrape
    except Exception:
        pass


def _run_refresh(force: bool = False):
    # Scraping is network I/O-bound, so fan out across threads to fetch all
    # watchlist drugs CONCURRENTLY instead of one-by-one.
    with ThreadPoolExecutor(max_workers=min(7, len(WATCHLIST_DRUGS))) as ex:
        futures = {ex.submit(_refresh_one, drug, force): drug for drug in WATCHLIST_DRUGS}
        done = 0
        for fut in as_completed(futures):
            done += 1
            with _lock:
                _status["done"] = done
                _status["current"] = futures[fut]
    with _lock:
        _status["running"] = False
        _status["current"] = None
        _status["finished_at"] = time.time()


def start_refresh() -> dict:
    with _lock:
        if _status["running"]:
            return {"started": False, "reason": "already running",
                    "done": _status["done"], "total": _status["total"]}
        _status.update({"running": True, "done": 0,
                        "total": len(WATCHLIST_DRUGS),
                        "started_at": time.time(), "finished_at": None,
                        "current": None})
    threading.Thread(target=_run_refresh, daemon=True).start()
    return {"started": True, "total": len(WATCHLIST_DRUGS)}


# ===========================================================================
#  MESSAGING watchlist (same pattern, separate status)
# ===========================================================================
_msg_status = {"running": False, "done": 0, "total": len(WATCHLIST_DRUGS),
               "started_at": None, "finished_at": None, "current": None}
_msg_lock = threading.Lock()


def _summarize_msg(drug: str, snap: dict | None) -> dict:
    if not snap:
        return {"drug": drug, "has_data": False}
    claims = snap.get("claims", {}) or {}
    drift = snap.get("drift", {}) or {}
    status = snap.get("source_status", {}) or {}

    def cv(field):
        return (claims.get(field) or {}).get("value", "")

    return {
        "drug": drug,
        "has_data": True,
        "date": snap.get("date", ""),
        "competitor": snap.get("competitor", ""),
        "sentiment": snap.get("message_sentiment", ""),
        "confidence": snap.get("confidence_score", 0),
        "claim_type": cv("claim_type"),
        "core_claim": cv("core_claim"),
        "savings_offer": cv("savings_offer"),
        "safety_message": cv("safety_message"),
        "price_announcement": cv("price_announcement"),
        "drift_detected": drift.get("drift_detected", False),
        "source_status": status,
        "snapshot": snap,
    }


def get_messaging_watchlist() -> dict:
    drugs = [_summarize_msg(d, store.get_last_messaging(d)) for d in WATCHLIST_DRUGS]
    with _msg_lock:
        status = dict(_msg_status)
    return {"status": status, "drugs": drugs}


def get_messaging_status() -> dict:
    with _msg_lock:
        return dict(_msg_status)


def _refresh_one_msg(drug: str) -> None:
    today = date.today().isoformat()
    existing = store.get_last_messaging(drug)
    if existing and existing.get("date") == today:
        return
    try:
        messaging.build_messaging_card(drug)
    except Exception:
        pass


def _run_messaging_refresh():
    with ThreadPoolExecutor(max_workers=min(7, len(WATCHLIST_DRUGS))) as ex:
        futures = {ex.submit(_refresh_one_msg, drug): drug for drug in WATCHLIST_DRUGS}
        done = 0
        for fut in as_completed(futures):
            done += 1
            with _msg_lock:
                _msg_status["done"] = done
                _msg_status["current"] = futures[fut]
    with _msg_lock:
        _msg_status["running"] = False
        _msg_status["current"] = None
        _msg_status["finished_at"] = time.time()


def start_messaging_refresh() -> dict:
    with _msg_lock:
        if _msg_status["running"]:
            return {"started": False, "reason": "already running",
                    "done": _msg_status["done"], "total": _msg_status["total"]}
        _msg_status.update({"running": True, "done": 0,
                            "total": len(WATCHLIST_DRUGS),
                            "started_at": time.time(), "finished_at": None,
                            "current": None})
    threading.Thread(target=_run_messaging_refresh, daemon=True).start()
    return {"started": True, "total": len(WATCHLIST_DRUGS)}
