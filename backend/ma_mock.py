"""
ma_mock.py
Realistic mock data for the Market Access engine, used for sources that aren't
live yet (formulary PDFs, procurement bid notices). Clearly labeled as mock in
the output so enterprise users know which facts are validated vs simulated.
"""

# Mock formulary record (what a parsed payer formulary PDF would yield).
MOCK_FORMULARY = {
    "payer": "UnitedHealthcare Commercial",
    "plan_name": "UHC Choice Plus 2026",
    "tier": "Tier 3 (Non-preferred brand)",
    "restrictions": ["Prior Authorization", "Step Therapy"],
    "effective_date": "2026-01-01",
    "document_title": "2026 Prescription Drug List",
    "page_number": 42,
    "source_url": "https://www.uhc.com/content/dam/uhcdotcom/2026-pdl.pdf",
    "data_mode": "mock",
}

# Mock procurement / RFP signal (what SERP discovery would surface).
MOCK_PROCUREMENT = {
    "signal_found": True,
    "source_title": "State of Ohio Medicaid — GLP-1 Single Preferred Agent RFP (2026)",
    "source_url": "https://procurement.ohio.gov/glp1-rfp-2026",
    "data_mode": "mock",
}
