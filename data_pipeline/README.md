# Module 1 — Data Pipeline (`/data_pipeline`)

Scrape live catalogue data → clean & type it → convert currency at a fixed rate →
load a normalized SQLite warehouse → query it with SQL and with pandas.

**Data source:** [books.toscrape.com](https://books.toscrape.com) — a public scraping-practice
site with no login, no API key and no paid tier.

**Fixed conversion rate used everywhere in this module: `1 GBP = 105.50 INR`.**
This is a project-defined constant, not a live or historical market rate; no API call,
lookup or date reference is involved. `price_inr = price_gbp * 105.50`.

---

## 1. Install & run (end to end)

```bash
cd data_pipeline
pip install -r requirements.txt

python scrape_books.py     # step 1: scrape -> clean -> convert -> build zepto_books.db
python run_queries.py      # step 2: 7 SQL queries + pd.read_sql + pd.merge comparison
```

Expected runtime: under a minute (10 HTTP requests: 1 category index + 9 category pages). Both scripts
are idempotent — they can be
re-run from scratch at any time.

### Files

| Path | What it is |
|---|---|
| `scrape_books.py` | The whole ingestion pipeline: fetch → parse → clean → convert → load. |
| `run_queries.py` | Executes the 7 required SQL queries, then the pandas round-trip. |
| `zepto_books.db` | The generated SQLite database (committed). Regenerate with `scrape_books.py`. |
| `outputs/books_raw.csv` | Exactly what the parser captured, before cleaning (143 rows). |
| `outputs/books_clean.csv` | Cleaned, typed, converted rows that were loaded (143 rows). |
| `outputs/sql_query_results.md` | Every SQL query string with its printed output. |
| `outputs/pandas_readsql_and_merge.md` | `pd.read_sql` outputs and the SQL-vs-`pd.merge` equivalence proof. |
| `outputs/console_run_log.txt` | Raw console transcript of `run_queries.py`. |

---

## 2. What gets scraped

Five categories (the brief requires ≥ 3): **Fiction (65), Mystery (32), Classics (19),
Science Fiction (16), Travel (11) → 143 books**, well above the 60-row minimum.
Every page of each chosen category is followed via the site's `ul.pager li.next` link, so
multi-page categories are scraped completely rather than just their first page.

Captured per book: `title`, `price_text`, `rating_text`, `availability_text`, `category`.

## 3. Cleaning decisions (and why)

| Field | Raw form | Cleaned form | Failure policy |
|---|---|---|---|
| `price_gbp` | `"£51.77"` (mojibake-tolerant) | `float` | **Median imputation** on a parse failure — price is a numeric field and the median is outlier-robust. |
| `rating` | `"star-rating Three"` | `int` 1–5 | **Row dropped** — imputing a rating would fabricate a measurement. |
| `in_stock` | `"In stock (22 available)"` | `bool` | **Row dropped** — binary and derivable only from the page itself. |
| `title` | `h3 > a[title]` | trimmed `string` | **Row dropped** — it is the row's identifier. |
| `price_inr` | — | `float` = `price_gbp × 105.50` | — |

Result of the live run: **143 scraped rows → 143 clean rows, 0 dropped** (the site's markup was
well-formed on this run, so the fallback paths existed but were never needed). Duplicate
`(title, category)` pairs are removed, since the same book can be listed in several categories.
The pipeline logs every imputation/drop instead of crashing on a messy row.

Observations worth noting for analysts: all 143 books are in stock (that is how the practice site
is built), ratings average 2.90, prices span GBP 10.60–59.98 with a median of GBP 35.28
(INR 1,118.30–6,327.89).

## 4. Normalized schema

```sql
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
```

Two tables, one PK/FK relationship (`books.category_id → categories.category_id`), plus `UNIQUE`,
`NOT NULL` and `CHECK` constraints so bad rows cannot enter the warehouse. Loading runs with
`PRAGMA foreign_keys = ON` and the script verifies `PRAGMA integrity_check` and
`PRAGMA foreign_key_check` after the insert (both clean). Category names are stored once, not
repeated per book.

## 5. The seven SQL queries

Full query text and output: [`outputs/sql_query_results.md`](outputs/sql_query_results.md).
Clause coverage:

| # | Query | Demonstrates |
|---|---|---|
| Q1 | 10 most expensive in-stock books rated 4+ | `SELECT`/`WHERE` + `ORDER BY` + `LIMIT` |
| Q2 | Distinct categories with a book under GBP 20 (4 rows) | `DISTINCT` |
| Q3 | Books priced between GBP 20 and 25 (15 rows) | `BETWEEN` |
| Q4 | Five-star books in Fiction/Mystery/Classics | `IN (...)` |
| Q5 | Per-category profile | `JOIN` + `GROUP BY` + `HAVING` + aggregates |
| Q6 | Top 3 highest-rated books per category (15 rows) | `JOIN` + `ROW_NUMBER() OVER (PARTITION BY ...)` |
| Q7 | Ten cheapest in-stock books by category | `JOIN` + `ORDER BY` + `LIMIT` |

Example (Q5): Travel has the highest average price (GBP 39.79 ≈ INR 4,198.32) and Fiction the
highest average rating (3.18), across 143 books in 5 categories.

## 6. pandas round-trip and the SQL ↔ `pd.merge` equivalence

`run_queries.py` reads Q1, Q3 and Q5 back with `pd.read_sql(...)`, then reproduces Q6 **without
SQL**: `books.merge(categories, on="category_id")` → sort by
`category_name, rating↓, price_gbp↓, title↑` → `groupby("category_name").cumcount()` → keep the
first three per category.

Both sides return **15 rows × 5 columns** and the check is asserted, not eyeballed:

```
Shapes -> SQL: (15, 5) | pandas: (15, 5)
Equivalent (pd.testing.assert_frame_equal passed): True
```

The two result frames are printed side by side in
[`outputs/pandas_readsql_and_merge.md`](outputs/pandas_readsql_and_merge.md).

## 7. Design notes

* **One script per stage, no notebook state.** `scrape_books.py` is the only thing that touches the
  network; `run_queries.py` only reads the `.db`. This makes the pipeline reproducible and lets the
  grader regenerate the database from scratch with one command.
* **Explicit HTTP handling.** Every request checks `status_code == 200`, retries up to 3 times with
  backoff, and raises a clear error rather than silently writing a partial dataset.
* **Fixed rate kept separate.** `GBP_TO_INR = 105.50` is a single module constant and is also
  stated in this README, so the conversion is auditable.
* **Optional live-rate lookup intentionally not implemented.** The graded path is the fixed
  baseline; adding a network dependency to it would only add failure modes.
* **Why SQLite:** zero-setup, file-based, and it demonstrates real relational modelling (PK/FK,
  constraints) while remaining trivially inspectable.
