# SQL query results - `data_pipeline/zepto_books.db`

Database: `zepto_books.db` - 143 books, 5 categories.

## Q1 - Ten most expensive in-stock books rated 4 stars or higher

*Covers:* SELECT + WHERE + ORDER BY + LIMIT  
*Rows returned:* 10

```sql
SELECT title, price_gbp, price_inr, rating
FROM books
WHERE rating >= 4 AND in_stock = 1
ORDER BY price_gbp DESC
LIMIT 10;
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

## Q2 - Distinct categories that contain at least one book under GBP 20

*Covers:* DISTINCT  
*Rows returned:* 4

```sql
SELECT DISTINCT c.category_name
FROM categories c
JOIN books b ON b.category_id = c.category_id
WHERE b.price_gbp < 20.0
ORDER BY c.category_name;
```

| category_name |
|---|
| Classics |
| Fiction |
| Mystery |
| Science Fiction |

## Q3 - Books priced between GBP 20 and GBP 25 (inclusive)

*Covers:* BETWEEN  
*Rows returned:* 15

```sql
SELECT title, price_gbp, price_inr
FROM books
WHERE price_gbp BETWEEN 20.0 AND 25.0
ORDER BY price_gbp DESC, title
LIMIT 15;
```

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

## Q4 - Five-star books in the Fiction, Mystery or Classics categories

*Covers:* IN (with a list of literals)  
*Rows returned:* 20

```sql
SELECT c.category_name, b.title, b.price_gbp, b.rating
FROM books b
JOIN categories c ON c.category_id = b.category_id
WHERE b.rating = 5
  AND c.category_name IN ('Fiction', 'Mystery', 'Classics')
ORDER BY c.category_name, b.price_gbp DESC
LIMIT 20;
```

| category_name | title | price_gbp | rating |
|---|---|---|---|
| Fiction | Digital Fortress | 58.0 | 5 |
| Fiction | Kitchens of the Great Midwest | 57.2 | 5 |
| Fiction | Finders Keepers (Bill Hodges Trilogy #2) | 53.53 | 5 |
| Fiction | The Husband's Secret | 52.51 | 5 |
| Fiction | The Regional Office Is Under Attack! | 51.36 | 5 |
| Fiction | We Love You, Charlie Freeman | 50.27 | 5 |
| Fiction | Crazy Rich Asians (Crazy Rich Asians #1) | 49.13 | 5 |
| Fiction | Private Paris (Private #10) | 47.61 | 5 |
| Fiction | The Silent Sister (Riley MacPherson #1) | 46.29 | 5 |
| Fiction | Inferno (Robert Langdon #4) | 41.0 | 5 |
| Fiction | Bright Lines | 39.07 | 5 |
| Fiction | Siddhartha | 34.22 | 5 |
| Fiction | The Time Keeper | 27.88 | 5 |
| Fiction | Atlas Shrugged | 26.58 | 5 |
| Fiction | Thirst | 17.27 | 5 |
| Fiction | The Silent Wife | 12.34 | 5 |
| Fiction | Dear Mr. Knightley | 11.21 | 5 |
| Mystery | The Bachelor Girl's Guide to Murder (Herringford and Watts Mysteries #1) | 52.3 | 5 |
| Mystery | A Time of Torment (Charlie Parker #14) | 48.35 | 5 |
| Mystery | What Happened on Beale Street (Secrets of the South Mysteries #2) | 25.37 | 5 |

## Q5 - Per-category catalogue profile (categories with 10+ books)

*Covers:* JOIN + GROUP BY + HAVING + aggregates  
*Rows returned:* 5

```sql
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
```

| category_name | n_books | avg_price_gbp | avg_price_inr | avg_rating | pct_in_stock |
|---|---|---|---|---|---|
| Travel | 11 | 39.79 | 4198.32 | 2.73 | 100.0 |
| Classics | 19 | 36.55 | 3855.53 | 2.47 | 100.0 |
| Fiction | 65 | 36.07 | 3805.03 | 3.18 | 100.0 |
| Science Fiction | 16 | 33.8 | 3566.16 | 2.25 | 100.0 |
| Mystery | 32 | 31.72 | 3346.36 | 2.94 | 100.0 |

## Q6 - Top 3 highest-rated (then most expensive) books per category

*Covers:* JOIN + window function (ROW_NUMBER) - the join reproduced with pd.merge  
*Rows returned:* 15

```sql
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
```

| category_name | title | rating | price_gbp | price_inr |
|---|---|---|---|---|
| Classics | The Story of Hong Gildong | 4 | 43.19 | 4556.54 |
| Classics | Little Women (Little Women #1) | 4 | 28.07 | 2961.38 |
| Classics | The Complete Stories and Poems (The Works of Edgar Allan Poe [Cameo Edition]) | 4 | 26.78 | 2825.29 |
| Fiction | Digital Fortress | 5 | 58.0 | 6119.0 |
| Fiction | Kitchens of the Great Midwest | 5 | 57.2 | 6034.6 |
| Fiction | Finders Keepers (Bill Hodges Trilogy #2) | 5 | 53.53 | 5647.42 |
| Mystery | The Bachelor Girl's Guide to Murder (Herringford and Watts Mysteries #1) | 5 | 52.3 | 5517.65 |
| Mystery | A Time of Torment (Charlie Parker #14) | 5 | 48.35 | 5100.92 |
| Mystery | What Happened on Beale Street (Secrets of the South Mysteries #2) | 5 | 25.37 | 2676.54 |
| Science Fiction | Join | 5 | 35.67 | 3763.19 |
| Science Fiction | William Shakespeare's Star Wars: Verily, A New Hope (William Shakespeare's Star Wars #4) | 4 | 43.3 | 4568.15 |
| Science Fiction | Having the Barbarian's Baby (Ice Planet Barbarians #7.5) | 4 | 34.96 | 3688.28 |
| Travel | 1,000 Places to See Before You Die | 5 | 26.08 | 2751.44 |
| Travel | A Year in Provence (Provence #1) | 4 | 56.88 | 6000.84 |
| Travel | Full Moon over Noah’s Ark: An Odyssey to Mount Ararat and Beyond | 4 | 49.43 | 5214.86 |

## Q7 - Ten cheapest in-stock books (ordered by category, then price)

*Covers:* ORDER BY + LIMIT with a JOIN (cheapest per category)  
*Rows returned:* 10

```sql
SELECT c.category_name, b.title, b.price_gbp, b.price_inr
FROM books b
JOIN categories c ON c.category_id = b.category_id
WHERE b.in_stock = 1
ORDER BY c.category_name, b.price_gbp ASC
LIMIT 10;
```

| category_name | title | price_gbp | price_inr |
|---|---|---|---|
| Classics | The Hound of the Baskervilles (Sherlock Holmes #5) | 14.82 | 1563.51 |
| Classics | The Secret Garden | 15.08 | 1590.94 |
| Classics | Wuthering Heights | 17.73 | 1870.52 |
| Classics | The Complete Stories and Poems (The Works of Edgar Allan Poe [Cameo Edition]) | 26.78 | 2825.29 |
| Classics | Little Women (Little Women #1) | 28.07 | 2961.38 |
| Classics | The Metamorphosis | 28.58 | 3015.19 |
| Classics | The Picture of Dorian Gray | 29.7 | 3133.35 |
| Classics | Gone with the Wind | 32.49 | 3427.7 |
| Classics | Emma | 32.93 | 3474.12 |
| Classics | And Then There Were None | 35.01 | 3693.56 |
