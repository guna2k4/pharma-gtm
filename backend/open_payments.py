"""
open_payments.py
PHASE 5 — Influence / KOL intelligence from CMS Open Payments (Sunshine Act).

Every payment a pharma manufacturer makes to a US physician (speaker fees,
consulting, honoraria) is legally disclosed in this public federal dataset.
We query it per drug, focus on the KOL-relevant payment categories (speaker /
consulting / faculty), and aggregate into:
  - by_state            : influence spend $ + payment count per state
  - top_kols            : highest-paid prescribers (the competitor's KOL network)
  - nature_breakdown    : where the money goes (speaker vs consulting vs ...)
  - totals              : total $ and payment count

Public record only — no personal/social data. Cached once per drug per day
(store history) so repeat loads are instant. Falls back to a curated mock if
the public API is unreachable (labelled data_mode="mock").
"""

from datetime import date

import requests

import store
import messaging_sources
import open_payments_mock
from config import (OPEN_PAYMENTS_DATASETS, OPEN_PAYMENTS_YEAR,
                    OPEN_PAYMENTS_SOURCE)

_BASE = "https://openpaymentsdata.cms.gov/api/1/datastore/query/{ds}/0"

# KOL-relevant payment categories (exclude $-noise like food/beverage, travel).
# Ordered most→least common; we sample a bounded number of these high-value
# records (the speaker/consulting money IS the KOL signal) rather than scanning
# all ~150k food-and-beverage rows.
_HIGH_VALUE_NATURES = [
    "Compensation for services other than consulting, including serving as "
    "faculty or as a speaker at a venue other than a continuing education program",
    "Consulting Fee",
]
_SAMPLE_CAP = 400  # high-value records to pull per drug (bounded for speed)
_NATURE_LABEL = {
    "Compensation for services other than consulting, including serving as "
    "faculty or as a speaker at a venue other than a continuing education program":
        "Speaker / Faculty Fees",
    "Compensation for serving as faculty or as a speaker for a medical "
    "education program": "CME Speaker Fees",
    "Consulting Fee": "Consulting Fee",
    "Honoraria": "Honoraria",
}
_DRUG_FIELD = "name_of_drug_or_biological_or_device_or_medical_supply_1"


def _nat_label(nat: str) -> str:
    """Human label for a payment nature; unknown/blank/'Other' -> General/Admin."""
    nat = (nat or "").strip()
    if not nat or nat.lower() == "other":
        return "General / Admin"
    return _NATURE_LABEL.get(nat, nat)


def _manufacturer(drug: str) -> str:
    src = messaging_sources.get_sources(drug) or {}
    return src.get("manufacturer", "")


def _fetch_category(ds: str, drug: str, nature: str, cap: int) -> list[dict]:
    """One bounded query for (drug, nature). The nature filter is an unindexed
    server scan, so we fetch a single capped page (no deep pagination) and use a
    generous timeout."""
    params = {
        "limit": cap,
        "conditions[0][property]": _DRUG_FIELD,
        "conditions[0][value]": drug,
        "conditions[0][operator]": "=",
        "conditions[1][property]": "nature_of_payment_or_transfer_of_value",
        "conditions[1][value]": nature,
        "conditions[1][operator]": "=",
    }
    resp = requests.get(_BASE.format(ds=ds), params=params, timeout=150)
    resp.raise_for_status()
    return resp.json().get("results") or []


def _specialty(raw: str) -> str:
    """Open Payments specialty is a pipe-delimited taxonomy
    ('Allopathic & Osteopathic Physicians|Internal Medicine|Endocrinology').
    Keep the most specific (last) segment."""
    parts = [p.strip() for p in (raw or "").split("|") if p.strip()]
    return parts[-1] if parts else ""


def _to_float(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("$", "") or 0)
    except (ValueError, TypeError):
        return 0.0


def _aggregate(rows: list[dict]) -> dict:
    by_state: dict[str, dict] = {}
    physicians: dict[tuple, dict] = {}
    natures: dict[str, dict] = {}
    total_amount = 0.0

    for r in rows:
        amt = _to_float(r.get("total_amount_of_payment_usdollars"))
        total_amount += amt
        st = (r.get("recipient_state") or "").strip().upper()
        if len(st) == 2:
            s = by_state.setdefault(st, {"state": st, "amount": 0.0, "payments": 0})
            s["amount"] += amt
            s["payments"] += 1

        first = (r.get("covered_recipient_first_name") or "").strip().title()
        last = (r.get("covered_recipient_last_name") or "").strip().title()
        if first or last:
            key = (first, last, st)
            p = physicians.setdefault(key, {
                "name": f"{first} {last}".strip(), "state": st,
                "specialty": _specialty(r.get("covered_recipient_specialty_1")),
                "amount": 0.0, "payments": 0, "natures": {},
            })
            p["amount"] += amt
            p["payments"] += 1
            nat = r.get("nature_of_payment_or_transfer_of_value") or ""
            p["natures"][nat] = p["natures"].get(nat, 0) + amt

        nat = r.get("nature_of_payment_or_transfer_of_value") or "Other"
        n = natures.setdefault(nat, {"nature": _nat_label(nat), "amount": 0.0, "count": 0})
        n["amount"] += amt
        n["count"] += 1

    states = sorted(by_state.values(), key=lambda x: x["amount"], reverse=True)
    for s in states:
        s["amount"] = round(s["amount"])

    kols = []
    for p in sorted(physicians.values(), key=lambda x: x["amount"], reverse=True)[:12]:
        top_nat = max(p["natures"], key=p["natures"].get) if p["natures"] else ""
        kols.append({
            "name": p["name"], "state": p["state"], "specialty": p["specialty"],
            "amount": round(p["amount"]), "payments": p["payments"],
            "top_nature": _nat_label(top_nat),
        })

    nature_breakdown = sorted(
        ({"nature": v["nature"], "amount": round(v["amount"]), "count": v["count"]}
         for v in natures.values()),
        key=lambda x: x["amount"], reverse=True)

    return {
        "by_state": states,
        "top_kols": kols,
        "nature_breakdown": nature_breakdown,
        "total_amount": round(total_amount),
        "total_payments": sum(s["payments"] for s in states),
    }


def build_open_payments(drug: str = "Ozempic", force: bool = False) -> dict:
    """Cached daily. Returns the influence-spend snapshot for a drug."""
    today = date.today().isoformat()
    cached = store.get_last_open_payments(drug)
    if cached and not force and cached.get("captured_at") == today:
        return cached

    manufacturer = _manufacturer(drug)
    year = OPEN_PAYMENTS_YEAR
    ds = OPEN_PAYMENTS_DATASETS.get(year)

    snapshot = {"drug": drug, "manufacturer": manufacturer, "program_year": year,
                "source_url": OPEN_PAYMENTS_SOURCE, "captured_at": today}

    try:
        rows = []
        for nature in _HIGH_VALUE_NATURES:
            try:
                rows.extend(_fetch_category(ds, drug, nature, _SAMPLE_CAP))
            except Exception:
                continue  # one slow/failed category shouldn't sink the rest
        if not rows:
            raise ValueError("no records returned")
        agg = _aggregate(rows)
        agg["matched_count"] = len(rows)
        agg["data_mode"] = "live"
        snapshot.update(agg)
    except Exception:
        snapshot.update(open_payments_mock.build_mock(drug, manufacturer, year))

    store.save_open_payments(snapshot)
    return snapshot
