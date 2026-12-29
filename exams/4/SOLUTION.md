# Lời giải đề 4: Music streaming

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 4 <task>`.

## Task 1: CSV không có header, kiểu số nhỏ nhất

```sql
CREATE DATABASE IF NOT EXISTS music;
CREATE TABLE music.artists
(
    artist_id  UInt32,
    name       String,
    country    LowCardinality(String),
    debut_year UInt16,
    chart_move Int8,
    followers  UInt32
)
ENGINE = MergeTree
ORDER BY artist_id;

INSERT INTO music.artists
SELECT * FROM file('music_artists.csv', 'CSV',
    'artist_id UInt32, name String, country String, debut_year UInt16, chart_move Int8, followers UInt32');
```

**Vì sao**
- File không có header nên dùng `CSV`, cột được ghép theo **thứ tự**. `CSVWithNames` sẽ nuốt mất dòng dữ liệu đầu tiên.
- `Int8` chứa từ -128 tới 127, vừa đủ cho `chart_move` có số âm. `UInt16` tới 65.535, đủ cho năm.
- 5 triệu và 300 triệu đều vượt `UInt16` nhưng còn xa giới hạn khoảng 4,29 tỷ của `UInt32`.

**Lỗi hay gặp:** chọn `UInt8` cho `chart_move` vì thấy "tới 100". Kiểu không dấu không chứa được số âm.

**Cách khác:** nếu không ghi schema, ClickHouse đặt tên cột là `c1`, `c2`, ... và tự đoán kiểu. Xem nhanh bằng:

```sql example
DESCRIBE file('music_artists.csv', 'CSV');
```

Docs: https://clickhouse.com/docs/sql-reference/data-types/int-uint

## Task 2: Tách chuỗi thành mảng

```sql
CREATE TABLE music.tracks
(
    track_id   UInt32,
    title      String,
    duration_s UInt16,
    tags       Array(String)
)
ENGINE = MergeTree
ORDER BY track_id;

INSERT INTO music.tracks
SELECT
    track_id,
    title,
    toUInt16(splitByChar(':', duration)[1]) * 60 + toUInt16(splitByChar(':', duration)[2]) AS duration_s,
    if(tags = '', [], splitByChar('|', lower(tags))) AS tag_list
FROM file('music_tracks.tsv', 'TSVWithNames',
    'track_id UInt32, title String, duration String, tags String');

CREATE VIEW music.v_tag_stats AS
SELECT
    tag,
    count()                   AS tracks,
    round(avg(duration_s), 1) AS avg_duration
FROM music.tracks
ARRAY JOIN tags AS tag
GROUP BY tag
ORDER BY tag;
```

**Vì sao**
- `splitByChar('|', '')` trả về `['']`, tức mảng có **một** chuỗi rỗng, không phải mảng rỗng. Vì vậy phải xử lý riêng trường hợp `tags = ''`.
- `ARRAY JOIN` (hay hàm `arrayJoin`) biến mỗi phần tử của mảng thành một dòng. Dòng có mảng rỗng tự biến mất, đúng yêu cầu.
- Mảng trong ClickHouse đánh số từ 1, nên phần phút là `[1]`, phần giây là `[2]`.

**Lỗi hay gặp:** quên trường hợp rỗng, khi đó view có thêm một tag tên rỗng.

**Cách khác:** ghi kiểu `duration String` trong schema để tránh việc ClickHouse tự đoán kiểu cho `3:45`. Bỏ phần tử rỗng cũng có thể viết:

```sql example
SELECT arrayFilter(x -> x != '', splitByChar('|', lower(tags)));
```

Docs: https://clickhouse.com/docs/sql-reference/functions/array-join

## Task 3: Điều kiện bằng đứng trước, khoảng đứng sau

```sql
CREATE TABLE music.stream_log
(
    played_on Date,
    label_id  UInt16,
    country   LowCardinality(String),
    user_id   UInt32,
    ms_played UInt32
)
ENGINE = MergeTree
ORDER BY (label_id, played_on);

INSERT INTO music.stream_log SELECT * FROM lab4.stream_log;
```

**Vì sao**
- Với `(label_id, played_on)`, các dòng của label 7 nằm liền nhau và trong đó đã xếp theo ngày. Query A chỉ là **một** đoạn liên tục, vài granule.
- Với `(played_on, label_id)`, khoảng 20 ngày là 20 đoạn, và mỗi ngày lại phải đọc riêng phần của label 7. Query B còn tệ hơn: phải đụng tới cả 90 ngày.
- Quy tắc: cột lọc bằng `=` đứng trước, cột lọc theo khoảng (`BETWEEN`, `<`, `>`) đứng cuối. Thứ tự điều kiện trong `WHERE` thì không quan trọng.

**Lỗi hay gặp:**
- Đặt cột thời gian đầu tiên theo thói quen vì "đây là dữ liệu theo thời gian".
- `ORDER BY (label_id, user_id, played_on)`: `user_id` không có trong điều kiện lọc và có quá nhiều giá trị, nên `played_on` đứng sau nó gần như vô dụng.

Tự kiểm tra bằng:

```sql example
EXPLAIN indexes = 1
SELECT count() FROM music.stream_log
WHERE label_id = 7 AND played_on BETWEEN '2025-02-05' AND '2025-02-24';
```

Docs: https://clickhouse.com/docs/best-practices/choosing-a-primary-key

## Task 4: CSV từ S3, tách một cột thành hai

```sql
CREATE TABLE music.royalties
(
    payout_id UInt32,
    artist_id UInt32,
    period    Date,
    amount    Decimal(10, 2),
    currency  LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (artist_id, period);

INSERT INTO music.royalties
SELECT
    payout_id,
    artist_id,
    toDate(parseDateTime(period, '%Y%m'))           AS month,
    toDecimal64(splitByChar(' ', amount)[1], 2)     AS amount_value,
    splitByChar(' ', amount)[2]                     AS currency
FROM s3('http://s3:9000/exam/music/royalties.csv', 'examuser', 'exampass123', 'CSVWithNames',
    'payout_id UInt32, artist_id UInt32, period String, amount String')
WHERE period LIKE '2025%';
```

**Vì sao**
- `parseDateTime(chuỗi, định dạng)` đọc theo mẫu. Mẫu `%Y%m` không có ngày nên mặc định là ngày 1.
- `toDecimal64(chuỗi, 2)` đọc thẳng từ chuỗi nên không đi qua float, giữ chính xác từng xu.
- Khai báo `period String` để tự kiểm soát việc đổi kiểu.

**Lỗi hay gặp:** `toDate(202503)` với một **số** không ra tháng 3 năm 2025. Số được hiểu là số ngày hoặc số giây tính từ 1970-01-01.

**Cách khác** khi `period` là số:

```sql example
SELECT YYYYMMDDToDate(202503 * 100 + 1);
```

Docs: https://clickhouse.com/docs/sql-reference/functions/type-conversion-functions

## Task 5: Tỷ lệ theo tháng

```sql
CREATE VIEW music.v_monthly_skips AS
SELECT
    toStartOfMonth(played_at) AS month,
    count()                   AS plays,
    countIf(ms_played < 30000) AS skips,
    round(skips / plays, 4)   AS skip_share,
    round(countIf(ms_played < 30000 AND plan = 'premium') / countIf(plan = 'premium'), 4) AS premium_skip_share
FROM lab4.track_events
WHERE played_at >= '2025-01-01' AND played_at < '2026-01-01'
GROUP BY month
ORDER BY month;
```

**Vì sao**
- `countIf` đếm có điều kiện ngay trong một lần đọc, không cần nhiều subquery.
- Phép chia `/` trong ClickHouse với số nguyên luôn trả về `Float64`, nên không cần ép kiểu.
- Lọc bằng khoảng trên `played_at` rõ ràng và dùng được primary key.

**Lỗi hay gặp:**
- Mẫu số của `premium_skip_share` phải là số lượt nghe **premium**, không phải `count()`.
- Đưa `plan = 'premium'` hoặc `ms_played < 30000` vào `WHERE`: khi đó `plays` cũng bị lọc mất.
- "Less than 30,000" không gồm đúng 30.000.

**Cách khác:** `avgIf(ms_played < 30000, plan = 'premium')` cho cùng tỷ lệ, vì điều kiện trả về 0 hoặc 1.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/combinators

## Task 6: Top 3 của mỗi nhóm

```sql
CREATE VIEW music.v_top_tracks AS
SELECT genre, track_id, total AS plays
FROM
(
    SELECT genre, track_id, sum(plays) AS total
    FROM lab4.daily_plays
    GROUP BY genre, track_id
    ORDER BY genre, total DESC, track_id
    LIMIT 3 BY genre
)
ORDER BY genre, plays DESC, track_id;
```

**Vì sao**
- `LIMIT 3 BY genre` giữ 3 dòng đầu của **mỗi** `genre`, theo thứ tự của `ORDER BY`. Nó chạy sau `GROUP BY` và `ORDER BY`, trước `LIMIT` thường.
- Cộng `plays` của mọi ngày trước, rồi mới xếp hạng. `track_id` ở cuối `ORDER BY` để xử lý trường hợp bằng điểm.
- Trong subquery đặt tên `total` khác tên cột gốc `plays`. Nếu viết `sum(plays) AS plays` rồi dùng lại `plays` trong một hàm aggregate khác, ClickHouse có thể hiểu là alias và báo lỗi aggregate lồng nhau.

**Lỗi hay gặp:** `LIMIT 3` thay cho `LIMIT 3 BY genre`: chỉ còn 3 dòng cho cả kết quả.

**Cách khác:** window function `row_number() OVER (PARTITION BY genre ORDER BY total DESC, track_id)` rồi lọc `<= 3`. Dài hơn nhưng quen thuộc nếu bạn đến từ PostgreSQL hoặc MySQL 8.

Docs: https://clickhouse.com/docs/sql-reference/statements/select/limit-by

## Task 7: Dictionary nhiều thuộc tính, phân biệt rỗng và không có

```sql
CREATE DICTIONARY music.dict_artists
(
    artist_id   UInt64,
    artist_name String,
    label       String,
    country     String
)
PRIMARY KEY artist_id
SOURCE(CLICKHOUSE(DB 'lab4' TABLE 'artist_info'))
LAYOUT(HASHED())
LIFETIME(300);

CREATE VIEW music.v_label_streams AS
SELECT
    dictGetOrNull('music.dict_artists', 'label', artist_id)   AS label,
    dictGetOrNull('music.dict_artists', 'country', artist_id) AS country,
    count()                                                   AS streams
FROM lab4.artist_streams
GROUP BY label, country;
```

**Vì sao**
- `dictGetOrNull` trả về `NULL` khi **không có key**. `dictGet` trả về giá trị mặc định, với `String` là chuỗi rỗng, nên không phân biệt được "nghệ sĩ không có label" với "không biết nghệ sĩ này".
- `GROUP BY` gom các `NULL` vào cùng một nhóm, nên nghệ sĩ lạ ra đúng một dòng.

**Lỗi hay gặp:** `nullIf(dictGet(...), '')`: nghệ sĩ có trong dictionary nhưng label rỗng cũng bị biến thành `NULL`.

**Cách khác:** `if(dictHas('music.dict_artists', artist_id), dictGet(...), NULL)`. Lấy nhiều thuộc tính một lần thì truyền tuple tên, kết quả là một tuple:

```sql example
SELECT dictGet('music.dict_artists', ('label', 'country'), toUInt64(6));
```

Docs: https://clickhouse.com/docs/sql-reference/functions/ext-dict-functions

## Task 8: State theo ngày, đọc theo tháng

```sql
CREATE TABLE music.daily_listeners
(
    country   LowCardinality(String),
    day       Date,
    listeners AggregateFunction(uniqExact, UInt32),
    plays     SimpleAggregateFunction(sum, UInt64)
)
ENGINE = AggregatingMergeTree
ORDER BY (country, day);

CREATE MATERIALIZED VIEW music.mv_daily_listeners TO music.daily_listeners AS
SELECT
    country,
    toDate(played_at)       AS day,
    uniqExactState(user_id) AS listeners,
    count()                 AS plays
FROM lab4.listens
GROUP BY country, day;

INSERT INTO music.daily_listeners
SELECT country, toDate(played_at) AS day, uniqExactState(user_id), count()
FROM lab4.listens
GROUP BY country, day;

INSERT INTO lab4.listens SELECT * FROM lab4.listens_new;

CREATE VIEW music.v_monthly_listeners AS
SELECT
    country,
    toStartOfMonth(day)       AS month,
    uniqExactMerge(listeners) AS listeners,
    sum(plays)                AS plays
FROM music.daily_listeners
GROUP BY country, month;
```

**Vì sao**
- State của `uniqExact` giữ **tập hợp** user, nên gộp các ngày thành tháng vẫn loại được người trùng. Một bảng chi tiết theo ngày trả lời được cả tuần, tháng, quý.
- `plays` là tổng nên cộng tiếp được, dùng `SimpleAggregateFunction(sum, UInt64)` cho gọn. `count()` trả về `UInt64` nên khớp kiểu.

**Lỗi hay gặp:**
- Lưu số người mỗi ngày rồi `sum` lên tháng: ai nghe 10 ngày sẽ bị đếm 10 lần.
- Quên nạp dữ liệu cũ: materialized view chỉ thấy các dòng được insert **sau** khi nó được tạo.

**Cách khác:** nếu chấp nhận gần đúng thì `uniqState` / `uniqMerge` nhỏ và nhanh hơn nhiều. Đề yêu cầu chính xác nên dùng `uniqExact`.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/combinators

## Task 9: Set index trên một biểu thức

```sql
ALTER TABLE lab4.page_visits
    ADD INDEX idx_domain domain(referrer) TYPE set(100) GRANULARITY 1;

ALTER TABLE lab4.page_visits
    MATERIALIZE INDEX idx_domain SETTINGS mutations_sync = 1;
```

**Vì sao**
- Index có thể đặt trên **biểu thức**. Mỗi khối 8192 dòng có gần 8192 URL khác nhau, nhưng chỉ có một hai domain, nên tập hợp lưu lại rất nhỏ.
- `ADD INDEX` chỉ áp dụng cho dữ liệu ghi sau đó. `MATERIALIZE INDEX` xây index cho dữ liệu đã có.

**Lỗi hay gặp:**
- `INDEX idx_domain referrer TYPE set(100)`: khối nào cũng có hơn 100 URL khác nhau, vượt giới hạn thì index không lưu gì cho khối đó và không bỏ qua được gì.
- Biểu thức trong query phải giống biểu thức của index. Query dùng `referrer LIKE '%radio3.example%'` không hưởng được index này.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 10: Lightweight delete theo cặp cột

```sql
DELETE FROM lab4.playlist_items
WHERE (user_id, playlist_no) IN (SELECT user_id, playlist_no FROM lab4.removed_playlists);
```

**Vì sao**
- `IN` nhận tuple ở bên trái, so sánh **cả cặp** với từng dòng của subquery.
- `DELETE FROM` chỉ đánh dấu dòng đã xoá qua cột ẩn `_row_exists`, dữ liệu thật mất đi khi merge.

**Lỗi hay gặp:** `user_id IN (...) AND playlist_no IN (...)`. Hai điều kiện độc lập, nên xoá luôn playlist khác của cùng user, miễn số của nó xuất hiện ở đâu đó trong danh sách.

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

## Task 11: ReplacingMergeTree với key hai cột

```sql
CREATE TABLE music.follows
(
    user_id    UInt32,
    artist_id  UInt32,
    action     LowCardinality(String),
    changed_at DateTime64(3)
)
ENGINE = ReplacingMergeTree(changed_at)
ORDER BY (artist_id, user_id);

INSERT INTO music.follows SELECT * FROM lab4.follow_events;

CREATE VIEW music.v_followers AS
SELECT artist_id, count() AS followers
FROM music.follows FINAL
WHERE action = 'follow'
GROUP BY artist_id;
```

**Vì sao**
- Với ReplacingMergeTree, `ORDER BY` quyết định dòng nào là "cùng một bản ghi", nên phải gồm đúng `user_id` và `artist_id`. Đặt `artist_id` trước vì view gom theo nghệ sĩ.
- `changed_at` là version. Phải giữ `DateTime64(3)`: đổi sang `DateTime` thì mất phần mili giây, các thay đổi trong cùng một giây có version bằng nhau và dòng insert sau thắng, dù nó cũ hơn.
- `FINAL` loại bản cũ trước, rồi `WHERE` mới lọc trên trạng thái hiện tại.

**Lỗi hay gặp:**
- Thêm `action` vào `ORDER BY`: `follow` và `unfollow` thành hai bản ghi riêng, không bao giờ thay thế nhau.
- Lọc `action = 'follow'` trong subquery rồi mới lấy dòng mới nhất: người đã unfollow vẫn được tính.
- Bỏ `FINAL` vì thử thấy đúng. Một lần `INSERT` đã tự loại trùng trong từng khối, nhưng lần insert sau sẽ tạo part mới và số liệu sai cho tới khi merge.

**Cách khác** không cần `FINAL`:

```sql example
SELECT artist_id, countIf(last_action = 'follow') AS followers
FROM
(
    SELECT artist_id, user_id, argMax(action, changed_at) AS last_action
    FROM music.follows
    GROUP BY artist_id, user_id
)
GROUP BY artist_id;
```

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree

## Task 12: Danh sách có thứ tự, định dạng thời lượng

```sql
CREATE VIEW music.v_albums AS
SELECT
    album_id,
    count() AS tracks,
    arrayStringConcat(
        arrayMap(x -> x.2, arraySort(groupArray((track_no, title)))),
        ', ') AS track_list,
    concat(toString(intDiv(sum(duration_s), 60)), ':',
           leftPad(toString(sum(duration_s) % 60), 2, '0')) AS length
FROM lab4.album_tracks
GROUP BY album_id;
```

**Vì sao**
- `groupArray` không đảm bảo thứ tự. Gom cặp `(track_no, title)`, `arraySort` sắp tuple theo phần tử đầu, rồi `arrayMap` lấy lại `title`.
- `arrayStringConcat` nối mảng thành chuỗi. `leftPad(..., 2, '0')` thêm số 0 cho phần giây.

**Lỗi hay gặp:**
- `arraySort(groupArray(title))`: sắp theo chữ cái, không theo thứ tự bài.
- Quên `leftPad`: 9 phút 5 giây thành `9:5`.

**Cách khác:** `arraySort((t, n) -> n, groupArray(title), groupArray(track_no))` sắp mảng thứ nhất theo mảng thứ hai.

Docs: https://clickhouse.com/docs/sql-reference/functions/array-functions
