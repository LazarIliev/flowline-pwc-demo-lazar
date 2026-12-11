"""Download the Jaffle Shop sample CSVs and load them into a local DuckDB file.

Usage:  .venv/bin/python scripts/load_data.py

This is test data setup, not part of the converter.
"""

import urllib.request
from pathlib import Path

import duckdb

BASE_URL = "https://raw.githubusercontent.com/dbt-labs/jaffle-shop/main/seeds/jaffle-data/"
TABLES = [
    "raw_customers",
    "raw_orders",
    "raw_items",
    "raw_products",
    "raw_stores",
    "raw_supplies",
]
# DuckDB guesses column types from the data. It would read True/False as a boolean,
# but the mapping declares this column as text and compares it to strings.
TYPE_OVERRIDES = {"raw_supplies": {"perishable": "VARCHAR"}}

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CSV_DIR = DATA_DIR / "csv"
# The converter's default --database, so the generated project finds it without a flag.
DATABASE = DATA_DIR / "warehouse.duckdb"


def download(table):
    """Download one CSV, unless we already have it."""
    path = CSV_DIR / f"{table}.csv"
    if not path.exists():
        print(f"downloading {table}.csv")
        # Download under a temporary name so an interrupted run leaves no half file.
        partial = path.with_suffix(".part")
        urllib.request.urlretrieve(BASE_URL + path.name, partial)
        partial.rename(path)
    return path


def main(database=DATABASE):
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(database)) as db:
        db.execute("create schema if not exists raw")
        for table in TABLES:
            rows = db.read_csv(str(download(table)), dtype=TYPE_OVERRIDES.get(table))
            db.execute(f"create or replace table raw.{table} as select * from rows")
            count = db.execute(f"select count(*) from raw.{table}").fetchone()[0]
            print(f"raw.{table}: {count} rows")
    print(f"loaded into {database}")


if __name__ == "__main__":
    main()
