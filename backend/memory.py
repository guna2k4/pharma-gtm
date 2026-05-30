"""
memory.py
OPTIONAL semantic-memory layer (Cognee). This is NOT the source of truth —
deterministic snapshot history (store.py) remains authoritative for change
detection. Cognee is used only to remember normalized outputs / prior
interpretations so the agent can recall context semantically across sessions.

Everything here degrades to a no-op if Cognee isn't installed or USE_COGNEE is
False, so the platform runs identically without it.
"""

import json

try:
    from config import USE_COGNEE
except Exception:
    USE_COGNEE = False

_enabled = bool(USE_COGNEE)
_log_path = "data/memory_log.jsonl"


def remember(module: str, drug: str, snapshot: dict) -> None:
    """
    Store a normalized snapshot in semantic memory (best-effort). Always also
    appends to a local JSONL trail so 'memory' works even without Cognee.
    """
    record = {"module": module, "drug": drug,
              "summary": _summarize(module, snapshot)}
    # Local durable trail (always on) — cheap stand-in / audit log.
    try:
        import os
        os.makedirs("data", exist_ok=True)
        with open(_log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass

    if not _enabled:
        return
    # Cognee path (optional, lazy import).
    try:
        import cognee  # noqa: F401
        import asyncio
        text = f"[{module}] {drug}: {record['summary']}"
        asyncio.run(cognee.add(text))
    except Exception:
        pass


def recall(query: str) -> list[str]:
    """Semantic recall across sessions (best-effort). [] if unavailable."""
    if not _enabled:
        return []
    try:
        import cognee
        import asyncio
        results = asyncio.run(cognee.search(query))
        return [str(r) for r in (results or [])][:10]
    except Exception:
        return []


def _summarize(module: str, snap: dict) -> str:
    if module == "market_access":
        f = snap.get("formulary", {})
        p = snap.get("pricing", {})
        return (f"list {p.get('list_price')} · {f.get('payer')} {f.get('tier')} · "
                f"{', '.join((snap.get('change_detection') or {}).get('what_changed', []))}")
    if module == "messaging":
        c = snap.get("claims", {})
        return (f"core claim: {(c.get('core_claim') or {}).get('value','')[:80]} · "
                f"drift: {(snap.get('drift') or {}).get('drift_detected')}")
    return json.dumps(snap)[:200]
