# Mock Exam 7: Web analytics and ads

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab7`, in local files, or in cloud storage. First run `CREATE DATABASE ads;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- All times are UTC.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (7 points)

Create a MergeTree table `ads.keywords` that matches the local file `ads_keywords.tsv` (tab separated, with header), sorted by `keyword_id`, and load the file.

- `keyword_id` is a positive number of up to 3 billion. `keyword` is free text.
- `match_type` has 3 distinct values.
- `bid_adjustment` is a whole percentage from -90 to 900.
- `total_impressions` can reach 40 billion.
- `updated_at` is a point in time with a precision of one millisecond, which must be kept.
- Use the smallest suitable types. No column is `Nullable`.

## Task 2 (9 points)

The local file `ads_clicks.csv` (with header) has the columns `clicked_at`, `user_id` and `url`. Load it into a MergeTree table `ads.clicks` and split the URL on the way:

| Column | Type | Content |
|---|---|---|
| `clicked_at`, `user_id` | `DateTime`, `UInt32` | as in the file |
| `site` | an efficient type | the domain without a leading `www.` |
| `page` | `String` | the path only, without query string and fragment, such as `/sale/shoes` |
| `utm_source` | an efficient type | the URL parameter `utm_source` in lower case; `direct` if the URL does not have it |
| `utm_campaign` | `String` | the URL parameter `utm_campaign`, decoded: `tet%20sale%202025` becomes `tet sale 2025`. An empty string if the URL does not have it |

## Task 3 (9 points)

Load `http://s3:9000/exam/ads/impressions.parquet` into a MergeTree table `ads.impressions`. Look at the structure of the file first.

| Column | Type | Content |
|---|---|---|
| `shown_at` | `DateTime` | `shown_us` holds microseconds since the Unix epoch; drop the fraction of the second |
| `user_id` | `UInt32` | the number in `visitor`, so `u-00000123` becomes `123` |
| `os`, `browser` | an efficient type | the two fields of `device` |
| `cost` | `Decimal(10,6)` | `cost_micros` divided by 1,000,000. It must be exact: no value may be off in the last decimal place |
| `is_viewable` | `Bool` | true if `viewable` is `Y`, false if it is `N` |
| `topics` | array of strings | as in the file |

## Task 4 (10 points)

Create `ads.bids` with the same columns as `lab7.bids` (3 million rows) and copy all rows into it. Do not partition the table. Choose one primary key so that all three queries skip a large part of the table, without projections or skipping indexes:

```sql
-- Query A
SELECT avg(price) FROM ads.bids WHERE device = 'tv';
-- Query B
SELECT avg(price) FROM ads.bids WHERE device = 'tv' AND country = 'VN';
-- Query C
SELECT count(), sum(price) FROM ads.bids WHERE campaign_id = 555;
```

There are 3 devices, 4 countries, 2,000 campaigns and 500,000 users.

## Task 5 (8 points)

Create a view `ads.v_campaign_ctr` over `lab7.ad_events` with one row per campaign. The column `event` is `impression` or `click`, `cost` is the price of the event.

Columns:

- `campaign_id`
- `impressions`, `clicks`: number of events of each kind
- `ctr`: clicks / impressions * 100, rounded to 2 decimals. It is `0` for campaigns without impressions.
- `cpc`: total `cost` of the clicks / clicks, rounded to 2 decimals. It is `NULL` for campaigns without clicks.

## Task 6 (10 points)

Pre-compute daily page statistics from `lab7.page_loads`, then use them for a weekly report:

1. Create `ads.site_daily`, an AggregatingMergeTree table sorted by `(site, day)`. Store per site and day the number of page loads, the state of `uniqExact` over `user_id`, and the state of `quantileExact(0.95)` over `load_ms`.
2. Create a materialized view `ads.mv_site_daily` that fills it from `lab7.page_loads`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab7.page_loads SELECT * FROM lab7.page_loads_new;`
4. Create a view `ads.v_site_weekly` over **`ads.site_daily`** with one row per site and week. Columns: `site`, `week` (a `Date`, the Monday of the week), `loads` (number of page loads), `users` (exact number of distinct users in that week), `p95_ms` (exact 0.95 quantile of `load_ms` in that week, `quantileExact`).

## Task 7 (8 points)

Create a view `ads.v_clicks_10m` over `lab7.click_stream` for `campaign_id = 7` on 2025-03-05. Return one row for **every** 10-minute interval of that day, from 00:00 to 23:50, in time order: 144 rows. Intervals without clicks have `0` in both numbers.

Columns: `bucket` (start of the interval), `clicks` (number of rows), `cost` (total `cost`).

## Task 8 (8 points)

`lab7.bid_log` is sorted by `ts`. Ad servers write the same campaign in different letter case (`sale_15764`, `Sale_15764`, `SALE_15764`), so searches look like this:

```sql
SELECT sum(price) FROM lab7.bid_log WHERE lower(campaign) = 'sale_15764';
```

Campaigns run for a short time. Any 8,192 neighbouring rows belong to at most 80 different campaigns (ignoring letter case). Add a data skipping index named `idx_campaign` of type `set` that makes such searches skip most granules, also for existing data.

## Task 9 (9 points)

`lab7.campaign_changes` is a stream of campaign versions in random order. Campaign numbers start again at 1 in every account, so a campaign is identified by `account_id` **and** `campaign_no`. The row with the highest `changed_at` is the current one.

1. Create `ads.campaigns` with the same columns, using a ReplacingMergeTree that keeps the current row whatever the insert order is. Copy all rows into it. All statuses stay in the table.
2. Create a view `ads.v_campaigns` that returns the current row of each campaign, without the campaigns whose **current** `status` is `archived`. It must be correct even before background merges. Columns: `account_id`, `campaign_no`, `name`, `status`, `daily_budget`.

## Task 10 (8 points)

The local file `ads_channels.csv` has **no header**. Its columns are: traffic source, channel, and whether the channel is paid (0 or 1). Look at the file first.

1. Create a dictionary `ads.dict_channels` that reads this **file** directly, with the text key `source` and the attributes `channel` and `is_paid` (`UInt8`). On the server, the file is at `/var/lib/clickhouse/user_files/ads_channels.csv`.
2. Create a MergeTree table `ads.visits` with the columns `visited_at DateTime`, `visitor_id UInt32`, `source` (`utm_source` in lower case), `channel` and `is_paid`. Fill it with all rows of `lab7.visits_raw` and use the dictionary to find `channel` and `is_paid`. Sources that are not in the file get the channel `other` and `is_paid = 0`.

## Task 11 (7 points)

The office network `10.20.0.0/16` (all addresses from `10.20.0.0` to `10.20.255.255`) was tracked by mistake until the end of January 2025. Delete the rows of `lab7.page_hits` with an `ip` in this network and a `hit_at` before 2025-02-01. Use a lightweight delete.

## Task 12 (7 points)

Marketing wants to know which source first brought in each user. Create a view `ads.v_first_touch` over `lab7.touches` and `lab7.orders`. Each user belongs to the `source` of their earliest touch, and all orders of the user count for that source. Leave out orders of users without any touch.

Columns: `source`, `users` (number of users that belong to the source), `buyers` (number of those users with at least one order), `revenue` (sum of `amount` of their orders). One row per source, highest revenue first.
