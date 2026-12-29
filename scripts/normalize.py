
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema" / "rental_market_advantage_schema_v0.1.json"
DATA_DIR = ROOT / "data" / "normalized"


def load_json(path):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"JSON構文エラー: {e.msg} "
            f"(line {e.lineno}, column {e.colno})"
        )


def main():
    if not SCHEMA_PATH.exists():
        print(f"ERROR: schemaがありません: {SCHEMA_PATH}")
        return 1

    if not DATA_DIR.exists():
        print(f"ERROR: データフォルダがありません: {DATA_DIR}")
        return 1

    try:
        schema = load_json(SCHEMA_PATH)
        Draft202012Validator.check_schema(schema)
    except Exception as e:
        print(f"ERROR: schema自体が不正です: {e}")
        return 1

    validator = Draft202012Validator(
        schema,
        format_checker=FormatChecker()
    )

    files = sorted(DATA_DIR.glob("*.json"))

    if not files:
        print("検証対象のJSONファイルがありません。")
        return 1

    total_errors = 0

    for path in files:
        print(f"\n検証: {path.name}")

        try:
            data = load_json(path)
        except ValueError as e:
            print(f"  {e}")
            total_errors += 1
            continue

        errors = sorted(
            validator.iter_errors(data),
            key=lambda e: list(map(str, e.absolute_path))
        )

        if not errors:
            print("  OK")
            continue

        for error in errors:
            location = ".".join(
                str(part) for part in error.absolute_path
            ) or "(root)"

            print(f"  ERROR [{location}] {error.message}")

        total_errors += len(errors)

    print("\n------------------------------")
    print(f"検証ファイル数: {len(files)}")
    print(f"エラー数: {total_errors}")

    if total_errors:
        print("検証結果: NG")
        return 1

    print("検証結果: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
