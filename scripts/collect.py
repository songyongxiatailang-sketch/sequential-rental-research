
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

CONFIG = Path("config/products.json")
OUTPUT = Path("data/raw")

SOURCES = [
    {
        "name": "Rentio",
        "url": "https://www.rentio.jp/t/genre/camp-outdoor"
    },
    {
        "name": "そらのした",
        "url": "https://www.soranoshita.net/camp/"
    }
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; RentalResearchBot/1.0)"
}

TIMEOUT = 20
MAX_LINKS_PER_SOURCE = 30

PRICE_PATTERN = re.compile(
    r"(?:¥|￥)\s?[\d,]+|[\d,]+\s?円"
)

PERIOD_PATTERN = re.compile(
    r"\d+\s?泊\s?\d+\s?日|\d+\s?日間|\d+\s?週間"
)


def load_config():
    with CONFIG.open(encoding="utf-8") as f:
        return json.load(f)


def fetch(session, url):
    response = session.get(
        url,
        headers=HEADERS,
        timeout=TIMEOUT
    )
    response.raise_for_status()
    return response.text


def extract_page(session, source, category, keywords, url):
    try:
        html = fetch(session, url)
        soup = BeautifulSoup(html, "html.parser")

        title = (
            soup.title.get_text(strip=True)
            if soup.title else ""
        )

        text = soup.get_text(" ", strip=True)

        matched = [
            word for word in keywords
            if word.lower() in text.lower()
        ]

        prices = list(dict.fromkeys(
            PRICE_PATTERN.findall(text)
        ))

        periods = list(dict.fromkeys(
            PERIOD_PATTERN.findall(text)
        ))

        return {
            "source": source,
            "category": category,
            "title": title,
            "url": url,
            "matched_keywords": matched,
            "price_candidates": prices[:20],
            "period_candidates": periods[:20],
            "status": "success"
        }

    except Exception as e:
        return {
            "source": source,
            "category": category,
            "url": url,
            "status": "error",
            "error": str(e)
        }


def collect_source(session, source, categories):
    results = []

    try:
        html = fetch(session, source["url"])
        soup = BeautifulSoup(html, "html.parser")

        links = []

        for a in soup.find_all("a", href=True):
            href = urljoin(source["url"], a["href"])

            if urlparse(href).netloc != urlparse(source["url"]).netloc:
                continue

            label = a.get_text(" ", strip=True)

            if a.find("img", alt=True):
                label += " " + a.find("img")["alt"]

            label += " " + href

            for category in categories:
                matched = [
                    word for word in category["keywords"]
                    if word.lower() in label.lower()
                ]

                if matched:
                    links.append({
                        "category": category["category"],
                        "keywords": matched,
                        "url": href
                    })

        # 同じURLの重複を除外
        unique = {}
        for item in links:
            key = (item["category"], item["url"])
            unique[key] = item

        for item in list(unique.values())[:MAX_LINKS_PER_SOURCE]:
            result = extract_page(
                session,
                source["name"],
                item["category"],
                item["keywords"],
                item["url"]
            )
            results.append(result)
            time.sleep(1)

        return results

    except Exception as e:
        return [{
            "source": source["name"],
            "url": source["url"],
            "status": "error",
            "error": str(e)
        }]


def main():
    categories = load_config()
    session = requests.Session()

    results = []

    for source in SOURCES:
        print("Collecting:", source["name"])

        results.extend(
            collect_source(session, source, categories)
        )

        time.sleep(2)

    OUTPUT.mkdir(parents=True, exist_ok=True)

    filename = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d"
    )

    output_file = OUTPUT / f"{filename}.json"

    output_file.write_text(
        json.dumps(
            results,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("Saved:", output_file)
    print("Records:", len(results))


if __name__ == "__main__":
    main()
