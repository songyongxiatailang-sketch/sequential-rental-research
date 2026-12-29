
import json
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

RAW_DIR = Path("data/raw")
COMPACT_DIR = Path("data/compact")


def load_latest_raw():
    files = sorted(RAW_DIR.glob("*.json"))

    if not files:
        raise FileNotFoundError("No raw JSON files found")

    path = files[-1]

    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list) or not data:
        raise ValueError("Raw data is empty or invalid")

    return path, data


def is_product_record(item):
    url = item.get("url", "")
    source = item.get("source", "")
    
    if not url:
        return False

    # そらのしたは商品ページだけを対象にする
    if "soranoshita.net" in url:
        return "/_item/" in url

    # その他の事業者は商品情報を持つレコードに限定
    return bool(
        item.get("product_name")
        or item.get("rental_prices")
        or item.get("price_candidates")
    )


def classify_product(name, original_category):
    n = str(name).casefold()

    rules = [
        ("accessory", [
            "カップホルダー", "シートウォーマー",
            "チェアカバー", "収納ケース"
        ]),
        ("power_station", [
            "ポータブル電源", "power station",
            "jackery", "ecoflow", "bluetti"
        ]),
        ("cooler", [
            "クーラーボックス", "クーラーバッグ",
            "アイスクーラー"
        ]),
        ("bbq_fire", [
            "焚火台", "焚き火台", "グリル",
            "バーベキューコンロ", "bbq"
        ]),
        ("cooking", [
            "クッカー", "バーナー", "ストーブ",
            "ジェットボイル", "ダッチオーブン",
            "キャンプオーブン"
        ]),
        ("hammock", ["ハンモック"]),
        ("sleeping_bag", [
            "寝袋", "シュラフ", "スリーピングバッグ",
            "ダウンハガー", "udd bag",
            "aurora light", "sleeping bag"
        ]),
        ("sleeping_mat", [
            "マットレス", "エアパッド",
            "キャンプパッド", "フォームパッド",
            "zライト", "zシールド",
            "サーモエアパッド", "アルパインパッド",
            "プロライト", "リッジレスト",
            "テントマット"
        ]),
        ("cot", ["コット"]),
        ("lantern", ["ランタン", "ランプ"]),
        ("cart", ["ワゴン", "キャリーカート"]),
        ("chair", ["チェア", "椅子"]),
        ("table", ["テーブル"]),
        ("sunshade", ["サンシェード", "日除け"]),
        ("tarp", ["タープ", "ウイング"]),
        ("tent", [
            "テント", "ドーム", "ティピー",
            "ランドロック", "カマボコ",
            "ヴォールト", "ピルツ", "炎幕"
        ]),
    ]

    for category, keywords in rules:
        if any(keyword in n for keyword in keywords):
            return category

    return original_category or "unclassified"


def normalize_product(item):
    source = item.get("source", "")
    original_category = item.get("category", "")
    name = item.get("product_name") or item.get("title") or ""
    url = item.get("url", "")

    prices = []

    for p in item.get("rental_prices", []):
        period = p.get("period")
        price = p.get("price_incl_tax")

        if period is None or price is None:
            continue

        prices.append({
            "period": str(period),
            "price": price,
            "verified_pair": True
        })

    if not prices:
        for p in item.get("price_candidates", []):
            prices.append({
                "period": None,
                "price": p,
                "verified_pair": False
            })

    return {
        "source": source,
        "category": classify_product(name, original_category),
        "original_category": original_category,
        "name": str(name),
        "url": url,
        "status": item.get("status", "unknown"),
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

    previous = [p for p in files if p.stem < today]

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
            prices.append(f'{p["period"]}:{p["price"]}')
        else:
            prices.append(f'?{p["price"]}')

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
        if isinstance(item, dict) and is_product_record(item)
    ]

    # URLと事業者の組み合わせで重複排除
    unique = {}

    for item in products:
        unique[product_key(item)] = item

    products = list(unique.values())

    # 収集失敗による空データの保存を防ぐ
    if not products:
        raise ValueError(
            "No products found. Snapshot was not saved."
        )

    previous = load_previous_snapshot(today)

    new_products = []
    changed_prices = []
    changed_status = []
    changed_names = []

    for item in products:
        key = product_key(item)

        if key not in previous:
            new_products.append(item)
            continue

        old = previous[key]

        if price_signature(item) != price_signature(old):
            changed_prices.append((old, item))

        if item["status"] != old.get("status"):
            changed_status.append((old, item))

        if item["name"] != old.get("name"):
            changed_names.append((old, item))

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
        "\n".join(make_compact_line(item) for item in products),
        encoding="utf-8"
    )

    changes = []

    if not previous:
        changes.append("BASELINE: 初回データ。前日比較なし。")

    for item in new_products:
        changes.append("NEW|" + make_compact_line(item))

    for old, new in changed_prices:
        changes.append(
            "PRICE_CHANGED|"
            + new["name"]
            + "|"
            + json.dumps(old["prices"], ensure_ascii=False)
            + "->"
            + json.dumps(new["prices"], ensure_ascii=False)
            + "|"
            + new["url"]
        )

    for old, new in changed_status:
        changes.append(
            f'STATUS_CHANGED|{new["name"]}|'
            f'{old["status"]}->{new["status"]}|{new["url"]}'
        )

    for old, new in changed_names:
        changes.append(
            f'NAME_CHANGED|{old["name"]}->{new["name"]}|{new["url"]}'
        )

    if previous and not (
        new_products or changed_prices
        or changed_status or changed_names
    ):
        changes.append("NO_DETECTED_CHANGES")

    changes.append(
        "NOTE|掲載終了は収集漏れと区別できないため未判定"
    )

    changes_path.write_text(
        "\n".join(changes),
        encoding="utf-8"
    )

    categories = Counter(item["category"] for item in products)

    print("Raw:", raw_path)
    print("Products:", len(products))
    print("Categories:", dict(categories))
    print("New:", len(new_products))
    print("Price changes:", len(changed_prices))
    print("Status changes:", len(changed_status))
    print("Name changes:", len(changed_names))
    print("Compact:", text_path)
    print("Changes:", changes_path)


if __name__ == "__main__":
    main()
