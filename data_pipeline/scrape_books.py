"""
Zepto Data Pipeline - Stage 1: scrape -> clean -> convert -> load into SQLite.

Source: https://books.toscrape.com (a public site built for scraping practice;
no login, no API key, no paid tier).

Run:  python scrape_books.py
Out:  zepto_books.db          (normalized 2-table SQLite database)
      outputs/books_raw.csv   (exactly what the scraper parsed, pre-cleaning)
      outputs/books_clean.csv (cleaned + converted rows that went into SQLite)
"""

from __future__ import annotations

import re
import sqlite3
import statistics
import time
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://books.toscrape.com/"
CATALOGUE_URL = BASE_URL + "catalogue/"

# Five categories (>= 3 required) so the dataset comfortably exceeds 60 books.
TARGET_CATEGORIES = ["Fiction", "Mystery", "Classics", "Travel", "Science Fiction"]

# Project-defined fixed baseline conversion rate (NOT a live market rate).
GBP_TO_INR = 105.50

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "zepto_books.db"
OUT_DIR = HERE / "outputs"
RAW_CSV = OUT_DIR / "books_raw.csv"
CLEAN_CSV = OUT_DIR / "books_clean.csv"

HEADERS = {"User-Agent": "Zepto-Capstone-Scraper/1.0 (educational scraping practice)"}

RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


# --------------------------------------------------------------------------- #
# Fetching helpers
# --------------------------------------------------------------------------- #
def get_soup(url: str, retries: int = 3, pause: float = 1.0) -> BeautifulSoup:
    """GET a page, check the HTTP status explicitly, and return parsed HTML."""
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, headers=HEADERS, timeout=20)
            if response.status_code != 200:
                raise requests.HTTPError(f"HTTP {response.status_code} for {url}")
            response.encoding = "utf-8"
            return BeautifulSoup(response.text, "html.parser")
        except Exception as exc:  # network hiccup, 5xx, timeout ...
            last_error = exc
            print(f"    [warn] attempt {attempt}/{retries} failed for {url}: {exc}")
            time.sleep(pause * attempt)
    raise RuntimeError(f"Could not fetch {url}") from last_error


def discover_categories() -> dict[str, str]:
    """Read the sidebar category list and return {category_name: absolute_url}."""
    soup = get_soup(BASE_URL)
    categories: dict[str, str] = {}
    for link in soup.select("div.side_categories ul li ul li a"):
        name = link.get_text(strip=True)
        href = link.get("href", "")
        if name and href:
            categories[name] = requests.compat.urljoin(BASE_URL, href)
    return categories


# --------------------------------------------------------------------------- #
# Parsing helpers (each returns None when the text is not what we expect)
# --------------------------------------------------------------------------- #
def parse_price(text: str | None) -> float | None:
    """'£51.77' (or mojibake 'Â£51.77') -> 51.77."""
    if not text:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", text.replace(",", ""))
    return float(match.group(1)) if match else None


def parse_rating(classes: list[str]) -> int | None:
    """Star rating is encoded as class 'star-rating Three' -> 3."""
    for token in classes:
        if token in RATING_WORDS:
            return RATING_WORDS[token]
    return None


def parse_availability(text: str | None) -> bool | None:
    """'In stock (22 available)' -> True; 'Out of stock' -> False."""
    if not text:
        return None
    lowered = text.lower()
    if "in stock" in lowered:
        return True
    if "out of stock" in lowered or "not available" in lowered:
        return False
    return None


def scrape_category(name: str, url: str) -> list[dict]:
    """Walk every paginated page of one category and collect its books."""
    records: list[dict] = []
    page_url: str | None = url
    page_no = 0
    while page_url:
        page_no += 1
        soup = get_soup(page_url)
        for card in soup.select("article.product_pod"):
            title_tag = card.select_one("h3 a")
            price_tag = card.select_one("p.price_color")
            rating_tag = card.select_one("p.star-rating")
            stock_tag = card.select_one("p.instock.availability")

            records.append(
                {
                    "title": title_tag.get("title", "").strip() if title_tag else None,
                    "price_text": price_tag.get_text(strip=True) if price_tag else None,
                    "rating_text": " ".join(rating_tag.get("class", [])) if rating_tag else None,
                    "availability_text": stock_tag.get_text(" ", strip=True) if stock_tag else None,
                    "category": name,
                }
            )

        next_link = soup.select_one("ul.pager li.next a")
        page_url = requests.compat.urljoin(page_url, next_link["href"]) if next_link else None

    print(f"    {name:<18} {len(records):>3} books over {page_no} page(s)")
    return records


# --------------------------------------------------------------------------- #
# Cleaning
# --------------------------------------------------------------------------- #
def clean_records(raw: list[dict]) -> pd.DataFrame:
    """
    Turn raw scraped strings into typed columns.

    Failure policy (also documented in README):
      * price that cannot be parsed  -> median-imputed (numeric, robust to outliers)
      * rating that cannot be parsed -> row dropped (a rating is a category, not a
        number to be averaged; imputing it would invent a data point)
      * availability unparseable     -> row dropped (same reasoning, it is binary)
      * missing/blank title          -> row dropped (it is the record's identifier)
    """
    df = pd.DataFrame(raw)
    n_raw = len(df)

    df["price_gbp"] = df["price_text"].map(parse_price)
    df["rating"] = df["rating_text"].map(
        lambda text: parse_rating(text.split()) if isinstance(text, str) else None
    )
    df["in_stock"] = df["availability_text"].map(parse_availability)
    df["title"] = df["title"].astype("string").str.strip()

    bad_price = df["price_gbp"].isna().sum()
    bad_rating = df["rating"].isna().sum()
    bad_stock = df["in_stock"].isna().sum()
    bad_title = df["title"].isna().sum() + (df["title"].fillna("") == "").sum()

    if bad_price:
        median_price = df["price_gbp"].median()
        df["price_gbp"] = df["price_gbp"].fillna(median_price)
        print(f"  [clean] {bad_price} unparseable price(s) -> median-imputed at GBP {median_price:.2f}")

    drop_mask = df["rating"].isna() | df["in_stock"].isna() | df["title"].isna() | (
        df["title"].fillna("") == ""
    )
    if drop_mask.any():
        print(f"  [clean] dropping {int(drop_mask.sum())} row(s) with unparseable rating/stock/title")
    df = df.loc[~drop_mask].copy()

    df["rating"] = df["rating"].astype(int)
    df["in_stock"] = df["in_stock"].astype(bool)
    df["price_gbp"] = df["price_gbp"].astype(float).round(2)
    df["price_inr"] = (df["price_gbp"] * GBP_TO_INR).round(2)

    df = df.drop_duplicates(subset=["title", "category"]).reset_index(drop=True)
    df = df[["title", "price_gbp", "price_inr", "rating", "in_stock", "category"]]

    print(f"  [clean] {n_raw} scraped rows -> {len(df)} clean rows "
          f"({n_raw - len(df)} dropped as duplicates/invalid)")
    print(f"  [clean] dtype check: {dict(df.dtypes.astype(str))}")
    return df


# --------------------------------------------------------------------------- #
# SQLite load (normalized: categories 1--N books)
# --------------------------------------------------------------------------- #
SCHEMA = """
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS books;
DROP TABLE IF EXISTS categories;

CREATE TABLE categories (
    category_id   INTEGER PRIMARY KEY,
    category_name TEXT NOT NULL UNIQUE
);

CREATE TABLE books (
    book_id     INTEGER PRIMARY KEY,
    title       TEXT    NOT NULL,
    price_gbp   REAL    NOT NULL CHECK (price_gbp >= 0),
    price_inr   REAL    NOT NULL CHECK (price_inr >= 0),
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    in_stock    INTEGER NOT NULL CHECK (in_stock IN (0, 1)),
    category_id INTEGER NOT NULL REFERENCES categories(category_id)
);

CREATE INDEX idx_books_category ON books(category_id);
"""


def load_database(df: pd.DataFrame, db_path: Path = DB_PATH) -> None:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.execute("PRAGMA foreign_keys = ON")

        categories = sorted(df["category"].unique())
        conn.executemany(
            "INSERT INTO categories (category_name) VALUES (?)",
            [(name,) for name in categories],
        )
        id_by_name = dict(conn.execute("SELECT category_name, category_id FROM categories"))

        conn.executemany(
            """INSERT INTO books (title, price_gbp, price_inr, rating, in_stock, category_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (
                    row.title,
                    float(row.price_gbp),
                    float(row.price_inr),
                    int(row.rating),
                    int(bool(row.in_stock)),
                    id_by_name[row.category],
                )
                for row in df.itertuples(index=False)
            ],
        )
        conn.commit()

        books = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        cats = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        print(f"  [db] wrote {books} books across {cats} categories -> {db_path.name}")
        print("  [db] integrity check:", conn.execute("PRAGMA integrity_check").fetchone()[0])
        print("  [db] foreign-key check:",
              "ok" if not conn.execute("PRAGMA foreign_key_check").fetchall() else "VIOLATIONS")
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)

    print("[1/4] discovering categories ...")
    available = discover_categories()
    missing = [c for c in TARGET_CATEGORIES if c not in available]
    if missing:
        raise SystemExit(f"Categories not found on site: {missing}")

    print("[2/4] scraping categories ...")
    raw: list[dict] = []
    for name in TARGET_CATEGORIES:
        raw.extend(scrape_category(name, available[name]))
    pd.DataFrame(raw).to_csv(RAW_CSV, index=False)
    print(f"  -> {len(raw)} raw rows saved to {RAW_CSV.relative_to(HERE)}")

    print("[3/4] cleaning + converting (1 GBP = %.2f INR) ..." % GBP_TO_INR)
    df = clean_records(raw)
    df.to_csv(CLEAN_CSV, index=False)

    print("[4/4] loading SQLite ...")
    load_database(df)

    print("\nsummary")
    print(f"  rows            : {len(df)}")
    print(f"  categories      : {df['category'].nunique()} -> {sorted(df['category'].unique())}")
    print(f"  rating mean     : {df['rating'].mean():.2f}")
    print(f"  in-stock share  : {df['in_stock'].mean():.1%}")
    print(f"  price_gbp range : GBP {df['price_gbp'].min():.2f} - GBP {df['price_gbp'].max():.2f} "
          f"(median GBP {statistics.median(df['price_gbp']):.2f})")
    print(f"  price_inr range : INR {df['price_inr'].min():,.2f} - INR {df['price_inr'].max():,.2f}")


if __name__ == "__main__":
    main()
