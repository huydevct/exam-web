# Lời giải đề 9: Social network

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 9 <task>`.

## Task 1: Kiểu dữ liệu cho hồ sơ người dùng

```sql
CREATE DATABASE IF NOT EXISTS social;
CREATE TABLE social.users
(
    user_id      UInt32,
    handle       String,
    birth_date   Date32,
    lang         LowCardinality(String),
    followers    UInt32,
    is_verified  Bool,
    signed_up_at DateTime
)
ENGINE = MergeTree
ORDER BY user_id;

INSERT INTO social.users SELECT * FROM file('social_users.csv', 'CSVWithNames',
    'user_id UInt32, handle String, birth_date Date32, lang String, followers UInt32, is_verified Bool, signed_up_at DateTime');
```

**Vì sao**
- `Date` chỉ bắt đầu từ 1970-01-01. Ngày sinh năm 1935 cần `Date32`, bắt đầu từ 1900-01-01.
- `UInt32` chứa tới khoảng 4,29 tỷ, đủ cho 100 triệu user và 600 triệu follower.
- Khi đọc file text, `Bool` hiểu được `yes` và `no`, không chỉ `true` và `false`.

**Lỗi hay gặp:** dùng `Date` cho ngày sinh. Dữ liệu trước 1970 bị ghi sai mà không có cảnh báo nào.

Docs: https://clickhouse.com/docs/sql-reference/data-types/date32

## Task 2: TSV nén gzip, một cột chứa danh sách

```sql
CREATE TABLE social.posts
(
    post_id   UInt32,
    author_id UInt32,
    body      String,
    chars     UInt16,
    tags      Array(String),
    posted_at DateTime
)
ENGINE = MergeTree
ORDER BY post_id;

INSERT INTO social.posts
SELECT
    post_id,
    author_id,
    body,
    lengthUTF8(body),
    if(tags = '', [], splitByChar('|', tags)),
    posted_at
FROM s3('http://s3:9000/exam/social/posts.tsv.gz', 'examuser', 'exampass123', 'TSVWithNames',
        'post_id UInt32, author_id UInt32, body String, tags String, posted_at DateTime');
```

**Vì sao**
- `length` đếm **byte**, `lengthUTF8` đếm ký tự. Chữ có dấu tiếng Việt chiếm nhiều hơn 1 byte.
- Đuôi `.gz` là đủ để ClickHouse tự giải nén.
- Trong TSV, tab và xuống dòng bên trong `body` được viết là `\t` và `\n`. ClickHouse tự đổi lại khi đọc.

**Lỗi hay gặp:** `splitByChar('|', '')` trả về `['']`, một mảng có một phần tử rỗng, không phải mảng rỗng.

**Cách khác:** `arrayFilter(x -> x != '', splitByChar('|', tags))`.

Docs: https://clickhouse.com/docs/sql-reference/functions/splitting-merging-functions

## Task 3: Tách mảng trong JSON thành nhiều dòng

```sql
CREATE TABLE social.mentions
(
    received_at  DateTime,
    post_id      UInt32,
    author_id    UInt32,
    lang         LowCardinality(String),
    mentioned_id UInt32
)
ENGINE = MergeTree
ORDER BY (mentioned_id, received_at);

INSERT INTO social.mentions
SELECT
    received_at,
    JSONExtractUInt(payload, 'post'),
    JSONExtractUInt(payload, 'author', 'id'),
    lower(JSONExtractString(payload, 'author', 'lang')),
    arrayJoin(JSONExtract(payload, 'mentions', 'Array(UInt32)'))
FROM lab9.raw_events;
```

**Vì sao**
- `JSONExtract` với kiểu `Array(UInt32)` trả về một mảng thật. Trường lồng nhau thì truyền lần lượt từng tên: `'author', 'id'`.
- `arrayJoin` biến một dòng thành nhiều dòng, mỗi phần tử một dòng, các cột khác được lặp lại. Mảng rỗng thì không ra dòng nào, đúng như đề yêu cầu.

**Lỗi hay gặp:** dùng `LEFT ARRAY JOIN`: bài viết không nhắc tới ai vẫn ra một dòng với `mentioned_id = 0`.

**Cách khác**

```sql example
SELECT received_at, JSONExtractUInt(payload, 'post') AS post_id, m
FROM lab9.raw_events
ARRAY JOIN JSONExtract(payload, 'mentions', 'Array(UInt32)') AS m;
```

Docs: https://clickhouse.com/docs/sql-reference/functions/array-join

## Task 4: Primary key không bắt đầu bằng thời gian

```sql
CREATE TABLE social.feed_events
(
    ts           DateTime,
    community_id UInt16,
    user_id      UInt32,
    action       LowCardinality(String),
    duration_ms  UInt32
)
ENGINE = MergeTree
ORDER BY (community_id, user_id, ts);

INSERT INTO social.feed_events SELECT * FROM lab9.feed_events;
```

**Vì sao**
- Cột so sánh bằng đứng trước, cột lọc theo khoảng đứng sau. `community_id` có trong cả hai query nên đứng đầu, rồi tới `user_id` cho query B.
- Khoảng thời gian ở đây chiếm khoảng hai phần ba dữ liệu, nên tự nó lọc rất ít.

**Lỗi hay gặp**
- `ORDER BY (ts, community_id, user_id)`: `ts` gần như dòng nào cũng khác, các cột đứng sau không còn tác dụng. Cả hai query đọc khoảng hai phần ba bảng.
- `ORDER BY (community_id, ts, user_id)`: query A nhanh hơn một chút, nhưng query B chạy thường xuyên lại phải đọc mọi user của community trong khoảng thời gian đó.

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

## Task 5: Tách và đếm hashtag

```sql
CREATE VIEW social.v_top_hashtags AS
SELECT
    hashtag,
    count()            AS uses,
    uniqExact(post_id) AS posts
FROM
(
    SELECT post_id, arrayJoin(extractAll(lower(body), '#[a-z0-9_]+')) AS hashtag
    FROM lab9.posts
)
GROUP BY hashtag
ORDER BY uses DESC, hashtag
LIMIT 10;
```

**Vì sao**
- `extractAll` trả về mọi đoạn khớp với regex dưới dạng mảng. `lower` trước để gộp `#Travel` và `#travel`.
- Dấu `+` yêu cầu ít nhất một ký tự, nên `C# today` và `#` đứng một mình không được tính.
- Một bài có thể dùng cùng hashtag hai lần, nên `uses` và `posts` khác nhau.

**Lỗi hay gặp:** `splitByChar(' ', body)` rồi lọc từ bắt đầu bằng `#`: dấu câu dính theo (`#food!`), và hai hashtag viết liền nhau (`#food#cats`) không được tách ra.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-search-functions

## Task 6: Top 3 phòng mỗi 4 giờ, dạng mảng

```sql
CREATE VIEW social.v_busy_rooms AS
SELECT
    bucket,
    sum(n) AS messages,
    arrayMap(x -> x.2, arraySlice(arraySort(x -> (-toInt64(x.1), x.2), groupArray((n, room_id))), 1, 3)) AS top_rooms
FROM
(
    SELECT toStartOfInterval(sent_at, INTERVAL 4 HOUR) AS bucket, room_id, count() AS n
    FROM lab9.messages
    WHERE sent_at >= '2025-03-10' AND sent_at < '2025-03-12'
    GROUP BY bucket, room_id
)
GROUP BY bucket
ORDER BY bucket;
```

**Vì sao**
- Đếm theo `(bucket, room_id)` trước, rồi gom các phòng của mỗi bucket thành mảng.
- `arraySort` với khoá `(-n, room_id)` xếp số tin nhắn giảm dần, bằng nhau thì `room_id` nhỏ trước. `arraySlice` lấy 3 phần tử đầu, `arrayMap` chỉ giữ lại `room_id`.

**Lỗi hay gặp**
- `topK(3)(room_id)`: thuật toán gần đúng, và không cho chọn cách phá hoà.
- `groupArray(3)(room_id)` khi chưa sắp xếp: thứ tự phần tử trong `groupArray` không được đảm bảo.

**Cách khác:** trong subquery thêm `ORDER BY bucket, n DESC, room_id LIMIT 3 BY bucket`. Khi đó phải tính `messages` riêng, vì các phòng còn lại đã bị cắt.

Docs: https://clickhouse.com/docs/sql-reference/functions/array-functions

## Task 7: Retention sau 7 ngày

```sql
CREATE VIEW social.v_retention AS
SELECT
    cohort_day,
    count()                                                                     AS users,
    countIf(has(days, cohort_day + 7))                                          AS day_7,
    countIf(arrayExists(d -> d BETWEEN cohort_day + 1 AND cohort_day + 7, days)) AS week_1
FROM
(
    SELECT
        user_id,
        toDate(min(ts))             AS cohort_day,
        groupUniqArray(toDate(ts))  AS days
    FROM lab9.activity
    GROUP BY user_id
)
WHERE cohort_day BETWEEN '2025-03-01' AND '2025-03-14'
GROUP BY cohort_day
ORDER BY cohort_day;
```

**Vì sao**
- Trước hết mỗi user thành một dòng: ngày đầu tiên, và tập các ngày có hoạt động. Sau đó đếm theo cohort.
- Cộng số vào `Date` là cộng số ngày.

**Lỗi hay gặp**
- Lọc `ts <= '2025-03-14'` ngay trong subquery: mất luôn hoạt động ở ngày 7 của các cohort sau.
- So sánh `ts` với `min(ts) + INTERVAL 7 DAY`: ngày 7 là một ngày trên lịch, không phải đúng 168 giờ sau.

**Cách khác:** hàm `retention(toDate(ts) = '2025-03-01', toDate(ts) = '2025-03-08')`, nhưng mỗi lần chỉ tính được cho một cohort có ngày cố định.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/grouparray

## Task 8: Dictionary phân cấp

```sql
CREATE DICTIONARY social.dict_topics
(
    topic_id  UInt64,
    parent_id UInt64 HIERARCHICAL,
    name      String
)
PRIMARY KEY topic_id
SOURCE(CLICKHOUSE(DB 'lab9' TABLE 'topics'))
LAYOUT(HASHED())
LIFETIME(300);

CREATE VIEW social.v_root_topics AS
SELECT
    dictGet('social.dict_topics', 'name', dictGetHierarchy('social.dict_topics', topic_id)[-1]) AS topic,
    count() AS posts
FROM lab9.topic_posts
GROUP BY topic;
```

**Vì sao**
- `HIERARCHICAL` đánh dấu cột chứa key của cha. Nhờ đó `dictGetHierarchy` trả về cả đường đi, từ chính topic tới gốc, ví dụ `[300, 40, 5]`.
- Chỉ số `-1` lấy phần tử cuối của mảng, tức là topic gốc. Với topic đã là gốc thì mảng chỉ có một phần tử, vẫn đúng.

**Lỗi hay gặp:** chỉ lấy cha một lần bằng `dictGet(..., 'parent_id', topic_id)`: sai với topic ở tầng 3, và topic gốc thì ra `0`.

**Liên quan:** `dictIsIn('social.dict_topics', a, b)` cho biết `a` có nằm dưới `b` hay không.

Docs: https://clickhouse.com/docs/sql-reference/functions/ext-dict-functions

## Task 9: Hồ sơ mới nhất với argMaxState

```sql
CREATE TABLE social.profile_latest
(
    user_id     UInt32,
    avatar      AggregateFunction(argMax, String, DateTime),
    headline    AggregateFunction(argMax, String, DateTime),
    changes     SimpleAggregateFunction(sum, UInt64),
    last_change SimpleAggregateFunction(max, DateTime)
)
ENGINE = AggregatingMergeTree
ORDER BY user_id;

CREATE MATERIALIZED VIEW social.mv_profile_latest TO social.profile_latest AS
SELECT
    user_id,
    argMaxState(avatar, ts)   AS avatar,
    argMaxState(headline, ts) AS headline,
    count()                   AS changes,
    max(ts)                   AS last_change
FROM lab9.profile_updates
GROUP BY user_id;

INSERT INTO social.profile_latest
SELECT user_id, argMaxState(avatar, ts), argMaxState(headline, ts), count(), max(ts)
FROM lab9.profile_updates
GROUP BY user_id;

INSERT INTO lab9.profile_updates SELECT * FROM lab9.profile_updates_new;

CREATE VIEW social.v_profile_latest AS
SELECT
    user_id,
    argMaxMerge(avatar)   AS avatar,
    argMaxMerge(headline) AS headline,
    sum(changes)          AS changes,
    max(last_change)      AS last_change
FROM social.profile_latest
GROUP BY user_id;
```

**Vì sao**
- State của `argMax` giữ cả giá trị lẫn `ts` của nó. Nhờ vậy khi gộp hai state, dòng có `ts` lớn hơn thắng, dù nó tới trước hay sau.
- `count()` của từng lô được cộng lại bằng `SimpleAggregateFunction(sum, UInt64)`.

**Lỗi hay gặp**
- Lưu `argMax(avatar, ts)` thành `String` thường: đã mất `ts` nên không biết dòng nào mới hơn.
- Dùng `anyLast`: phụ thuộc thứ tự insert, nên dữ liệu tới trễ đè lên dữ liệu mới.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/aggregatingmergetree

## Task 10: Xoá theo từ nguyên vẹn

```sql
DELETE FROM lab9.comments
WHERE hasTokenCaseInsensitive(body, 'spam');
```

**Vì sao**
- `hasToken` tìm một **từ**: hai bên phải là đầu hoặc cuối chuỗi, hoặc một ký tự không phải chữ và số. Vì vậy `spammer` và `antispam` không khớp.
- Bản có `CaseInsensitive` bắt được cả `SPAM` và `Spam`.

**Lỗi hay gặp:** `body ILIKE '%spam%'` hoặc `positionCaseInsensitive`: tìm chuỗi con nên xoá nhầm `spammer`, `antispam` và `Spamming`.

**Cách khác:** `match(body, '(?i)\\bspam\\b')`, trong đó `\b` là ranh giới từ.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-search-functions

## Task 11: Hai skipping index, một cột giảm dần

```sql
ALTER TABLE lab9.archive ADD INDEX idx_app app TYPE set(20) GRANULARITY 1;
ALTER TABLE lab9.archive ADD INDEX idx_edited edited_at TYPE minmax GRANULARITY 1;

ALTER TABLE lab9.archive MATERIALIZE INDEX idx_app SETTINGS mutations_sync = 1;
ALTER TABLE lab9.archive MATERIALIZE INDEX idx_edited SETTINGS mutations_sync = 1;
```

**Vì sao**
- Tham số của `set(N)` là số giá trị khác nhau tối đa được lưu cho mỗi khối. Mỗi granule có tối đa 12 app nên `N` từ 12 trở lên là đủ. `set(0)` nghĩa là không giới hạn.
- `minmax` không cần cột phải tăng. Chỉ cần mỗi khối có một khoảng giá trị hẹp, nên cột giảm dần theo khoá sắp xếp cũng dùng tốt.

**Lỗi hay gặp**
- `set(3)`: khối nào có nhiều hơn 3 giá trị thì index không lưu gì cho khối đó, và khối luôn bị đọc. Không có cảnh báo nào, phải tự kiểm tra bằng `EXPLAIN indexes = 1`.
- `minmax` cho `app`: mỗi khối có vài app nằm rải rác, khoảng min-max dễ bao trùm cả giá trị không có trong khối.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 12: Like và unlike với CollapsingMergeTree

```sql
CREATE TABLE social.likes
(
    post_id UInt32,
    user_id UInt32,
    sign    Int8
)
ENGINE = CollapsingMergeTree(sign)
ORDER BY (post_id, user_id);

INSERT INTO social.likes
SELECT post_id, user_id, if(action = 'like', 1, -1) FROM lab9.like_events;

INSERT INTO social.likes
SELECT post_id, user_id, if(action = 'like', 1, -1) FROM lab9.like_events_late;

CREATE VIEW social.v_post_likes AS
SELECT post_id, sum(sign) AS likes
FROM social.likes
GROUP BY post_id
HAVING likes > 0;
```

**Vì sao**
- Mỗi like là `+1`, mỗi unlike là `-1`, nên `sum(sign)` luôn là số like hiện tại, dù cặp dòng đã bị gộp hay chưa.
- `HAVING likes > 0` cần thiết: trước khi merge, bài đã mất hết like vẫn còn các dòng `+1` và `-1` trong bảng, nên vẫn ra một dòng với tổng bằng 0.

**Lỗi hay gặp:** dùng `count()`: đếm cả like đã huỷ lẫn dòng huỷ. Kết quả thay đổi theo từng lần merge, nên có lúc trông như đúng.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree
