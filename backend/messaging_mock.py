"""
messaging_mock.py
Realistic sample page text for Phase 2, used when scraping returns nothing
(no key, JS-only page, or network failure). Keeps the demo always-on.
"""

MOCK_PAGES = {
    # --- NovoCare savings offer page ---
    "https://www.novocare.com/diabetes/products/ozempic/savings-offer.html": """
Ozempic Savings Offer

Save on your Ozempic prescription.
Eligible commercially insured patients may pay as little as $25 for a 1-, 2-,
or 3-month supply of Ozempic. Maximum savings of $150 per 1-month supply.
Offer not valid for patients enrolled in Medicare, Medicaid, or other
government programs.

Sign up for the Ozempic Savings Card to start saving today.
""",
    # --- NovoCare pharmacy / access page ---
    "https://www.novocare.com/pharmacy.html": """
NovoCare Pharmacy

Get your Novo Nordisk medication delivered directly to your door.
NovoCare Pharmacy offers home delivery, dedicated patient support, and help
navigating insurance coverage so you can stay on your treatment.
""",
    # --- NovoCare explaining list price ---
    "https://www.novocare.com/diabetes/products/ozempic/explaining-list-price.html": """
Explaining the List Price of Ozempic

The list price of Ozempic is $968.52 per package before insurance and rebates.
Most patients with commercial insurance pay far less. Novo Nordisk provides
patient assistance and savings programs to help eligible people afford their
medicine.

Important Safety Information: Ozempic may cause serious side effects, including
possible thyroid tumors, including cancer. Do not use Ozempic if you or any of
your family have ever had medullary thyroid carcinoma (MTC). Tell your
healthcare provider about all your medical conditions.
""",
    # --- Novo Nordisk latest news ---
    "https://www.novonordisk.com/news-and-media/latest-news.html": """
Latest News - Novo Nordisk

Novo Nordisk announces significant reduction in U.S. list prices for Ozempic,
Wegovy and Rybelsus, lowering the monthly list price to $675, effective
January 1, 2027. The company says the move expands affordable access for
self-paying patients.

Published: February 24, 2026
""",
    "https://www.novonordisk.com/news-and-media/news-and-ir-materials.html": """
News and IR Materials - Novo Nordisk

Investor materials, quarterly reports and press releases covering Novo Nordisk's
diabetes and obesity portfolio, including Ozempic and Wegovy.
""",
    "https://www.novonordisk-us.com/media/news-archive.html": """
News Archive - Novo Nordisk US

Archive of U.S. press releases including pricing announcements, regulatory
updates, and new indications for the GLP-1 portfolio.
""",
}
