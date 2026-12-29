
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

BASE_URL = "https://www.soranoshita.net"
CATEGORY_URL = BASE_URL + "/camp/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; RentalResearchBot/1.0)"
}

TIMEOUT = 20
MAX_CATEGORY_PAGES = 30
MAX_PRODUCTS = 200

# そらのしたのカテゴリー名と自社カテゴリーの対応
SITE_ALIASES = {
    "tent": ["キャンプテント", "ツーリングテント", "山岳テント"],
    "tarp": ["タープ"],
    "table": ["テーブル"],
    "chair": ["キャンプチェア", "チェア", "椅子"],
    "cooler": ["クーラーボックス"],
    "lantern": ["ランタン", "ライト"],
    "cart": ["キャリーカート"],
    "sleeping_mat": ["寝袋マット", "テントマット", "マット"],
    "cot": ["コット"],
    "sleeping_bag": ["寝袋", "シュラフ"],
    "power_station": ["ポータブル電源"],
    "cooking": ["ダッチオーブン", "クッカー", "バーナー"],
    "bbq_fire": ["焚火台", "焚き火台"],
    "hammock": ["ハンモック"],
    "sunshade": ["サンシェード"],
    "heating": ["ヒーター"]
}

PERIOD_RE = re.compile(r"^\d+泊\d+日$")
PRICE_RE = re.compile(r"^[\d,]+$")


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


def normalize_url(url):
    parsed = urlparse(url)
    return parsed.scheme + "://" + parsed.netloc + parsed.path


def discover_categories(session):
    html = fetch(session, CATEGORY_URL)
    soup = BeautifulSoup(html, "html.parser")

    found = {}

    for a in soup.find_all("a", href=True):
        url = urljoin(CATEGORY_URL, a["href"])
        label = a.get_text(" ", strip=True)

        if "/camp/rental-list/" not in url:
            continue

        if urlparse(url).netloc != urlparse(BASE_URL).netloc:
            continue

        for category, aliases in SITE_ALIASES.items():
            if any(alias in label for alias in aliases):
                found.setdefault(category, set()).add(
                    normalize_url(url)
                )

    return found


def discover_products(session, category, category_urls):
    products = {}

    for category_url in category_urls:
        try:
            html = fetch(session, category_url)
            soup = BeautifulSoup(html, "html.parser")

            for a in soup.select('a[href*="/_item/"]'):
                url = normalize_url(
                    urljoin(category_url, a["href"])
                )

                if urlparse(url).netloc != urlparse(BASE_URL).netloc:
                    continue

                products[url] = {
                    "category": category,
                    "url": url
                }

            time.sleep(1.5)

        except Exception as e:
            print("Category error:", category_url, str(e))

    return list(products.values())


def extract_prices(soup):
    lines = soup.get_text("\n", strip=True).splitlines()
    lines = [line.strip() for line in lines if line.strip()]

    prices = []

    for i, line in enumerate(lines):
        period = line.replace(" ", "")

        if not PERIOD_RE.fullmatch(period):
            continue

        price = None

        # 期間表示の直後にある税込価格を探す
        for candidate in lines[i + 1:i + 5]:
            if PRICE_RE.fullmatch(candidate):
                price = int(candidate.replace(",", ""))
                break

            # 次の期間に達したら探索終了
            if PERIOD_RE.fullmatch(candidate.replace(" ", "")):
                break

        if price is not None:
            prices.append({
                "period": period,
                "price_incl_tax": price
            })

    return prices


def extract_product(session, item):
    try:
        html = fetch(session, item["url"])
        soup = BeautifulSoup(html, "html.parser")

        title_tag = soup.find("h1")
        title = (
            title_tag.get_text(" ", strip=True)
            if title_tag else ""
        )

        prices = extract_prices(soup)

        return {
            "source": "そらのした",
            "category": item["category"],
            "product_name": title,
            "url": item["url"],
            "rental_prices": prices,
            "status": "success" if title else "needs_verification"
        }

    except Exception as e:
        return {
            "source": "そらのした",
            "category": item["category"],
            "url": item["url"],
            "status": "error",
            "error": str(e)
        }


def main():
    categories = load_config()
    session = requests.Session()

    print("Discovering category pages...")
    category_pages = discover_categories(session)

    results = []
    seen_urls = set()

    for config in categories:
        category = config["category"]
        urls = category_pages.get(category, set())

        print(
            "Category:", category,
            "Pages:", len(urls)
        )

        products = discover_products(
            session,
            category,
            sorted(urls)[:MAX_CATEGORY_PAGES]
        )

        for item in products:
            if item["url"] in seen_urls:
                continue

            seen_urls.add(item["url"])

            if len(seen_urls) > MAX_PRODUCTS:
                break

            print("Product:", item["url"])

            results.append(
                extract_product(session, item)
            )

            time.sleep(1.5)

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
    print("Products:", len(results))
    print(
        "With prices:",
        sum(bool(x.get("rental_prices")) for x in results)
    )


if __name__ == "__main__":
    main()
