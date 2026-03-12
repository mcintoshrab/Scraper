"""
Scraper for bestukonlinecasinosites.com - Best Online Casino page.
Extracts casino names, ratings, bonuses, features, and links.
"""

import json
import csv
import sys
import time
import requests
from bs4 import BeautifulSoup


URL = "https://bestukonlinecasinosites.com/best-online-casino/?keyword"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}


def fetch_page(url, max_retries=3):
    """Fetch the page HTML with retries and exponential backoff."""
    for attempt in range(max_retries):
        try:
            response = requests.get(url, headers=HEADERS, timeout=30)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            if attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)
                print(f"Attempt {attempt + 1} failed: {e}. Retrying in {wait}s...")
                time.sleep(wait)
            else:
                print(f"All {max_retries} attempts failed: {e}")
                raise


def parse_casinos(html):
    """Parse casino data from the page HTML."""
    soup = BeautifulSoup(html, "lxml")
    casinos = []

    # Try multiple common selectors for casino listing cards/rows
    card_selectors = [
        "div.casino-card",
        "div.casino-item",
        "div.casino-row",
        "div.casino-block",
        "div.casino-list-item",
        "div.casino",
        "article.casino",
        "div.review-card",
        "div.operator-card",
        "div.brand-card",
        "tr.casino-row",
        "li.casino-item",
        # Generic table/list patterns
        "div[class*='casino']",
        "article[class*='casino']",
        "div[class*='operator']",
        "div[class*='review']",
    ]

    cards = []
    for selector in card_selectors:
        cards = soup.select(selector)
        if cards:
            print(f"Found {len(cards)} casino entries using selector: {selector}")
            break

    if not cards:
        # Fallback: look for any structured repeating content
        print("No casino cards found with known selectors. Attempting generic extraction...")
        return parse_casinos_generic(soup)

    for card in cards:
        casino = extract_casino_data(card)
        if casino.get("name"):
            casinos.append(casino)

    return casinos


def extract_casino_data(card):
    """Extract data from a single casino card element."""
    casino = {}

    # Name
    name_el = (
        card.select_one("h2, h3, h4, .casino-name, .name, [class*='name'], [class*='title']")
    )
    if name_el:
        casino["name"] = name_el.get_text(strip=True)

    # Rating / Score
    rating_el = card.select_one(
        ".rating, .score, [class*='rating'], [class*='score'], [class*='star']"
    )
    if rating_el:
        casino["rating"] = rating_el.get_text(strip=True)

    # Bonus
    bonus_el = card.select_one(
        ".bonus, [class*='bonus'], [class*='offer'], [class*='welcome']"
    )
    if bonus_el:
        casino["bonus"] = bonus_el.get_text(strip=True)

    # Features / Pros
    features = []
    feature_els = card.select(
        ".feature, .pro, li, [class*='feature'], [class*='pro'], [class*='benefit']"
    )
    for f in feature_els[:10]:
        text = f.get_text(strip=True)
        if text and len(text) < 200:
            features.append(text)
    if features:
        casino["features"] = features

    # Links
    links = []
    for a in card.select("a[href]"):
        href = a.get("href", "")
        text = a.get_text(strip=True)
        if href and not href.startswith("#") and not href.startswith("javascript"):
            links.append({"text": text, "url": href})
    if links:
        casino["links"] = links

    return casino


def parse_casinos_generic(soup):
    """Fallback parser that tries to extract any structured casino-like data."""
    casinos = []

    # Look for tables
    tables = soup.select("table")
    for table in tables:
        rows = table.select("tr")
        for row in rows[1:]:  # Skip header
            cells = row.select("td, th")
            if len(cells) >= 2:
                casino = {
                    "name": cells[0].get_text(strip=True),
                    "details": [c.get_text(strip=True) for c in cells[1:]],
                }
                links = []
                for a in row.select("a[href]"):
                    href = a.get("href", "")
                    if href and not href.startswith("#"):
                        links.append({"text": a.get_text(strip=True), "url": href})
                if links:
                    casino["links"] = links
                if casino["name"]:
                    casinos.append(casino)

    if casinos:
        return casinos

    # Look for headings followed by content
    for heading in soup.select("h2, h3"):
        text = heading.get_text(strip=True).lower()
        if any(kw in text for kw in ["casino", "site", "bonus", "review"]):
            casino = {"name": heading.get_text(strip=True)}
            sibling = heading.find_next_sibling()
            if sibling:
                casino["description"] = sibling.get_text(strip=True)[:500]
            links = []
            parent = heading.parent
            if parent:
                for a in parent.select("a[href]"):
                    href = a.get("href", "")
                    if href and not href.startswith("#"):
                        links.append({"text": a.get_text(strip=True), "url": href})
            if links:
                casino["links"] = links
            casinos.append(casino)

    return casinos


def save_json(casinos, filename="casinos.json"):
    """Save scraped data to JSON."""
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(casinos, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(casinos)} casinos to {filename}")


def save_csv(casinos, filename="casinos.csv"):
    """Save scraped data to CSV."""
    if not casinos:
        print("No data to save to CSV.")
        return

    # Flatten for CSV
    rows = []
    for c in casinos:
        row = {
            "name": c.get("name", ""),
            "rating": c.get("rating", ""),
            "bonus": c.get("bonus", ""),
            "features": "; ".join(c.get("features", [])),
            "description": c.get("description", ""),
            "links": "; ".join(
                link.get("url", "") for link in c.get("links", [])
            ),
        }
        # Include any "details" from table-based extraction
        if "details" in c:
            row["details"] = "; ".join(c["details"])
        rows.append(row)

    fieldnames = list(rows[0].keys())
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} casinos to {filename}")


def main():
    print(f"Fetching: {URL}")
    html = fetch_page(URL)
    print(f"Fetched {len(html)} bytes")

    casinos = parse_casinos(html)
    print(f"\nExtracted {len(casinos)} casino entries\n")

    if casinos:
        # Print summary
        for i, c in enumerate(casinos, 1):
            print(f"{i}. {c.get('name', 'Unknown')}")
            if c.get("rating"):
                print(f"   Rating: {c['rating']}")
            if c.get("bonus"):
                print(f"   Bonus: {c['bonus']}")
            if c.get("features"):
                print(f"   Features: {', '.join(c['features'][:3])}")
            if c.get("description"):
                print(f"   Description: {c['description'][:100]}...")
            print()

        save_json(casinos)
        save_csv(casinos)
    else:
        print("No casino data could be extracted.")
        # Save the HTML for debugging
        with open("debug_page.html", "w", encoding="utf-8") as f:
            f.write(html)
        print("Saved raw HTML to debug_page.html for inspection.")
        sys.exit(1)


if __name__ == "__main__":
    main()
