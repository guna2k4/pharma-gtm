"""
regulatory_mock.py
Fallback clinical-trial + FDA data used if the public APIs are unreachable.
"""

MOCK_TRIALS = [
    {
        "trial_id": "NCT05822830",
        "product": "Semaglutide (Ozempic)",
        "trial_phase": "Phase 3",
        "trial_status": "Active, not recruiting",
        "enrollment_count": 1200,
        "completion_date": "2026-11-30",
        "indication": "Chronic kidney disease in type 2 diabetes",
        "source_url": "https://clinicaltrials.gov/study/NCT05822830",
    },
    {
        "trial_id": "NCT06010381",
        "product": "Semaglutide (Ozempic)",
        "trial_phase": "Phase 3",
        "trial_status": "Completed",
        "enrollment_count": 800,
        "completion_date": "2026-03-15",
        "indication": "Peripheral artery disease",
        "source_url": "https://clinicaltrials.gov/study/NCT06010381",
    },
]

MOCK_FDA = {
    "approval_or_label_change": "Label expanded to include reduction of major "
                                "cardiovascular events in adults with type 2 "
                                "diabetes and established cardiovascular disease.",
    "indication_change": "New indication: cardiovascular risk reduction",
    "source_url": "https://www.accessdata.fda.gov/scripts/cder/daf/",
}
