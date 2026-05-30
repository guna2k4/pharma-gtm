"""
tw_client.py
Thin, graceful client for the TriggerWare.ai REST API.

Used by the "KOL Target Finder": given the competitor's hot hiring state, pull
the US teaching hospitals there (CMS Open Payments `openpayments_hospitals`
catalog connector) — the concrete institutions to prioritize for KOL / MSL
coverage. Every call degrades to empty on any failure, so the dashboard never
breaks because of TriggerWare flakiness.
"""

import re

import requests

from config import TRIGGERWARE_API_KEY

BASE = "https://api.triggerware.com"
SOURCE = "TriggerWare · CMS Open Payments (teaching hospitals)"


def _query(sql: str, timeout: int = 40) -> list | None:
    """Run a SQL query via TriggerWare. Returns row list, or None on failure."""
    if not TRIGGERWARE_API_KEY.strip():
        return None
    try:
        r = requests.post(
            f"{BASE}/query",
            headers={"Api-Key": TRIGGERWARE_API_KEY, "Content-Type": "application/json"},
            json={"language": "sql", "query": sql},
            timeout=timeout,
        )
        if r.ok:
            return r.json().get("rows") or []
    except Exception:
        pass
    return None


def teaching_hospitals(state: str, limit: int = 12) -> dict:
    """US teaching hospitals in `state` via TriggerWare. Always returns a dict
    (available=False if no 2-letter state or TriggerWare is unreachable)."""
    state = (state or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", state):
        return {"state": state, "hospitals": [], "source": SOURCE, "available": False}

    sql = (f"SELECT name, city, ccn FROM openpayments_hospitals "
           f"WHERE state = '{state}' LIMIT {int(limit)}")
    rows = _query(sql)
    hospitals = [{"name": r[0], "city": r[1], "ccn": r[2]}
                 for r in (rows or []) if r and len(r) >= 3]
    return {"state": state, "hospitals": hospitals, "source": SOURCE,
            "available": bool(hospitals)}
