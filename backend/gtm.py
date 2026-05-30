"""
gtm.py
Combine PART 1 (hiring) + PART 2 (regulatory) into ONE GTM intelligence brief
matching the required output schema.
"""

import hiring as hiring_mod
import llm
import regulatory as reg_mod


def build_gtm_brief(competitor: str = "Novo Nordisk",
                    product: str = "Ozempic",
                    time_window: str = "Last 30 Days") -> dict:
    hiring = hiring_mod.build_hiring_signals(competitor, product)
    regulatory = reg_mod.build_regulatory_signals(competitor, product)

    analysis = llm.gtm_analysis(hiring, regulatory, competitor)
    _hsig = hiring.get("signals", {})

    source_urls = []
    for u in (regulatory.get("source_url"), regulatory.get("fda_source_url")):
        if u and u not in source_urls:
            source_urls.append(u)
    for u in hiring.get("source_urls", []):
        if u and u not in source_urls:
            source_urls.append(u)

    return {
        "competitor": competitor,
        "product": product,
        "time_window": time_window,
        "hiring_signals": {
            "sales_roles_opened": _hsig.get("sales_hiring", 0),
            "medical_affairs_roles_opened": _hsig.get("medical_affairs_hiring", 0),
            "market_access_roles_opened": _hsig.get("market_access_hiring", 0),
            "manufacturing_roles_opened": _hsig.get("manufacturing_hiring", 0),
            "geographic_cluster": _hsig.get("geographic_cluster", ""),
            "strategic_interpretation": (analysis.get("hiring_interpretation")
                                         or _hsig.get("strategic_interpretation", "")),
            "confidence": analysis.get("hiring_confidence", hiring.get("confidence", 0)),
            # extra detail for the UI (not part of the core schema)
            "expansion_signal_score": hiring.get("expansion_signal_score", 0),
            "total_roles": hiring.get("total_roles", 0),
            "roles": hiring.get("raw_jobs", []),
            "data_mode": hiring.get("data_mode", "mock"),
        },
        "regulatory_signals": {
            "trial_id": regulatory.get("trial_id", ""),
            "trial_phase": regulatory.get("trial_phase", ""),
            "trial_status": regulatory.get("trial_status", ""),
            "enrollment_count": regulatory.get("enrollment_count"),
            "completion_date": regulatory.get("completion_date", ""),
            "approval_or_label_change": regulatory.get("approval_or_label_change", ""),
            "indication_change": regulatory.get("indication_change", ""),
            "strategic_interpretation": analysis.get("regulatory_interpretation", ""),
            "confidence": analysis.get("regulatory_confidence", 0),
            # extra detail for the UI
            "regulatory_impact_score": regulatory.get("regulatory_impact_score", 0),
            "trials": regulatory.get("trials", []),
            "patent_exclusivity": regulatory.get("patent_exclusivity", {}),
            "change_detection": regulatory.get("change_detection", {}),
            "data_mode": regulatory.get("data_mode", "mock"),
        },
        "combined_threat_score": analysis.get("combined_threat_score", 0),
        "executive_summary": analysis.get("executive_summary", ""),
        "scored_by": analysis.get("scored_by", "rule_based"),
        "source_urls": source_urls,
    }
