import re
import time
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
from tqdm import tqdm

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "data" / "companies.csv"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

BLOCKED_DOMAINS = {
    "linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com",
    "wikipedia.org", "youtube.com", "glassdoor.com", "indeed.com",
    "zoominfo.com", "crunchbase.com"
}

GIS_KEYWORDS = [
    "gis", "geospatial", "remote sensing", "lidar", "photogrammetry",
    "mapping", "surveying", "uav", "drone mapping", "spatial data",
    "topographic", "dtm", "dsm", "contour", "tls", "cadastre",
    "terrain model", "mobile lidar", "cartography", "orthoimage",
    "lidar classification", "map conversion", "land survey"
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GeoCompanyFinder/1.0)"}

def domain_of(url: str) -> str:
    parsed = urlparse(url if url.startswith(("http://", "https://")) else "https://" + url)
    return parsed.netloc.lower().removeprefix("www.")

def is_blocked(url: str) -> bool:
    domain = domain_of(url)
    return any(domain == blocked or domain.endswith("." + blocked)
               for blocked in BLOCKED_DOMAINS)

def find_company_website(company_name: str) -> str:
    query = f"{company_name} official website"
    try:
        with DDGS() as search:
            for item in search.text(query, max_results=10):
                url = item.get("href") or item.get("url") or ""
                if not url or is_blocked(url):
                    continue
                if not url.startswith(("http://", "https://")):
                    url = "https://" + url
                return url
    except Exception as error:
        print(f"Search failed for {company_name}: {error}")
    return "Unavailable"

def inspect_website(url: str):
    if not url or url == "Unavailable":
        return "Unknown", ""

    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        # Remove non-content elements before analyzing visible text.
        for element in soup(["script", "style", "noscript", "svg"]):
            element.decompose()

        text = soup.get_text(" ", strip=True).lower()
        found = sorted({keyword for keyword in GIS_KEYWORDS if keyword in text})

        return ("Yes" if found else "No"), ", ".join(found)
    except requests.RequestException as error:
        print(f"Website check failed for {url}: {error}")
        return "Unknown", ""

def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}\n"
            "Create data/companies.csv with a 'Company Name' column."
        )

    df = pd.read_csv(INPUT_FILE)
    if "Company Name" not in df.columns:
        raise ValueError("Input CSV must include a 'Company Name' column.")

    results = []
    seen_websites = set()

    for index, row in tqdm(df.iterrows(), total=len(df), desc="Checking companies"):
        company = str(row["Company Name"]).strip()
        if not company or company.lower() == "nan":
            continue

        print(f"\nChecking: {company}")
        website = find_company_website(company)

        # Avoid repeating the same website in output.
        normalized = domain_of(website) if website != "Unavailable" else website
        if normalized in seen_websites:
            continue
        seen_websites.add(normalized)

        gis_status, detected_keywords = inspect_website(website)
        results.append({
            "S. No": len(results) + 1,
            "Company Name": company,
            "Company Website": website,
            "GIS Service Available": gis_status,
            "GIS Keywords Detected": detected_keywords,
        })
        time.sleep(1.5)

    output_df = pd.DataFrame(results)
    csv_path = OUTPUT_DIR / "gis_company_results.csv"
    excel_path = OUTPUT_DIR / "gis_company_results.xlsx"

    output_df.to_csv(csv_path, index=False)
    output_df.to_excel(excel_path, index=False)

    print(f"\nCompleted! {len(output_df)} companies processed.")
    print(f"CSV: {csv_path}")
    print(f"Excel: {excel_path}")

if __name__ == "__main__":
    main()
