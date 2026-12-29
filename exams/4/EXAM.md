# Mock Exam 4: Music streaming

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab4`, in local files, or in cloud storage. First run `CREATE DATABASE music;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (7 points)

The local file `music_artists.csv` has **no header**. Its columns are, in this order: `artist_id`, `name`, `country`, `debut_year`, `chart_move`, `followers`. Create a MergeTree table `music.artists` with these column names, sorted by `artist_id`, and load the file.

- `artist_id` can grow to 5 million, `followers` to 300 million.
- `country` has fewer than 50 distinct values: use an efficient type.
- `chart_move` is the change in the charts since last week, from -100 to 100.
- Use the smallest suitable integer type for each number. No column is `Nullable`.

## Task 2 (10 points)

The local file `music_tracks.tsv` is tab separated, with a header. `tags` holds any number of tags separated by `|`, and is empty for a track without tags.

1. Load it into a MergeTree table `music.tracks`:

| Column | Type | Content |
|---|---|---|
| `track_id` | `UInt32` | as in the file |
| `title` | `String` | as in the file |
| `duration_s` | `UInt16` | `duration` in seconds, so `3:45` becomes `225` |
| `tags` | `Array(String)` | the tags in lower case, in the order of the file; an **empty array** for a track without tags |

2. Create a view `music.v_tag_stats` over `music.tracks` with one row per tag. Columns: `tag`, `tracks` (number of tracks with this tag), `avg_duration` (average `duration_s`, rounded to 1 decimal). Tracks without tags are not counted.

## Task 3 (9 points)

Create `music.stream_log` with the same columns as `lab4.stream_log` (3 million rows) and copy all rows into it. Choose the primary key so that both queries read as little data as possible:

```sql
-- Query A
SELECT count(), sum(ms_played) FROM music.stream_log
WHERE played_on BETWEEN '2025-02-05' AND '2025-02-24' AND label_id = 7;
-- Query B
SELECT uniq(user_id) FROM music.stream_log WHERE label_id = 7;
```

The table covers 90 days. There are 20 labels, 5 countries and 100,000 users.

## Task 4 (9 points)

Load `http://s3:9000/exam/music/royalties.csv` (with header) into a MergeTree table `music.royalties`. Load only payouts for periods in 2025.

| Column | Type | Content |
|---|---|---|
| `payout_id`, `artist_id` | `UInt32` | as in the file |
| `period` | `Date` | the first day of the month; the file holds year and month, so `202503` becomes `2025-03-01` |
| `amount` | `Decimal(10,2)` | the number in the file's `amount`, so `1250.50 EUR` becomes `1250.50` |
| `currency` | an efficient type | the currency code in the file's `amount`, here `EUR` |

## Task 5 (8 points)

Create a view `music.v_monthly_skips` over `lab4.track_events`, for plays in the year 2025. A play counts as skipped when `ms_played` is less than 30,000. Return one row per month, in time order.

Columns: `month` (a `Date`, the first day of the month), `plays` (number of rows), `skips` (number of skipped plays), `skip_share` (skips / plays), `premium_skip_share` (the same share, but only over plays with `plan = 'premium'`). Round both shares to 4 decimals.

## Task 6 (8 points)

Create a view `music.v_top_tracks` over `lab4.daily_plays` with the 3 most played tracks of **each** genre, over all days. Break ties by lower `track_id`.

Columns: `genre`, `track_id`, `plays` (sum of `plays`). Sort the rows by `genre`, then by rank, best track first.

## Task 7 (8 points)

1. Create a dictionary `music.dict_artists` on the table `lab4.artist_info`, with key `artist_id` and the attributes `artist_name`, `label` and `country`.
2. Create a view `music.v_label_streams` that uses the dictionary to return the number of rows of `lab4.artist_streams` per label and country. Columns: `label`, `country`, `streams`.

Some known artists have an empty `label`: keep it as an empty string. For artists who are not in the dictionary, both `label` and `country` must be `NULL`, so together they form one row.

## Task 8 (10 points)

Reports need the number of distinct listeners per day and also per month, from `lab4.listens`. Store daily data once and use it for both:

1. Create `music.daily_listeners`, an AggregatingMergeTree table sorted by `(country, day)`.
2. Create a materialized view `music.mv_daily_listeners` that fills it from `lab4.listens` with one group per country and **day**, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab4.listens SELECT * FROM lab4.listens_new;`
4. Create a view `music.v_monthly_listeners` over **`music.daily_listeners`** with one row per country and **month**. Columns: `country`, `month` (a `Date`, the first day of the month), `listeners` (exact number of distinct `user_id` in that month), `plays` (number of rows of `lab4.listens`).

## Task 9 (7 points)

`lab4.page_visits` is sorted by `ts`. Almost every `referrer` is a different URL, but any short period contains only a few different domains. This query is slow:

```sql
SELECT count() FROM lab4.page_visits WHERE domain(referrer) = 'radio3.example';
```

Add a data skipping index named `idx_domain` of type `set` that makes this query skip most granules, also for existing data. Do not add a column.

## Task 10 (7 points)

`lab4.playlist_items` holds the tracks of all playlists. A playlist is identified by `user_id` **and** `playlist_no`: every user has playlists numbered from 1. Delete all items of the playlists that are listed in `lab4.removed_playlists`. Use a lightweight delete.

## Task 11 (9 points)

`lab4.follow_events` records every time a user follows or unfollows an artist, in random order. For each pair of `user_id` and `artist_id`, the row with the latest `changed_at` holds the current state. Often there are several changes within one second.

1. Create `music.follows` with the same columns and types, using a ReplacingMergeTree that keeps the current state of each pair. Copy all rows into it.
2. Create a view `music.v_followers` over `music.follows` that returns the number of users who follow each artist now, correct even before background merges. Columns: `artist_id`, `followers`.

## Task 12 (8 points)

Create a view `music.v_albums` over `lab4.album_tracks` with one row per album. Columns:

- `album_id`
- `tracks`: number of tracks
- `track_list`: all titles in the order of `track_no`, separated by a comma and a space, for example `Rain 120, Home 455, Blue 310`
- `length`: total duration as minutes and seconds. Seconds always have two digits, minutes are not padded and can exceed 59, for example `62:05` or `9:30`
