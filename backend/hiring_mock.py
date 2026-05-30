"""
hiring_mock.py
Realistic public-style job postings used when LinkedIn scraping is unavailable
(no key, blocked, or offline). Skewed toward a Northeast US sales + medical
affairs build-out so the expansion logic has a clear signal to detect.
"""

MOCK_JOBS = [
    {"company": "Novo Nordisk", "job_title": "Regional Sales Director, GLP-1 Diabetes",
     "location": "Boston, MA", "department": "Commercial / Sales",
     "posted_date": "2026-05-12",
     "job_description": "Lead the Northeast regional sales team for our GLP-1 diabetes portfolio including Ozempic. Drive territory launch and field force expansion."},
    {"company": "Novo Nordisk", "job_title": "Diabetes Sales Specialist",
     "location": "New York, NY", "department": "Commercial / Sales",
     "posted_date": "2026-05-09",
     "job_description": "Promote Ozempic to endocrinologists and primary care across the NYC metro. New territory."},
    {"company": "Novo Nordisk", "job_title": "Sales Representative, Obesity Care",
     "location": "Hartford, CT", "department": "Commercial / Sales",
     "posted_date": "2026-05-15",
     "job_description": "Field sales role supporting obesity and diabetes launch in Connecticut."},
    {"company": "Novo Nordisk", "job_title": "Medical Science Liaison, Diabetes",
     "location": "Philadelphia, PA", "department": "Medical Affairs",
     "posted_date": "2026-05-08",
     "job_description": "MSL supporting Ozempic scientific engagement with KOLs in the Northeast."},
    {"company": "Novo Nordisk", "job_title": "Medical Affairs Manager, GLP-1",
     "location": "Newark, NJ", "department": "Medical Affairs",
     "posted_date": "2026-05-11",
     "job_description": "Lead medical affairs strategy for semaglutide franchise in the East region."},
    {"company": "Novo Nordisk", "job_title": "Manufacturing Process Engineer",
     "location": "Clayton, NC", "department": "Manufacturing / Operations",
     "posted_date": "2026-05-03",
     "job_description": "Support scale-up of injectable semaglutide manufacturing capacity at the Clayton site."},
    {"company": "Novo Nordisk", "job_title": "Quality Assurance Specialist",
     "location": "Clayton, NC", "department": "Quality",
     "posted_date": "2026-04-28",
     "job_description": "QA oversight for aseptic fill-finish operations supporting GLP-1 supply."},
    {"company": "Novo Nordisk", "job_title": "Key Account Manager, Endocrinology",
     "location": "Providence, RI", "department": "Commercial / Sales",
     "posted_date": "2026-05-14",
     "job_description": "Manage strategic accounts for the diabetes portfolio across New England."},
]
