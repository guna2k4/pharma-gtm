"""
store.py
Simple local JSON storage (no Cognee). Append + retrieve pricing signals.
"""

import json
import os

from config import (DATA_FILE, MESSAGING_DATA_FILE, MARKET_ACCESS_DATA_FILE,
                    HIRING_DATA_FILE, REGULATORY_DATA_FILE, OPEN_PAYMENTS_DATA_FILE)


def _load_file(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, ValueError):
        return []


def _load_all() -> list[dict]:
    return _load_file(DATA_FILE)


def save_signal(signal: dict) -> None:
    """Append a pricing signal to the JSON file."""
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    data = _load_all()
    data.append(signal)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def save_messaging_signal(signal: dict) -> None:
    """Append a messaging signal to its own JSON file."""
    os.makedirs(os.path.dirname(MESSAGING_DATA_FILE), exist_ok=True)
    data = _load_file(MESSAGING_DATA_FILE)
    data.append(signal)
    with open(MESSAGING_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_all_messaging_signals() -> list[dict]:
    return _load_file(MESSAGING_DATA_FILE)


def get_last_messaging(drug: str) -> dict | None:
    """Most recent stored messaging snapshot for this drug (for drift detection)."""
    drug = (drug or "").lower()
    runs = [r for r in _load_file(MESSAGING_DATA_FILE)
            if (r.get("drug") or "").lower() == drug]
    return runs[-1] if runs else None


# --- Market Access change-detection history --------------------------------

def get_last_market_access(drug: str) -> dict | None:
    """Return the most recent stored snapshot for this drug, if any."""
    drug = (drug or "").lower()
    runs = [r for r in _load_file(MARKET_ACCESS_DATA_FILE)
            if (r.get("drug") or "").lower() == drug]
    return runs[-1] if runs else None


def save_market_access(snapshot: dict) -> None:
    """Append a market-access snapshot to the history file."""
    os.makedirs(os.path.dirname(MARKET_ACCESS_DATA_FILE), exist_ok=True)
    data = _load_file(MARKET_ACCESS_DATA_FILE)
    data.append(snapshot)
    with open(MARKET_ACCESS_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_all_market_access() -> list[dict]:
    return _load_file(MARKET_ACCESS_DATA_FILE)


# --- Hiring history (change detection) -------------------------------------

def get_last_hiring(company: str) -> dict | None:
    company = (company or "").lower()
    runs = [r for r in _load_file(HIRING_DATA_FILE)
            if (r.get("company") or "").lower() == company]
    return runs[-1] if runs else None


def save_hiring(snapshot: dict) -> None:
    os.makedirs(os.path.dirname(HIRING_DATA_FILE), exist_ok=True)
    data = _load_file(HIRING_DATA_FILE)
    data.append(snapshot)
    with open(HIRING_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_last_hiring_by_drug(drug: str) -> dict | None:
    drug = (drug or "").lower()
    runs = [r for r in _load_file(HIRING_DATA_FILE)
            if (r.get("drug") or "").lower() == drug]
    return runs[-1] if runs else None


def get_all_hiring() -> list[dict]:
    return _load_file(HIRING_DATA_FILE)


# --- Regulatory / clinical history (change detection) ----------------------

def get_last_regulatory(drug: str) -> dict | None:
    drug = (drug or "").lower()
    runs = [r for r in _load_file(REGULATORY_DATA_FILE)
            if (r.get("drug") or "").lower() == drug]
    return runs[-1] if runs else None


def save_regulatory(snapshot: dict) -> None:
    os.makedirs(os.path.dirname(REGULATORY_DATA_FILE), exist_ok=True)
    data = _load_file(REGULATORY_DATA_FILE)
    data.append(snapshot)
    with open(REGULATORY_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_all_regulatory() -> list[dict]:
    return _load_file(REGULATORY_DATA_FILE)


# --- Open Payments / influence history -------------------------------------

def get_last_open_payments(drug: str) -> dict | None:
    drug = (drug or "").lower()
    runs = [r for r in _load_file(OPEN_PAYMENTS_DATA_FILE)
            if (r.get("drug") or "").lower() == drug]
    return runs[-1] if runs else None


def save_open_payments(snapshot: dict) -> None:
    os.makedirs(os.path.dirname(OPEN_PAYMENTS_DATA_FILE), exist_ok=True)
    data = _load_file(OPEN_PAYMENTS_DATA_FILE)
    data.append(snapshot)
    with open(OPEN_PAYMENTS_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_all_signals() -> list[dict]:
    return _load_all()


def search_signals(query: str) -> list[dict]:
    """Naive substring search across drug / competitor fields."""
    q = query.lower()
    out = []
    for s in _load_all():
        haystack = f"{s.get('drug','')} {s.get('competitor','')}".lower()
        if q in haystack:
            out.append(s)
    return out
