"""Run with --check for download and validation only. Use --load to replace STAGE data."""
import argparse
import csv
import os
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

DATASET = "dillonmyrick/bike-store-sample-database"
# Source columns, key width, minimum rows from the verified initial download.
SPECS = {
    "brands": ("brand_id brand_name", 1, 9),
    "categories": ("category_id category_name", 1, 7),
    "products": ("product_id product_name brand_id category_id model_year list_price", 1, 321),
    "stocks": ("store_id product_id quantity", 2, 939),
}


def parse(column, value):
    if value is None or not value.strip():
        raise ValueError(f"Missing {column}")
    if column.endswith("_name"):
        limit = 512 if column == "product_name" else 255
        if len(value.encode("utf-16-le")) > 2 * limit:
            raise ValueError(f"Overlength {column}")
        return value
    if column == "list_price":
        price = Decimal(value)
        if not price.is_finite() or not 0 <= price < 10**15 or price.as_tuple().exponent < -4:
            raise ValueError("Invalid price")
        return price
    return int(value)


def read_snapshot(folder):
    data = {}
    for name, (fields, width, minimum) in SPECS.items():
        files = list(folder.rglob(name + ".csv"))
        if len(files) != 1:
            raise ValueError(f"Expected one {name}.csv")
        rows = {}
        with files[0].open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = fields.split()
            if sorted(reader.fieldnames or []) != sorted(columns):
                raise ValueError(f"Unexpected {name} headers: {reader.fieldnames}")
            for record in reader:
                try:
                    if None in record:
                        raise ValueError("Extra fields")
                    row = tuple(parse(c, record[c]) for c in columns)
                    key = row[:width]
                    if key in rows:
                        raise ValueError(f"Duplicate key {key}")
                    rows[key] = row
                except (ValueError, ArithmeticError) as exc:
                    raise ValueError(f"{name}.csv line {reader.line_num}: {exc}") from exc
        if len(rows) < minimum:
            raise ValueError(f"{name}: {len(rows)} rows below baseline {minimum}. Review source.")
        data[name] = rows
    for pid, _, brand, category, *_ in data["products"].values():
        if (brand,) not in data["brands"] or (category,) not in data["categories"]:
            raise ValueError(f"Missing brand or category for product {pid}")
    for _, pid in data["stocks"]:
        if (pid,) not in data["products"]:
            raise ValueError(f"Unknown stock product {pid}")
    return data


def replace_snapshot(conn, data):
    try:
        cur = conn.cursor()
        if cur.execute("SELECT DB_NAME()").fetchone()[0].upper() != "STAGE":
            raise RuntimeError("Expected STAGE database")
        for name, (fields, _, _) in SPECS.items():
            table = "WH_ETL.KAGGLE_" + name.upper()
            cols = fields.split()
            marks = ", ".join("?" for _ in cols)
            cur.execute(f"TRUNCATE TABLE {table}")
            cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks})",
                            list(data[name].values()))
            if cur.execute(f"SELECT COUNT_BIG(*) FROM {table}").fetchone()[0] != len(data[name]):
                raise RuntimeError(f"Count mismatch in {table}")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--load", action="store_true")
    args = parser.parse_args()
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    with TemporaryDirectory() as tmp:
        api.dataset_download_files(DATASET, path=tmp, unzip=True)
        data = read_snapshot(Path(tmp))
    for name, rows in data.items():
        print(f"{name}: {len(rows)} validated")
    print("Product names over 60 characters:",
          sum(len(row[1]) > 60 for row in data["products"].values()))
    if args.check:
        return
    import pyodbc
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    connection = os.getenv("KAGGLE_STAGE_ODBC")
    if not connection:
        parser.error("Set KAGGLE_STAGE_ODBC in the repository root .env file.")
    conn = pyodbc.connect(connection, autocommit=False, timeout=15)
    try:
        replace_snapshot(conn, data)
    finally:
        conn.close()
    print("Committed all four STAGE tables.")


if __name__ == "__main__":
    main()
