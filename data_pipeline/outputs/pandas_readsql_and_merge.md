# pandas round-trip: `pd.read_sql` and `pd.merge`

## 1. `pd.read_sql` - Q1 (ten most expensive in-stock books rated 4+)

```python
q1 = pd.read_sql(QUERIES[0]["sql"], conn)
```

| title | price_gbp | price_inr | rating |
|---|---|---|---|
| Digital Fortress | 58.0 | 6119.0 | 5 |
| The No. 1 Ladies' Detective Agency (No. 1 Ladies' Detective Agency #1) | 57.7 | 6087.35 | 4 |
| Kitchens of the Great Midwest | 57.2 | 6034.6 | 5 |
| A Year in Provence (Provence #1) | 56.88 | 6000.84 | 4 |
| The Past Never Ends | 56.5 | 5960.75 | 4 |
| Shtum | 55.84 | 5891.12 | 4 |
| Murder at the 42nd Street Library (Raymond Ambler #1) | 54.36 | 5734.98 | 4 |
| Finders Keepers (Bill Hodges Trilogy #2) | 53.53 | 5647.42 | 5 |
| The Testament of Mary | 52.67 | 5556.68 | 4 |
| The Husband's Secret | 52.51 | 5539.8 | 5 |

## 2. `pd.read_sql` - Q3 (books priced between GBP 20 and GBP 25)

| title | price_gbp | price_inr |
|---|---|---|
| The Mysterious Affair at Styles (Hercule Poirot #1) | 24.8 | 2616.4 |
| The Little Paris Bookshop | 24.73 | 2609.02 |
| Career of Evil (Cormoran Strike #3) | 24.72 | 2607.96 |
| My Mrs. Brown | 24.48 | 2582.64 |
| The Road to Little Dribbling: Adventures of an American in Britain (Notes From a Small Island #2) | 23.21 | 2448.66 |
| Three-Martini Lunch | 23.21 | 2448.66 |
| The Silkworm (Cormoran Strike #2) | 23.05 | 2431.78 |
| The Da Vinci Code (Robert Langdon #2) | 22.96 | 2422.28 |
| Big Little Lies | 22.11 | 2332.6 |
| The Art of Fielding | 22.1 | 2331.55 |
| Hystopia: A Novel | 21.96 | 2316.78 |
| Arena | 21.36 | 2253.48 |
| Tuesday Nights in 1980 | 21.04 | 2219.72 |
| Delivering the Truth (Quaker Midwife Mystery #1) | 20.89 | 2203.9 |
| Blood Defense (Samantha Brinkman #1) | 20.3 | 2141.65 |

## 3. `pd.read_sql` - Q5 (per-category profile via SQL JOIN + GROUP BY)

| category_name | n_books | avg_price_gbp | avg_price_inr | avg_rating | pct_in_stock |
|---|---|---|---|---|---|
| Travel | 11 | 39.79 | 4198.32 | 2.73 | 100.0 |
| Classics | 19 | 36.55 | 3855.53 | 2.47 | 100.0 |
| Fiction | 65 | 36.07 | 3805.03 | 3.18 | 100.0 |
| Science Fiction | 16 | 33.8 | 3566.16 | 2.25 | 100.0 |
| Mystery | 32 | 31.72 | 3346.36 | 2.94 | 100.0 |

## 4. The Q6 JOIN, reproduced with `pd.merge` (no SQL)

```python
books      = pd.read_sql("SELECT * FROM books", conn)
categories = pd.read_sql("SELECT * FROM categories", conn)
merged = books.merge(categories, on="category_id", how="inner") \
              .sort_values(["category_name", "rating", "price_gbp", "title"],
                           ascending=[True, False, False, True])
merged["rn"] = merged.groupby("category_name").cumcount() + 1
merge_result = merged.loc[merged["rn"] <= 3,
                          ["category_name", "title", "rating", "price_gbp", "price_inr"]]
```

### Side by side (first 8 rows)

| # | SQL JOIN result | pandas `merge` result |
|---|---|---|
| 1 | Classics / The Story of Hong Gildong | Classics / The Story of Hong Gildong |
| 2 | Classics / Little Women (Little Women #1) | Classics / Little Women (Little Women #1) |
| 3 | Classics / The Complete Stories and Poems (The Wo | Classics / The Complete Stories and Poems (The Wo |
| 4 | Fiction / Digital Fortress | Fiction / Digital Fortress |
| 5 | Fiction / Kitchens of the Great Midwest | Fiction / Kitchens of the Great Midwest |
| 6 | Fiction / Finders Keepers (Bill Hodges Trilogy # | Fiction / Finders Keepers (Bill Hodges Trilogy # |
| 7 | Mystery / The Bachelor Girl's Guide to Murder (H | Mystery / The Bachelor Girl's Guide to Murder (H |
| 8 | Mystery / A Time of Torment (Charlie Parker #14) | Mystery / A Time of Torment (Charlie Parker #14) |

### Equivalence check

- SQL result shape: `(15, 5)` - pandas result shape: `(15, 5)`
- `sql_side.equals(merge_result)` -> **True**
- `pd.testing.assert_frame_equal(sql_side, merge_result, check_dtype=False)` -> **passed**

Both paths return the same three highest-rated books per category: SQL does the
grouping with a window function (`ROW_NUMBER() OVER (PARTITION BY ...)`), pandas
does it by sorting and then taking `cumcount() <= 2` inside a `groupby`.
