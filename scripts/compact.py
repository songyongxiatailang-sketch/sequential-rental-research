
import json
import re
from pathlib import Path
from datetime import datetime, timezone

RAW_DIR = Path("data/raw")
COMPACT_DIR = Path("data/compact")


def load_latest_raw():
    files = sorted(RAW_DIR.glob("*.json"))

    if not files:
        raise FileNotFoundError("No raw JSON files found")

    path = files[-1]

    with path.open(encoding="utf-8") as f:
        return path, json.load(f)


def normalize_product(item):
    source = item.get("source", "")
    category = item.get("category", "")
    name = item.get("product_name", item.get("title", ""))
    url = item.get("url", "")
    status = item.get("status", "unknown")

    prices = []

    # 新形式：期間と価格が対応している
    for p in item.get("rental_prices", []):
        prices.append({
            "period": p.get("period"),
            "price": p.get("price_incl_tax"),
            "verified_pair": True
        })

    # 旧形式：価格候補のみ
    if not prices and item.get("price_candidates"):
        for p in item["price_candidates"]:
            prices.append({
                "period": None,
                "price": p,
                "verified_pair": False
            })

    return {
        "source": source,
        "category": category,
        "name": name,
        "url": url,
        "status": status,
        "prices": prices
    }


def product_key(item):
    return item["source"] + "|" + item["url"]


def price_signature(item):
    return json.dumps(
        item["prices"],
        ensure_ascii=False,
        sort_keys=True
    )


def load_previous_snapshot(today):
    files = sorted(COMPACT_DIR.glob("*.json"))

    previous = [
        p for p in files
        if p.stem < today
    ]

    if not previous:
        return {}

    with previous[-1].open(encoding="utf-8") as f:
        data = json.load(f)

    return {
        product_key(item): item
        for item in data
    }


def make_compact_line(item):
    name = item["name"].replace("|", "/")
    prices = []

    for p in item["prices"]:
        if p["verified_pair"]:
            prices.append(
                f'{p["period"]}:{p["price"]}'
            )
        else:
            prices.append(
                f'?{p["price"]}'
            )

    price_text = ",".join(prices) if prices else "価格不明"

    return (
        f'{item["source"]}|'
        f'{item["category"]}|'
        f'{name}|'
        f'{price_text}|'
        f'{item["url"]}'
    )


def main():
    raw_path, raw_data = load_latest_raw()

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    COMPACT_DIR.mkdir(parents=True, exist_ok=True)

    products = [
        normalize_product(item)
        for item in raw_data
        if isinstance(item, dict)
        and item.get("url")
    ]

    # URLと事業者の組み合わせで重複排除
    unique = {}

    for item in products:
        unique[product_key(item)] = item

    products = list(unique.values())

    previous = load_previous_snapshot(today)

    new_products = []
    changed_prices = []

    for item in products:
        key = product_key(item)

        if key not in previous:
            new_products.append(item)
            continue

        if price_signature(item) != price_signature(previous[key]):
            changed_prices.append({
                "name": item["name"],
                "url": item["url"],
                "before": previous[key]["prices"],
                "after": item["prices"]
            })

    # 保存
    json_path = COMPACT_DIR / f"{today}.json"
    text_path = COMPACT_DIR / f"{today}.txt"
    changes_path = COMPACT_DIR / f"{today}_changes.txt"

    json_path.write_text(
        json.dumps(
            products,
            ensure_ascii=False,
            separators=(",", ":")
        ),
        encoding="utf-8"
    )

    text_path.write_text(
        "\n".join(
            make_compact_line(item)
            for item in products
        ),
        encoding="utf-8"
    )

    changes = []

    if not previous:
        changes.append("BASELINE: 初回データ。前日比較なし。")

    for item in new_products:
        changes.append(
            "NEW|" + make_compact_line(item)
        )

    for item in changed_prices:
        changes.append(
            "PRICE_CHANGED|"
            + item["name"]
            + "|"
            + json.dumps(item["before"], ensure_ascii=False)
            + "->"
            + json.dumps(item["after"], ensure_ascii=False)
            + "|"
            + item["url"]
        )

    if previous and not new_products and not changed_prices:
        changes.append("NO_NEW_OR_PRICE_CHANGES")

    # 取得対象の不完全さを考慮し、掲載終了は判定しない
    changes.append(
        "NOTE|掲載終了は収集漏れと区別できないため未判定"
    )

    changes_path.write_text(
        "\n".join(changes),
        encoding="utf-8"
    )

    print("Raw:", raw_path)
    print("Products:", len(products))
    print("New:", len(new_products))
    print("Price changes:", len(changed_prices))
    print("Compact:", text_path)
    print("Changes:", changes_path)


if __name__ == "__main__":
    main()
