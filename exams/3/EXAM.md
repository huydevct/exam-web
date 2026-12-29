# Mock Exam 3: Online games

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab3`, in local files, or in cloud storage. First run `CREATE DATABASE game;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (7 points)

The local file `players.csv` has a header and uses `;` as the delimiter. Create a MergeTree table `game.players` that matches it, sorted by `player_id`, and load the file.

- `player_id` can grow to 100 million.
- `country` has few distinct values. `level` is from 1 to 200. `is_vip` is a boolean.
- `registered_at` is a point in time with a precision of one second.
- Use the smallest suitable types. No column is `Nullable`.

## Task 2 (8 points)

Load `http://s3:9000/exam/game/purchases.tsv.gz` (tab separated, with header, gzip) into a MergeTree table `game.purchases`. Skip the rows where `result` is `failed`.

| Column | Type | Content |
|---|---|---|
| `purchase_id`, `player_id` | `UInt32` | as in the file |
| `amount` | `Decimal(12,2)` | `amount_cents` converted to whole units, so `1250` becomes `12.50` |
| `currency` | an efficient type | in upper case |
| `bought_at` | `DateTime` | the file holds Unix time in seconds |

## Task 3 (10 points)

Create `game.events` with the same columns as `lab3.game_events` (3 million rows) and copy all rows into it. Choose the primary key so that all three queries read as little data as possible:

```sql
-- Query A
SELECT count() FROM game.events WHERE game_id = 3 AND value > 10;
-- Query B
SELECT avg(value) FROM game.events WHERE game_id = 3 AND event_name = 'shop';
-- Query C
SELECT * FROM game.events WHERE game_id = 3 AND event_name = 'shop' AND player_id = 1234;
```

There are 5 games, 4 event names and 20,000 players.

## Task 4 (7 points)

Delete all messages in `lab3.guild_chat` that were written by players listed in `lab3.banned`. Use a lightweight delete.

## Task 5 (8 points)

Create a view `game.v_cheat_reports` over `lab3.reports`. Consider only reports whose `message` contains at least one of `cheat`, `hack` or `bot`, in any letter case. Return one row per week; weeks start on Monday.

Columns: `week` (a `Date`, the Monday), `reports` (number of rows), `players` (exact number of distinct `player_id`).

## Task 6 (8 points)

Create a view `game.v_daily_revenue` over `lab3.revenue` with one row per day, in date order.

Columns: `day`, `revenue` (sum of `amount`), `payers` (exact number of distinct players), `running_total` (revenue of this day and all earlier days).

## Task 7 (8 points)

1. The local file `items.csv` (with header) has the columns `item_id`, `item_name` and `rarity`. Create a dictionary `game.dict_items` that reads this **file** directly, with key `item_id`. On the server, the file is at `/var/lib/clickhouse/user_files/items.csv`.
2. Create a view `game.v_rarity_revenue` that uses the dictionary to return, per rarity, the total `price` and the number of rows of `lab3.item_sales`. Items that are not in the file count as rarity `unknown`. Columns: `rarity`, `revenue`, `sales`.

## Task 8 (10 points)

Pre-compute daily match statistics from `lab3.matches`:

1. Create `game.match_stats`, an AggregatingMergeTree table sorted by `(game_id, day)`.
2. Create a materialized view `game.mv_match_stats` that fills it from `lab3.matches`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab3.matches SELECT * FROM lab3.matches_new;`
4. Create a view `game.v_match_stats` over **`game.match_stats`** with one row per game and day. Columns: `game_id`, `day`, `players` (exact number of distinct players), `avg_duration` (average `duration_s`), `top_score` (maximum `score`).

## Task 9 (8 points)

A dashboard runs this query all the time on `lab3.transactions`:

```sql
SELECT game_id, toDate(ts) AS day, sum(amount), count()
FROM lab3.transactions
GROUP BY game_id, day;
```

Add a projection named `p_game_day` that stores the pre-aggregated result, also for existing data, so that the query no longer reads all rows.

## Task 10 (8 points)

`lab3.sessions` is sorted by `session_id`. Two kinds of searches are slow:

- a range on `started_at`, which grows roughly together with `session_id`
- `server = '...'`: there are up to 40 servers, but neighbouring rows use only a few of them

Add one data skipping index for each column, named `idx_started` and `idx_server`. For each one choose the better type of `minmax` and `set`. Existing data must benefit too.

## Task 11 (9 points)

`lab3.player_changes` is a stream of changes from another database, in random order. For each `player_id`, the row with the highest `version` is the current one. If that row has `is_deleted = 1`, the player no longer exists.

1. Create `game.profiles` with the same columns, using a ReplacingMergeTree that takes care of both the version and the deletions. Copy all rows into it.
2. Create a view `game.v_profiles` that returns only the current rows of players who still exist, correct even before background merges. Columns: `player_id`, `nickname`, `level`.

## Task 12 (9 points)

1. Create `game.scores` with the columns `player_id`, `score` and `sign`, a CollapsingMergeTree sorted by `player_id`. Load `lab3.scores_monday` as the first states.
2. `lab3.scores_tuesday` is a full new snapshot. Most scores did not change, and some players are new. Bring `game.scores` up to date using inserts only, writing rows **only** for players who are new or whose score changed.
3. Create a view `game.v_score_summary` over `game.scores` that returns one row, correct even before background merges. Columns: `players` (number of players), `total_score` (sum of current scores).
