"""
mock_data.py
Realistic sample responses used when no Bright Data API key is configured.
Lets you build and demo the entire app with zero credits spent.
"""

# Sample of what GoodRx returns when scraped as markdown.
MOCK_GOODRX_MARKDOWN = """
# Ozempic (semaglutide) Prices, Coupons & Savings

Manufacturer: Novo Nordisk
Dosage: 2mg injection

## Pharmacy Prices
- Costco: $480/month
- Walmart: $499/month
- CVS Pharmacy: $520/month
- Walgreens: $530/month

## Savings
Coupon available: $50 off first prescription
GoodRx membership price: $25/month
"""

# Sample of what a PR Newswire search returns.
MOCK_PRNEWSWIRE_RESULTS = [
    {
        "title": "Novo Nordisk Slashes Ozempic Price by 50%, Offers Direct Access",
        "url": "https://www.prnewswire.com/news-releases/novo-nordisk-ozempic-price",
        "snippet": (
            "August 18, 2025 - Novo Nordisk today announced it will reduce the "
            "list price of Ozempic by 50%, from $999 to $499 per month, "
            "expanding direct-to-consumer access."
        ),
    }
]
