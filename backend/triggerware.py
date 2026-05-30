"""
triggerware.py
AUTOMATION layer — bridges our live-web-data change detection to TriggerWare.ai
(or any event-driven workflow engine).

Model (matches TriggerWare's Connect → Correlate → Convert):
  - CONNECT : every event is appended to a local feed (data/events.json) that
              TriggerWare can connect to as a live data source (poll GET /events).
  - CONVERT : if TRIGGERWARE_WEBHOOK_URL is set, the event is also PUSHED to your
              TriggerWare workflow so it can turn the insight into an action
              (alert, downstream agent, task).

Emitting is best-effort and non-blocking: a slow/unreachable webhook never
stalls the scrape thread. Works fully offline (feed-only) until you paste a
webhook URL into config.py.
"""

import json
import os
import threading
import uuid
from datetime import datetime

import requests

from config import (EVENTS_DATA_FILE, TRIGGERWARE_ENABLED,
                    TRIGGERWARE_MIN_SEVERITY, TRIGGERWARE_WEBHOOK_URL)

_SEV_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
_MAX_EVENTS = 200
_lock = threading.Lock()


def _read() -> list[dict]:
    try:
        with open(EVENTS_DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return []


def _write(events: list[dict]) -> None:
    os.makedirs(os.path.dirname(EVENTS_DATA_FILE), exist_ok=True)
    with open(EVENTS_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(events[-_MAX_EVENTS:], f, indent=2)


def _push_webhook(event: dict) -> None:
    """Best-effort POST to the TriggerWare inbound webhook (own thread)."""
    try:
        requests.post(TRIGGERWARE_WEBHOOK_URL, json=event, timeout=8)
    except Exception:
        pass


def emit_event(event_type: str, drug: str, severity: str, title: str,
               summary: str, payload: dict | None = None) -> dict:
    """Record a workflow event. Always logged to the local feed; pushed to the
    TriggerWare webhook when enabled and severity >= TRIGGERWARE_MIN_SEVERITY."""
    severity = (severity or "LOW").upper()
    event = {
        "id": uuid.uuid4().hex[:12],
        "ts": datetime.now().isoformat(timespec="seconds"),
        "type": event_type,           # data_change | trigger_fired | test
        "drug": drug,
        "severity": severity,
        "title": title,
        "summary": summary,
        "payload": payload or {},
        "delivered_to_triggerware": False,
    }

    meets = _SEV_RANK.get(severity, 0) >= _SEV_RANK.get(TRIGGERWARE_MIN_SEVERITY, 2)
    if TRIGGERWARE_ENABLED and meets:
        event["delivered_to_triggerware"] = True
        threading.Thread(target=_push_webhook, args=(dict(event),), daemon=True).start()

    with _lock:
        events = _read()
        events.append(event)
        _write(events)
    return event


def emit_market_access_change(drug: str, snapshot: dict) -> dict | None:
    """Translate a market-access change-detection result into an event.
    Returns the event, or None if there's nothing material to report."""
    cd = (snapshot or {}).get("change_detection", {}) or {}
    changes = [c for c in (cd.get("what_changed") or [])
               if "baseline" not in c.lower() and "no material" not in c.lower()]
    if not changes:
        return None
    joined = " ".join(changes).lower()
    # Severity heuristic: access/formulary moves are the highest-impact.
    if "tier" in joined or "restriction" in joined or "excluded" in joined:
        severity = "HIGH"
    elif "list price" in joined or "procurement" in joined or "rfp" in joined:
        severity = "MEDIUM"
    else:
        severity = "LOW"
    f = snapshot.get("formulary", {}) or {}
    return emit_event(
        "data_change", drug, severity,
        title=f"{drug}: market-access change detected",
        summary="; ".join(changes)[:240],
        payload={"payer": f.get("payer", ""), "tier": f.get("tier", ""),
                 "what_changed": changes,
                 "source": "Bright Data market-access scrape"},
    )


def get_events(limit: int = 50, drug: str | None = None) -> dict:
    with _lock:
        events = _read()
    if drug:
        events = [e for e in events if e.get("drug") == drug]
    events = list(reversed(events))[:limit]      # newest first
    return {
        "enabled": TRIGGERWARE_ENABLED,
        "mode": "webhook+feed" if TRIGGERWARE_ENABLED else "feed-only",
        "min_severity": TRIGGERWARE_MIN_SEVERITY,
        "count": len(events),
        "events": events,
    }


def get_events_table(limit: int = 100, drug: str | None = None) -> list[dict]:
    """Flat, tabular rows for a TriggerWare Custom Connector to map to a SQL
    virtual table (one row per event, scalar columns only — no nested payload)."""
    with _lock:
        events = _read()
    if drug:
        events = [e for e in events if e.get("drug") == drug]
    rows = []
    for e in reversed(events[-limit:]):          # newest first
        p = e.get("payload") or {}
        rows.append({
            "id": e.get("id", ""),
            "ts": e.get("ts", ""),
            "type": e.get("type", ""),
            "drug": e.get("drug", ""),
            "severity": e.get("severity", ""),
            "severity_rank": _SEV_RANK.get(e.get("severity", "LOW"), 0),
            "title": e.get("title", ""),
            "summary": e.get("summary", ""),
            "payer": p.get("payer", ""),
            "source": p.get("source", ""),
        })
    return rows
