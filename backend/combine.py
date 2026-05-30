"""
combine.py
Merge GoodRx + PR Newswire into one pricing signal and compute threat level.
"""

import re
from datetime import date

# Words signalling an aggressive competitive pricing move.
_CUT_WORDS = re.compile(
    r"reduc|lower|cut|slash|introductory|self[- ]pay|discount|\bdrop", re.I
)


def combine(goodrx: dict, prnews: dict) -> dict:
    headline = prnews.get("headline") or ""
    snippet = prnews.get("snippet") or ""
    text = f"{headline} {snippet}"

    has_announcement = bool(prnews.get("source_url"))
    is_price_cut = bool(_CUT_WORDS.search(text)) if has_announcement else False

    # Threat level:
    #  HIGH   -> an official price-cut / cheaper self-pay announcement exists
    #  MEDIUM -> an announcement exists but isn't clearly a cut
    #  LOW    -> no announcement found
    if not has_announcement:
        threat = "LOW"
    elif is_price_cut:
        threat = "HIGH"
    else:
        threat = "MEDIUM"

    # Human-readable summary of the change. This describes the MANUFACTURER
    # LIST price (from the official announcement), NOT the GoodRx cash price.
    change_summary = None
    if has_announcement:
        price_info = prnews.get("price_info")
        effective = prnews.get("effective_date")
        announced = prnews.get("date")
        if price_info and effective:
            change_summary = (
                f"New official list price {price_info}, effective {effective}"
            )
            if announced:
                change_summary += f" (announced {announced})"
        elif price_info and announced:
            change_summary = (
                f"New official list price {price_info} (announced {announced})"
            )
        elif price_info:
            change_summary = f"New official list price {price_info}"
        elif announced:
            change_summary = f"Pricing announcement on {announced}"
        else:
            change_summary = headline

    return {
        "type": "pricing",
        "date": date.today().isoformat(),
        "competitor": prnews.get("company") or goodrx.get("manufacturer"),
        "drug": goodrx.get("drug_name"),
        "dosage": goodrx.get("dosage"),
        "sources": {
            "goodrx": {
                "lowest_price": goodrx.get("lowest_price"),
                "retail_price": goodrx.get("retail_price"),
                "discount": goodrx.get("discount"),
                "pharmacies": goodrx.get("pharmacies", []),
                "savings": goodrx.get("savings"),
            },
            "pr_newswire": {
                "headline": prnews.get("headline"),
                "date": prnews.get("date"),
                "effective_date": prnews.get("effective_date"),
                "price_info": prnews.get("price_info"),
                "snippet": prnews.get("snippet"),
                "source_url": prnews.get("source_url"),
            },
        },
        "price_change_detected": has_announcement,
        "change_summary": change_summary,
        "threat_level": threat,
    }
