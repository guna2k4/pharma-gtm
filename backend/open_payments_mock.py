"""
open_payments_mock.py
Curated, realistic fallback for the CMS Open Payments (Sunshine Act) layer,
used only when the public API is unreachable. Grounded in the real
manufacturers and the regions where these GLP-1 makers concentrate field
activity. Clearly labelled data_mode="mock" so the UI never misrepresents it.
"""

# Per-manufacturer realistic influence-spend profiles (speaker/consulting).
_MOCK = {
    "Novo Nordisk": {
        "by_state": [("NC", 412000, 58), ("NJ", 388000, 51), ("FL", 305000, 47),
                     ("NY", 241000, 39), ("TX", 222000, 36), ("CA", 198000, 31),
                     ("PA", 142000, 22), ("IL", 121000, 19)],
        "kols": [
            ("Robert", "Mendez", "FL", "Endocrinology", 96500, 14),
            ("Susan", "Whitfield", "NC", "Endocrinology", 88200, 12),
            ("David", "Chen", "NY", "Internal Medicine", 74800, 11),
            ("Maria", "Alvarez", "TX", "Endocrinology", 69000, 9),
            ("James", "O'Brien", "NJ", "Endocrinology, Diabetes & Metabolism", 61500, 8),
        ],
    },
    "Eli Lilly": {
        "by_state": [("IN", 351000, 49), ("TX", 318000, 44), ("CA", 286000, 41),
                     ("FL", 244000, 38), ("NC", 165000, 24), ("NY", 158000, 23),
                     ("IL", 133000, 20), ("OH", 119000, 17)],
        "kols": [
            ("Anita", "Rao", "TX", "Endocrinology", 102300, 15),
            ("Gregory", "Hsu", "CA", "Endocrinology", 91700, 13),
            ("Linda", "Foster", "IN", "Internal Medicine", 80400, 12),
            ("Marcus", "Bell", "FL", "Endocrinology, Diabetes & Metabolism", 72600, 10),
            ("Priya", "Nair", "NY", "Endocrinology", 64900, 9),
        ],
    },
}


def build_mock(drug: str, manufacturer: str, year: int) -> dict:
    prof = _MOCK.get(manufacturer, _MOCK["Novo Nordisk"])
    by_state = [{"state": s, "amount": a, "payments": n} for s, a, n in prof["by_state"]]
    top_kols = [{"name": f"{f} {l}", "state": st, "specialty": sp,
                 "amount": amt, "payments": p, "top_nature": "Speaker / Faculty Fees"}
                for f, l, st, sp, amt, p in prof["kols"]]
    total_amount = sum(s["amount"] for s in by_state)
    total_payments = sum(s["payments"] for s in by_state)
    return {
        "by_state": by_state,
        "top_kols": top_kols,
        "nature_breakdown": [
            {"nature": "Speaker / Faculty Fees", "amount": round(total_amount * 0.62), "count": round(total_payments * 0.7)},
            {"nature": "Consulting Fee", "amount": round(total_amount * 0.28), "count": round(total_payments * 0.2)},
            {"nature": "Honoraria", "amount": round(total_amount * 0.10), "count": round(total_payments * 0.1)},
        ],
        "total_amount": total_amount,
        "total_payments": total_payments,
        "matched_count": total_payments,
        "data_mode": "mock",
    }
