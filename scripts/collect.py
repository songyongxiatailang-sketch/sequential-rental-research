import json
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

SOURCES = [
    {
        "name": "Rentio",
        "url": "https://www.rentio.jp/"
    },
    {
        "name": "SUUTA",
        "url": "https://suuta.jp/"
    },
    {
        "name": "Alice.style",
        "url": "https://www.alice.style/"
    }
]

results = []

for source in SOURCES:
    try:
        response = requests.get(
            source["url"],
            timeout=20,
            headers={"User-Agent": "ResearchBot/1.0"}
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""

        results.append({
            "name": source["name"],
            "url": source["url"],
            "title": title,
            "status": response.status_code,
            "collected_at": datetime.now(
                timezone.utc
            ).isoformat()
        })

    except Exception as e:
        results.append({
            "name": source["name"],
            "url": source["url"],
            "error": str(e)
        })

output = Path("data/raw")
output.mkdir(parents=True, exist_ok=True)

filename = datetime.now(timezone.utc).strftime("%Y-%m-%d")
(output / f"{filename}.json").write_text(
    json.dumps(results, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(results, ensure_ascii=False, indent=2))
