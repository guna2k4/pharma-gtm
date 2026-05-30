"""
messaging_sources.py
Per-drug official messaging source map. Each drug resolves to ITS OWN brand
pages (savings / safety / product) + manufacturer. Messaging never reuses one
brand's URLs for another drug. Candidate URLs are tried in order; the scraper
brand-validates each page (the drug name must appear) before using it, so a
wrong-brand page can never populate a card — it's marked pending instead.
"""

# Each drug: manufacturer + ordered candidate URLs per source type.
SOURCES = {
    "ozempic": {
        "manufacturer": "Novo Nordisk",
        "savings": ["https://www.novocare.com/diabetes/products/ozempic/savings-offer.html"],
        "safety": ["https://www.novocare.com/diabetes/products/ozempic/explaining-list-price.html"],
        "product": ["https://www.ozempic.com/", "https://www.ozempic.com/why-ozempic.html"],
    },
    "wegovy": {
        "manufacturer": "Novo Nordisk",
        "savings": ["https://www.novocare.com/obesity/products/wegovy/savings-offer.html",
                    "https://www.wegovy.com/coverage-and-savings/save-on-wegovy.html"],
        "safety": ["https://www.wegovy.com/taking-wegovy/side-effects.html"],
        "product": ["https://www.wegovy.com/"],
    },
    "rybelsus": {
        "manufacturer": "Novo Nordisk",
        "savings": ["https://www.novocare.com/diabetes/products/rybelsus/savings-offer.html"],
        "safety": ["https://www.rybelsus.com/about/side-effects.html"],
        "product": ["https://www.rybelsus.com/"],
    },
    "mounjaro": {
        "manufacturer": "Eli Lilly",
        "savings": ["https://www.mounjaro.com/savings-resources",
                    "https://mounjaro.lilly.com/savings"],
        "safety": ["https://www.mounjaro.com/safety-side-effects"],
        "product": ["https://www.mounjaro.com/"],
    },
    "zepbound": {
        "manufacturer": "Eli Lilly",
        "savings": ["https://www.zepbound.lilly.com/coverage-savings",
                    "https://www.zepbound.lilly.com/savings"],
        "safety": ["https://www.zepbound.lilly.com/safety-side-effects"],
        "product": ["https://www.zepbound.lilly.com/"],
    },
    "trulicity": {
        "manufacturer": "Eli Lilly",
        "savings": ["https://www.trulicity.com/savings-support",
                    "https://www.trulicity.com/save-and-support"],
        "safety": ["https://www.trulicity.com/safety-side-effects"],
        "product": ["https://www.trulicity.com/"],
    },
    "victoza": {
        "manufacturer": "Novo Nordisk",
        "savings": ["https://www.novocare.com/diabetes/products/victoza/savings-card.html"],
        "safety": ["https://www.victoza.com/about-victoza/side-effects.html"],
        "product": ["https://www.victoza.com/"],
    },
}


def get_sources(drug: str) -> dict | None:
    return SOURCES.get((drug or "").strip().lower())
