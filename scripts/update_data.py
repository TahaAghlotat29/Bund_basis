"""Refresh every dataset: ECB download, database rebuild, past-expiry history.

    uv run python -m scripts.update_data            # rebuild from the raw files
    uv run python -m scripts.update_data --ecb      # download €STR, DFR and German GC first
"""
import argparse

from basis.data.ecb import SERIES, download
from basis.database import DB_PATH, build
from basis.history import HISTORY, build_history


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ecb", action="store_true", help="download €STR, DFR and German GC repo first")
    args = parser.parse_args()

    if args.ecb:
        for name in SERIES:
            print(f"{name} saved to {download(name)}")

    for table, n in build().items():
        print(f"  {table:<13}{n:>7} rows")
    print(f"Database written to {DB_PATH}")

    h = build_history()
    exp = h.drop_duplicates(["product", "year", "month"])
    print(f"History: {exp['valid'].sum()} / {len(exp)} expiries pass the futures quality check -> {HISTORY}")


if __name__ == "__main__":
    main()
