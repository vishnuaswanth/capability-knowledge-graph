"""
Generates synthetic project records shaped exactly like real ones will be,
so the pipeline you build now needs zero redesign when real data arrives.

Design principle: synthetic data should match the SCHEMA of real data,
not just look plausible. Swap this module for a real extraction pipeline
later (see extract_from_transcript.py) without touching anything downstream.
"""

import json
import random

random.seed(42)

TOOLS_BY_CAP = {
    "web-scraping-browser": ["Playwright", "Selenium", "Puppeteer"],
    "web-scraping-api": ["Python requests", "Airflow", "Postman/Newman"],
    "desktop-automation": ["AutoIt", "Selenium", "SikuliX"],
    "auth-handling": ["OAuth2 client", "Session cookie manager"],
    "dashboarding-realtime": ["Power BI", "Grafana", "Superset"],
    "dashboarding-static": ["Tableau", "Excel + Power Query", "Looker"],
    "workflow-automation": ["UiPath", "Camunda", "Power Automate"],
    "ocr-extraction": ["Azure OCR", "Tesseract", "AWS Textract"],
    "conversational-ai": ["Claude API", "RAG pipeline", "LangChain"],
    "etl-pipeline": ["Airflow", "dbt", "Fivetran"],
    "ml-prediction": ["scikit-learn", "XGBoost", "PyTorch"],
    "integration-middleware": ["MuleSoft", "Zapier", "custom REST bridge"],
}

DOMAINS = ["vendor portal", "internal ERP", "customer support queue", "finance ledger",
           "inventory system", "HR onboarding flow", "sales CRM", "logistics tracker",
           "marketing analytics tool", "compliance filing system"]

TEAMS = ["Data Automation", "BI & Analytics", "RPA & Process", "AI Applications",
         "Platform Engineering", "Data Science"]

PEOPLE_POOL = [
    ("Priya Nair", "Data Automation"), ("Arjun Mehta", "Data Automation"),
    ("Kavya Rao", "BI & Analytics"), ("Rohit Sen", "RPA & Process"),
    ("Meera Iyer", "AI Applications"), ("Dev Kapoor", "Platform Engineering"),
    ("Ananya Bose", "Data Science"), ("Sanjay Iyer", "RPA & Process"),
    ("Neha Kulkarni", "BI & Analytics"), ("Farhan Ali", "Data Automation"),
]

OUTCOME_TEMPLATES = [
    "Cut manual effort from {big}hrs/month to under {small}",
    "Automated {n} recurring checks that were previously done by hand",
    "Reduced turnaround time from {big} days to {small} hours",
    "Digitized {n} paper-based records",
    "Gave {n} stakeholders live visibility into a process that was previously opaque",
]


def _outcome():
    t = random.choice(OUTCOME_TEMPLATES)
    return t.format(big=random.choice([20, 30, 40, 5]), small=random.choice([1, 2, 6]), n=random.choice([50, 200, 1000, 12000, 40]))


def generate_synthetic_projects(n, capability_ids=None):
    """
    Returns a list of project dicts shaped like real extracted projects would be:
    {id, name, caps[], tools[], poc{name, team}, outcome, year, source_type}

    capability_ids: restrict generation to a subset (useful for testing specific
    matching scenarios); defaults to the full taxonomy.
    """
    if capability_ids is None:
        capability_ids = list(TOOLS_BY_CAP.keys())

    projects = []
    for i in range(n):
        # 1-2 capabilities per project, like real projects usually demonstrate a primary
        # capability plus sometimes a secondary one (e.g. scraping + auth handling)
        k = 1 if random.random() < 0.6 else 2
        caps = random.sample(capability_ids, min(k, len(capability_ids)))
        tools = []
        for c in caps:
            tools.append(random.choice(TOOLS_BY_CAP[c]))
        person, team = random.choice(PEOPLE_POOL)
        domain = random.choice(DOMAINS)
        projects.append({
            "id": f"p{i+1}",
            "name": f"{domain.title()} — {random.choice(['Automation', 'Extractor', 'Sync', 'Dashboard', 'Bot', 'Pipeline'])}",
            "caps": caps,
            "tools": tools,
            "poc": {"name": person, "team": team},
            "outcome": _outcome(),
            "year": random.choice([2023, 2024, 2025, 2026]),
            "source_type": "synthetic",  # flip to "transcript" / "manual" once real ingestion runs
        })
    return projects


if __name__ == "__main__":
    projects = generate_synthetic_projects(20)
    print(json.dumps(projects[:3], indent=2))
    print(f"... generated {len(projects)} synthetic projects total")
