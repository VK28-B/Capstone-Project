"""
Zepto Data Pipeline - Stage 2: query the SQLite warehouse with SQL and pandas.

Run (after scrape_books.py):  python run_queries.py
Out: outputs/sql_query_results.md          - every query + its printed output
     outputs/pandas_readsql_and_merge.md   - pd.read_sql vs pd.merge comparison
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "zepto_books.db"
OUT_DIR = HERE / "outputs"

# --------------------------------------------------------------------------- #
# The seven queries. Together they cover SELECT/WHERE, ORDER BY, LIMIT,
# DISTINCT, IN, BETWEEN, GROUP BY/HAVING, and a two-table JOIN.
# --------------------------------------------------------------------------- #
QUERIES: list[dict[str, str]] = [
    {
        "id": "Q1",
        "covers": "SELECT + WHERE + ORDER BY + LIMIT",
        "title": "Ten most expensive in-stock books rated 4 stars or higher",
        "sql": """
SELECT title, price_gbp, price_inr, rating
FROM books
WHERE rating >= 4 AND in_stock = 1
ORDER BY price_gbp DESC
LIMIT 10;
""",
    },
    {
        "id": "Q2",
        "covers": "DISTINCT",
        "title": "Distinct categories that contain at least one book under GBP 20",
        "sql": """
SELECT DISTINCT c.category_name
FROM categories c
JOIN books b ON b.category_id = c.category_id
WHERE b.price_gbp < 20.0
ORDER BY c.category_name;
""",
    },
    {
        "id": "Q3",
        "covers": "BETWEEN",
        "title": "Books priced between GBP 20 and GBP 25 (inclusive)",
        "sql": """
SELECT title, price_gbp, price_inr
FROM books
WHERE price_gbp BETWEEN 20.0 AND 25.0
ORDER BY price_gbp DESC, title
LIMIT 15;
""",
    },
    {
        "id": "Q4",
        "covers": "IN (with a list of literals)",
        "title": "Five-star books in the Fiction, Mystery or Classics categories",
        "sql": """
SELECT c.category_name, b.title, b.price_gbp, b.rating
FROM books b
JOIN categories c ON c.category_id = b.category_id
WHERE b.rating = 5
  AND c.category_name IN ('Fiction', 'Mystery', 'Classics')
ORDER BY c.category_name, b.price_gbp DESC
LIMIT 20;
""",
    },
    {
        "id": "Q5",
        "covers": "JOIN + GROUP BY + HAVING + aggregates",
        "title": "Per-category catalogue profile (categories with 10+ books)",
        "sql": """
SELECT c.category_name,
       COUNT(*)                        AS n_books,
       ROUND(AVG(b.price_gbp), 2)      AS avg_price_gbp,
       ROUND(AVG(b.price_inr), 2)      AS avg_price_inr,
       ROUND(AVG(b.rating), 2)         AS avg_rating,
       ROUND(100.0 * AVG(b.in_stock), 1) AS pct_in_stock
FROM books b
JOIN categories c ON c.category_id = b.category_id
GROUP BY c.category_id, c.category_name
HAVING COUNT(*) >= 10
ORDER BY avg_price_gbp DESC;
""",
    },
    {
        "id": "Q6",
        "covers": "JOIN + window function (ROW_NUMBER) - the join reproduced with pd.merge",
        "title": "Top 3 highest-rated (then most expensive) books per category",
        "sql": """
SELECT category_name, title, rating, price_gbp, price_inr
FROM (
    SELECT c.category_name,
           b.title,
           b.rating,
           b.price_gbp,
           b.price_inr,
           ROW_NUMBER() OVER (
               PARTITION BY c.category_id
               ORDER BY b.rating DESC, b.price_gbp DESC, b.title ASC
           ) AS rn
    FROM books b
    JOIN categories c ON c.category_id = b.category_id
)
WHERE rn <= 3
ORDER BY category_name, rating DESC, price_gbp DESC, title;
""",
    },
    {
        "id": "Q7",
        "covers": "ORDER BY + LIMIT with a JOIN (cheapest per category)",
        "title": "Ten cheapest in-stock books (ordered by category, then price)",
        "sql": """
SELECT c.category_name, b.title, b.price_gbp, b.price_inr
FROM books b
JOIN categories c ON c.category_id = b.category_id
WHERE b.in_stock = 1
ORDER BY c.category_name, b.price_gbp ASC
LIMIT 10;
""",
    },
]


# --------------------------------------------------------------------------- #
def run_query(conn: sqlite3.Connection, sql: str) -> tuple[list[str], list[tuple]]:
    cursor = conn.execute(sql)
    columns = [description[0] for description in cursor.description]
    return columns, cursor.fetchall()


def to_markdown(columns: list[str], rows: list[tuple]) -> str:
    if not rows:
        return "_no rows_"
    header = "| " + " | ".join(columns) + " |"
    divider = "|" + "|".join(["---"] * len(columns)) + "|"
    body = [
        "| " + " | ".join("" if value is None else str(value) for value in row) + " |"
        for row in rows
    ]
    return "\n".join([header, divider, *body])


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    header = "| " + " | ".join(cols) + " |"
    divider = "|" + "|".join(["---"] * len(cols)) + "|"
    body = [
        "| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |"
        for row in df.itertuples(index=False, name=None)
    ]
    return "\n".join([header, divider, *body])


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit("zepto_books.db not found - run `python scrape_books.py` first.")
    OUT_DIR.mkdir(exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    # ---------------------- Part 1: raw SQL execution ---------------------- #
    sections: list[str] = [
        "# SQL query results - `data_pipeline/zepto_books.db`\n",
        f"Database: `{DB_PATH.name}` - {conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]} "
        f"books, {conn.execute('SELECT COUNT(*) FROM categories').fetchone()[0]} categories.\n",
    ]

    for query in QUERIES:
        columns, rows = run_query(conn, query["sql"])
        table = to_markdown(columns, rows)
        print(f"\n=== {query['id']} - {query['title']}  [{query['covers']}] ===")
        print(query["sql"].strip())
        print(f"-> {len(rows)} row(s)")
        print(table if len(rows) <= 20 else table + f"\n... ({len(rows)} rows total)")
        sections.append(
            f"## {query['id']} - {query['title']}\n\n"
            f"*Covers:* {query['covers']}  \n*Rows returned:* {len(rows)}\n\n"
            f"```sql{query['sql'].rstrip()}\n```\n\n{table}\n"
        )
    (OUT_DIR / "sql_query_results.md").write_text("\n".join(sections), encoding="utf-8")

    # ------------------ Part 2: pd.read_sql round-trip -------------------- #
    q1 = pd.read_sql(QUERIES[0]["sql"], conn)
    q3 = pd.read_sql(QUERIES[2]["sql"], conn)
    q5 = pd.read_sql(QUERIES[4]["sql"], conn)
    print("\n=== pd.read_sql - Q1 ===")
    print(q1.head(10).to_string(index=False))
    print("\n=== pd.read_sql - Q3 ===")
    print(q3.head(10).to_string(index=False))

    # ----------------- Part 3: JOIN in SQL vs pd.merge -------------------- #
    join_sql_result = pd.read_sql(QUERIES[5]["sql"], conn)

    books = pd.read_sql("SELECT * FROM books", conn)
    categories = pd.read_sql("SELECT * FROM categories", conn)

    merged = books.merge(categories, on="category_id", how="inner", validate="many_to_one")
    merged = merged.sort_values(
        ["category_name", "rating", "price_gbp", "title"],
        ascending=[True, False, False, True],
    )
    merged["rn"] = merged.groupby("category_name").cumcount() + 1
    merge_result = (
        merged.loc[merged["rn"] <= 3, ["category_name", "title", "rating", "price_gbp", "price_inr"]]
        .reset_index(drop=True)
    )

    sql_side = join_sql_result.reset_index(drop=True)
    equivalent = sql_side.equals(merge_result)
    pd.testing.assert_frame_equal(sql_side, merge_result, check_dtype=False)

    print("\n=== Q6: SQL JOIN result ===")
    print(sql_side.head(8).to_string(index=False))
    print("\n=== Q6: same result via pd.merge (no SQL) ===")
    print(merge_result.head(8).to_string(index=False))
    print(f"\nShapes -> SQL: {sql_side.shape} | pandas: {merge_result.shape}")
    print(f"Equivalent (pd.testing.assert_frame_equal passed): {equivalent}")

    pandas_doc = f"""# pandas round-trip: `pd.read_sql` and `pd.merge`

## 1. `pd.read_sql` - Q1 (ten most expensive in-stock books rated 4+)

```python
q1 = pd.read_sql(QUERIES[0]["sql"], conn)
```

{md_table(q1)}

## 2. `pd.read_sql` - Q3 (books priced between GBP 20 and GBP 25)

{md_table(q3)}

## 3. `pd.read_sql` - Q5 (per-category profile via SQL JOIN + GROUP BY)

{md_table(q5)}

## 4. The Q6 JOIN, reproduced with `pd.merge` (no SQL)

```python
books      = pd.read_sql("SELECT * FROM books", conn)
categories = pd.read_sql("SELECT * FROM categories", conn)
merged = books.merge(categories, on="category_id", how="inner") \\
              .sort_values(["category_name", "rating", "price_gbp", "title"],
                           ascending=[True, False, False, True])
merged["rn"] = merged.groupby("category_name").cumcount() + 1
merge_result = merged.loc[merged["rn"] <= 3,
                          ["category_name", "title", "rating", "price_gbp", "price_inr"]]
```

### Side by side (first 8 rows)

| # | SQL JOIN result | pandas `merge` result |
|---|---|---|
""" + "\n".join(
        f"| {i + 1} | {row.category_name} / {row.title[:38]} | "
        f"{merge_result.loc[i, 'category_name']} / {merge_result.loc[i, 'title'][:38]} |"
        for i, row in sql_side.head(8).iterrows()
    ) + f"""

### Equivalence check

- SQL result shape: `{sql_side.shape}` - pandas result shape: `{merge_result.shape}`
- `sql_side.equals(merge_result)` -> **{equivalent}**
- `pd.testing.assert_frame_equal(sql_side, merge_result, check_dtype=False)` -> **passed**

Both paths return the same three highest-rated books per category: SQL does the
grouping with a window function (`ROW_NUMBER() OVER (PARTITION BY ...)`), pandas
does it by sorting and then taking `cumcount() <= 2` inside a `groupby`.
"""
    (OUT_DIR / "pandas_readsql_and_merge.md").write_text(pandas_doc, encoding="utf-8")

    conn.close()
    print(f"\nSaved: {OUT_DIR / 'sql_query_results.md'}")
    print(f"Saved: {OUT_DIR / 'pandas_readsql_and_merge.md'}")


if __name__ == "__main__":
    main()
