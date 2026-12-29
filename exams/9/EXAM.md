# Mock Exam 9: Social network

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab9`, in local files, or in cloud storage. First run `CREATE DATABASE social;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (8 points)

The local file `social_users.csv` has a header. Create a MergeTree table `social.users` with the same columns, sorted by `user_id`, and load the file.

- `user_id` can grow to 100 million. `followers` can reach 600 million.
- `birth_date` is a calendar date. The oldest users were born in 1935.
- `lang` has few distinct values.
- `is_verified` is a boolean; the file says `yes` or `no`.
- `signed_up_at` is a point in time with a precision of one second.
- Use the smallest suitable types. No column is `Nullable`.

## Task 2 (8 points)

Load `http://s3:9000/exam/social/posts.tsv.gz` (tab separated, with header, gzip) into a MergeTree table `social.posts`. The file has the columns `post_id`, `author_id`, `body`, `tags` and `posted_at`.

| Column | Type | Content |
|---|---|---|
| `post_id`, `author_id` | `UInt32` | as in the file |
| `body` | `String` | as in the file; many texts are Vietnamese |
| `chars` | `UInt16` | the number of characters (not bytes) of `body` |
| `tags` | `Array(String)` | the file separates the tags with a vertical bar; an empty value becomes an empty array |
| `posted_at` | `DateTime` | as in the file |

## Task 3 (9 points)

`lab9.raw_events` stores posts as JSON text in `payload`. `mentions` holds the ids of the mentioned users:

```json
{"post":12,"author":{"id":77,"lang":"VI"},"mentions":[31,8,502]}
```

Create a MergeTree table `social.mentions` with **one row per mentioned user** and fill it from `lab9.raw_events`. The example gives three rows. Posts without mentions give no row.

Columns: `received_at DateTime`, `post_id UInt32`, `author_id UInt32`, `lang` (in lower case), `mentioned_id UInt32`.

## Task 4 (10 points)

Create `social.feed_events` with the same columns as `lab9.feed_events` (3 million rows, 90 days) and copy all rows into it. Every query filters on `ts`, but that alone does not make it the best first column. Choose the primary key so that both queries read as little data as possible:

```sql
-- Query A
SELECT avg(duration_ms) FROM social.feed_events
WHERE community_id = 5 AND ts >= '2025-01-20' AND ts < '2025-03-20';
-- Query B
SELECT * FROM social.feed_events
WHERE community_id = 5 AND user_id = 4321 AND ts >= '2025-01-20' AND ts < '2025-03-20';
```

There are 8 communities and 30,000 users. Query B runs far more often and must read only a few granules. Do not partition the table.

## Task 5 (7 points)

Create a view `social.v_top_hashtags` over `lab9.posts` with the 10 most used hashtags. A hashtag is `#` followed directly by one or more English letters, digits or underscores. Upper and lower case do not matter: `#Travel` and `#travel` are the same hashtag. A post can contain several hashtags, or the same one twice.

Columns: `hashtag` (in lower case, with the `#`), `uses` (number of occurrences), `posts` (number of distinct posts). Most uses first; ties: `hashtag` in alphabetical order.

## Task 6 (9 points)

Create a view `social.v_busy_rooms` over `lab9.messages` for the messages sent on 10 and 11 March 2025. Return one row per 4-hour interval (starting at 00:00, 04:00, ...), in time order.

Columns: `bucket` (start of the interval), `messages` (number of rows), `top_rooms` (an array with the `room_id` of the 3 rooms with the most messages in this interval, busiest first; ties: lower `room_id` first).

## Task 7 (8 points)

How many new users come back? In `lab9.activity`, the cohort day of a user is the day of the user's **first** activity (day 0). Day 7 is exactly 7 days later.

Create a view `social.v_retention` with one row per cohort day from 2025-03-01 to 2025-03-14 (both included). Columns: `cohort_day` (a `Date`), `users` (number of users in the cohort), `day_7` (how many of them were active on day 7), `week_1` (how many of them were active on at least one of the days 1 to 7).

## Task 8 (8 points)

`lab9.topics` is a tree: `parent_id` is the `topic_id` of the parent, and `0` marks a top-level topic.

1. Create a dictionary `social.dict_topics` on `lab9.topics` with the key `topic_id` and the attributes `parent_id` and `name`. It must know the hierarchy, so that `dictGetHierarchy` works.
2. Create a view `social.v_root_topics` that uses the dictionary to count the rows of `lab9.topic_posts` per top-level topic. Posts can belong to a topic at any level of the tree. Columns: `topic` (name of the top-level topic), `posts`.

## Task 9 (10 points)

The site shows the latest avatar and headline of each user. `lab9.profile_updates` has one row per change, and some rows arrive late. No two rows of the same user have the same `ts`.

1. Create `social.profile_latest`, an AggregatingMergeTree table sorted by `user_id`.
2. Create a materialized view `social.mv_profile_latest` that fills it from `lab9.profile_updates`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab9.profile_updates SELECT * FROM lab9.profile_updates_new;` Many of these rows are **older** than what is already there.
4. Create a view `social.v_profile_latest` over **`social.profile_latest`** with one row per user. Columns: `user_id`, `avatar` and `headline` (both from the row with the highest `ts`), `changes` (number of rows), `last_change` (highest `ts`).

## Task 10 (7 points)

Delete the comments from `lab9.comments` whose `body` contains the whole word `spam`, in any letter case. `spam, please remove` and `This is SPAM!` must go; `spammer` and `antispam` are different words, so these comments stay. Use a lightweight delete.

## Task 11 (8 points)

`lab9.archive` is sorted by `post_id`. The archive was imported with the newest posts first, so `edited_at` goes roughly **down** while `post_id` goes up. Two kinds of searches are slow:

```sql
SELECT * FROM lab9.archive WHERE app = 'app-07';
SELECT * FROM lab9.archive WHERE edited_at >= '2025-02-10 00:00:00' AND edited_at < '2025-02-11 00:00:00';
```

`app` has 60 distinct values, and any 8,192 neighbouring rows contain at most 12 of them.

Add one data skipping index for each column, named `idx_app` and `idx_edited`: one of type `set` and one of type `minmax`, each on the column it suits better. Both must make their query skip most granules, also for existing data.

## Task 12 (8 points)

Users like posts, and sometimes take the like back. In `lab9.like_events`, `action` is `like` or `unlike`; an `unlike` always takes back an earlier `like` of the same user and post.

1. Create `social.likes` with the columns `post_id`, `user_id` and `sign`, a CollapsingMergeTree sorted by `(post_id, user_id)`. A `like` becomes a row with `sign = 1`, an `unlike` a row with `sign = -1`.
2. Load `lab9.like_events`, and then, with a second INSERT, `lab9.like_events_late`.
3. Create a view `social.v_post_likes` over `social.likes` with the current number of likes per post, correct even before background merges. Posts without any remaining like do not appear. Columns: `post_id`, `likes`.
