# Mock Exam 1: E-commerce shop

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab1`, in local files, or in cloud storage. Create your own objects in the database `shop`.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Use the exact names given. Column order matters in views.
- Tasks are independent, but the database `shop` from Task 1 is needed by most of them.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (8 points)

Create a database named `shop`. In it, create a MergeTree table `products` that matches the local file `products.tsv` (tab separated, first line holds the column names), then load the file.

- `product_id` never exceeds 60,000. Use the smallest suitable integer type.
- `category` has fewer than 20 distinct values. Use a type that is efficient for this.
- `price` must be exact, with 2 decimal places.
- `created_at` is a calendar date.
- No column is `Nullable`. Sort the table by `product_id`.

## Task 2 (9 points)

Create a MergeTree table `shop.orders` and load the local file `orders.csv` (with header) into it.

| Column | Content |
|---|---|
| `order_id`, `customer_id`, `product_id`, `quantity` | as in the file, unsigned integers |
| `unit_price` | as in the file, `Decimal(10,2)` |
| `status` | without leading or trailing spaces, in lower case |
| `country` | as in the file; an empty value becomes `unknown` |
| `ordered_at` | `DateTime`; the file uses the format `day/month/year hour:minute:second` |
| `total` | `quantity * unit_price`, exact with 2 decimal places |

## Task 3 (10 points)

`lab1.events` (1 million rows) has no sorting key. Create `shop.events` with the same columns and a primary key that makes **both** queries below read as little data as possible, then copy all rows into it.

```sql
-- Query A
SELECT count(), avg(duration_ms) FROM shop.events WHERE event_type = 'purchase';
-- Query B
SELECT * FROM shop.events WHERE event_type = 'purchase' AND user_id = 4242;
```

`event_type` has 10 distinct values, `user_id` has about 50,000.

## Task 4 (8 points)

A Parquet file is in S3-compatible storage:

- URL: `http://s3:9000/exam/shop/reviews.parquet`
- Access key: `examuser`, secret key: `exampass123`

Create a MergeTree table `shop.reviews` and load the file, keeping only rows with a `rating` from 1 to 5.

Columns: `review_id UInt32`, `product_id UInt16`, `rating UInt8`, `body String`, `created_at DateTime`. The file stores the time in `created_ms`, in milliseconds since the Unix epoch.

## Task 5 (7 points)

Create a view `shop.v_checkout_hourly` over `lab1.page_hits`. For each hour, return the start of the hour, the number of hits whose `url` contains `checkout` in any letter case, and the exact number of distinct users who made those hits.

Columns: `hour`, `hits`, `users`.

## Task 6 (8 points)

Create a view `shop.v_category_stats` over `lab1.sales`, for sales made in February 2025. One row per category, highest revenue first.

Columns: `category`, `sales` (number of rows), `revenue` (sum of `amount`), `customers` (exact number of distinct customers), `max_amount`, `p95_amount` (exact 0.95 quantile, `quantileExact`).

## Task 7 (8 points)

1. Create a dictionary `shop.dict_customers` on the table `lab1.customers`, with key `customer_id` and attributes `name` and `tier`. A customer who is not in the dictionary must get the tier `none`.
2. Create a view `shop.v_tier_revenue` that uses the dictionary to return the total `amount` of `lab1.invoices` per tier. Columns: `tier`, `revenue`.

## Task 8 (10 points)

Reports read daily payment totals from `lab1.payments`. Pre-compute them:

1. Create `shop.daily_payments`, an AggregatingMergeTree table sorted by `(day, method)`.
2. Create a materialized view `shop.mv_daily_payments` that fills it from `lab1.payments` with the sum of `amount` and the number of distinct `customer_id`.
3. Load the payments that already exist.
4. Then simulate new traffic, exactly once: `INSERT INTO lab1.payments SELECT * FROM lab1.payments_new;`
5. Create a view `shop.v_daily_payments` that reads **`shop.daily_payments`** and returns one row per day and method. Columns: `day`, `method`, `total`, `customers`.

## Task 9 (8 points)

`lab1.page_views` is sorted by `ts`, so this query scans the whole table:

```sql
SELECT url, duration_ms, ts FROM lab1.page_views WHERE user_id = 777;
```

Add a projection named `p_user` to the table that makes the query fast, also for rows that are already in the table.

## Task 10 (8 points)

`lab1.app_logs` is sorted by `(service, ts)`. `request_id` grows steadily over time. Add a `minmax` data skipping index named `idx_request` so that searches such as `WHERE request_id = 2500000` skip most granules, also for existing data.

## Task 11 (8 points)

Remove the accounts from `lab1.accounts` whose `email` ends in `@spam.example` and whose `last_login` is before 2024-01-01. Use a lightweight delete.

## Task 12 (8 points)

`lab1.stock_feed` contains stock updates that arrive out of order. A record is identified by `sku` and `warehouse`; the row with the highest `updated_at` is the current one.

1. Create `shop.stock` with the same columns, using a ReplacingMergeTree that keeps the current row whatever the insert order is. Copy all rows of `lab1.stock_feed` into it.
2. Create a view `shop.v_stock` that always returns exactly one, current row per record, even when background merges have not run yet. Columns: `sku`, `warehouse`, `quantity`, `updated_at`.
