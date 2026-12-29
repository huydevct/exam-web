# Lời giải đề 3: Online games

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 3 <task>`.

## Task 1: CSV với dấu phân cách lạ

```sql
CREATE DATABASE IF NOT EXISTS game;
CREATE TABLE game.players
(
    player_id     UInt32,
    nickname      String,
    country       LowCardinality(String),
    level         UInt8,
    is_vip        Bool,
    registered_at DateTime
)
ENGINE = MergeTree
ORDER BY player_id;

INSERT INTO game.players
SELECT * FROM file('players.csv', 'CSVWithNames',
    'player_id UInt32, nickname String, country String, level UInt8, is_vip Bool, registered_at DateTime')
SETTINGS format_csv_delimiter = ';';
```

**Vì sao**
- `format_csv_delimiter` đổi dấu phân cách. Với `clickhouse-client` có thể chạy `SET format_csv_delimiter = ';'` rồi `INSERT ... FROM INFILE`.
- `UInt32` chứa tới khoảng 4,29 tỷ, `UInt8` tới 255. `DateTime` chính xác tới giây, không cần `DateTime64`.

**Lỗi hay gặp:** nickname có chứa dấu `;` nhưng nằm trong ngoặc kép nên vẫn là một cột. Tự cắt chuỗi bằng `splitByChar` sẽ hỏng ở đây.

Docs: https://clickhouse.com/docs/integrations/data-formats/csv-tsv

## Task 2: File nén từ S3

```sql
CREATE TABLE game.purchases
(
    purchase_id UInt32,
    player_id   UInt32,
    amount      Decimal(12, 2),
    currency    LowCardinality(String),
    bought_at   DateTime
)
ENGINE = MergeTree
ORDER BY (player_id, bought_at);

INSERT INTO game.purchases
SELECT
    purchase_id,
    player_id,
    toDecimal64(amount_cents, 2) / 100,
    upper(currency),
    toDateTime(bought_at)
FROM s3('http://s3:9000/exam/game/purchases.tsv.gz', 'examuser', 'exampass123', 'TSVWithNames')
WHERE result != 'failed';
```

**Vì sao**
- ClickHouse tự nhận ra nén gzip từ đuôi `.gz`.
- Đổi sang `Decimal` trước rồi mới chia thì phép tính chính xác, không qua float.
- `toDateTime` nhận số giây Unix.

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

## Task 3: Primary key cho ba query

```sql
CREATE TABLE game.events
(
    ts         DateTime,
    game_id    UInt16,
    event_name LowCardinality(String),
    player_id  UInt32,
    value      UInt32
)
ENGINE = MergeTree
ORDER BY (game_id, event_name, player_id, ts);

INSERT INTO game.events SELECT * FROM lab3.game_events;
```

**Vì sao**
- Ba query lọc theo các tiền tố lồng nhau: `game_id`, rồi `game_id, event_name`, rồi thêm `player_id`. Key đi đúng thứ tự đó thì phục vụ được cả ba.
- Điều kiện `value > 10` ở query A lấy gần hết dữ liệu, nên không đáng đưa vào key.

**Lỗi hay gặp:** `ORDER BY (game_id, player_id, event_name)`: query B phải đọc gần như toàn bộ dữ liệu của game đó.

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

## Task 4: Lightweight delete với subquery

```sql
DELETE FROM lab3.guild_chat
WHERE player_id IN (SELECT player_id FROM lab3.banned);
```

**Vì sao**
- `DELETE FROM` nhận được subquery trong `WHERE`, nhưng không có cú pháp `DELETE ... JOIN`.

**Lỗi hay gặp:** dùng `ALTER TABLE ... DELETE WHERE`. Kết quả giống nhau nhưng đó là mutation nặng, ghi lại cả part, và đề yêu cầu lightweight.

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

## Task 5: Tìm nhiều từ khoá theo tuần

```sql
CREATE VIEW game.v_cheat_reports AS
SELECT
    toMonday(created_at) AS week,
    count()              AS reports,
    uniqExact(player_id) AS players
FROM lab3.reports
WHERE multiSearchAnyCaseInsensitive(message, ['cheat', 'hack', 'bot'])
GROUP BY week
ORDER BY week;
```

**Vì sao**
- `multiSearchAnyCaseInsensitive` tìm nhiều chuỗi trong một lượt, gọn hơn ba lần `ILIKE` nối bằng `OR` (cách đó vẫn đúng).

**Lỗi hay gặp:** `toStartOfWeek(created_at)` mặc định bắt đầu từ **Chủ nhật**. Muốn thứ Hai thì dùng `toStartOfWeek(created_at, 1)` hoặc `toMonday`.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-search-functions

## Task 6: Doanh thu ngày và luỹ kế

```sql
CREATE VIEW game.v_daily_revenue AS
SELECT
    day,
    revenue,
    payers,
    sum(revenue) OVER (ORDER BY day) AS running_total
FROM
(
    SELECT toDate(paid_at) AS day, sum(amount) AS revenue, uniqExact(player_id) AS payers
    FROM lab3.revenue
    GROUP BY day
)
ORDER BY day;
```

**Vì sao**
- Gom theo ngày trước trong subquery, rồi dùng window function để cộng dồn.
- Có `ORDER BY` trong `OVER` thì khung mặc định là từ dòng đầu tới dòng hiện tại.

**Lỗi hay gặp:** thiếu `ORDER BY` trong `OVER ()`, khi đó dòng nào cũng ra tổng của cả bảng.

Docs: https://clickhouse.com/docs/sql-reference/window-functions

## Task 7: Dictionary từ file

```sql
CREATE DICTIONARY game.dict_items
(
    item_id   UInt64,
    item_name String,
    rarity    String DEFAULT 'unknown'
)
PRIMARY KEY item_id
SOURCE(FILE(PATH '/var/lib/clickhouse/user_files/items.csv' FORMAT 'CSVWithNames'))
LAYOUT(FLAT())
LIFETIME(300);

CREATE VIEW game.v_rarity_revenue AS
SELECT
    dictGet('game.dict_items', 'rarity', item_id) AS rarity,
    sum(price) AS revenue,
    count()    AS sales
FROM lab3.item_sales
GROUP BY rarity;
```

**Vì sao**
- Dictionary tạo bằng SQL chỉ được đọc file trong thư mục `user_files`.
- `FLAT` lưu dạng mảng theo key, nhanh nhất khi key nhỏ như ở đây.

**Cách khác** thay cho `DEFAULT`: `dictGetOrDefault('game.dict_items', 'rarity', item_id, 'unknown')`.

Docs: https://clickhouse.com/docs/sql-reference/statements/create/dictionary

## Task 8: Materialized view với nhiều state

```sql
CREATE TABLE game.match_stats
(
    game_id      UInt16,
    day          Date,
    players      AggregateFunction(uniqExact, UInt32),
    avg_duration AggregateFunction(avg, UInt32),
    top_score    SimpleAggregateFunction(max, UInt32)
)
ENGINE = AggregatingMergeTree
ORDER BY (game_id, day);

CREATE MATERIALIZED VIEW game.mv_match_stats TO game.match_stats AS
SELECT
    game_id,
    toDate(ended_at)          AS day,
    uniqExactState(player_id) AS players,
    avgState(duration_s)      AS avg_duration,
    max(score)                AS top_score
FROM lab3.matches
GROUP BY game_id, day;

INSERT INTO game.match_stats
SELECT game_id, toDate(ended_at) AS day, uniqExactState(player_id), avgState(duration_s), max(score)
FROM lab3.matches
GROUP BY game_id, day;

INSERT INTO lab3.matches SELECT * FROM lab3.matches_new;

CREATE VIEW game.v_match_stats AS
SELECT
    game_id,
    day,
    uniqExactMerge(players)  AS players,
    avgMerge(avg_duration)   AS avg_duration,
    max(top_score)           AS top_score
FROM game.match_stats
GROUP BY game_id, day;
```

**Vì sao**
- `max`, `min`, `sum`, `any` có kết quả trung gian giống kết quả cuối, nên dùng được `SimpleAggregateFunction`: ghi và đọc bằng hàm thường, gọn hơn.
- `avg` và `uniqExact` bắt buộc phải lưu state: trung bình của các trung bình là sai, và cộng số người của từng lô sẽ đếm trùng.

**Lỗi hay gặp:** kiểu trong `AggregateFunction(avg, UInt32)` phải trùng kiểu cột nguồn, lệch là báo lỗi lúc insert hoặc lúc tạo view.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/aggregatingmergetree

## Task 9: Projection có aggregate

```sql
ALTER TABLE lab3.transactions
    ADD PROJECTION p_game_day
    (
        SELECT game_id, toDate(ts), sum(amount), count()
        GROUP BY game_id, toDate(ts)
    );

ALTER TABLE lab3.transactions
    MATERIALIZE PROJECTION p_game_day SETTINGS mutations_sync = 1;
```

**Vì sao**
- Có `GROUP BY` thì projection lưu sẵn kết quả aggregate, giống một materialized view đi kèm bảng.
- Khác materialized view ở chỗ: không cần đổi query, ClickHouse tự dùng, và luôn khớp với bảng gốc.

**Lỗi hay gặp:** biểu thức trong projection phải khớp với query. Projection dùng `toStartOfDay(ts)` thì query dùng `toDate(ts)` không hưởng được.

Docs: https://clickhouse.com/docs/sql-reference/statements/alter/projection

## Task 10: Chọn đúng loại skipping index

```sql
ALTER TABLE lab3.sessions ADD INDEX idx_started started_at TYPE minmax GRANULARITY 1;
ALTER TABLE lab3.sessions ADD INDEX idx_server server TYPE set(100) GRANULARITY 1;

ALTER TABLE lab3.sessions MATERIALIZE INDEX idx_started SETTINGS mutations_sync = 1;
ALTER TABLE lab3.sessions MATERIALIZE INDEX idx_server SETTINGS mutations_sync = 1;
```

**Vì sao**
- `started_at` tăng gần cùng nhịp với khoá sắp xếp, mỗi khối có khoảng min-max hẹp: `minmax` là hợp nhất và gần như không tốn chỗ.
- `server` không có thứ tự ý nghĩa, nhưng mỗi khối chỉ có vài giá trị: `set` lọc chính xác theo từng giá trị.
- Nếu giá trị rải đều khắp mọi khối thì cả hai loại đều vô dụng.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 11: ReplacingMergeTree có cờ xoá

```sql
CREATE TABLE game.profiles
(
    player_id  UInt32,
    nickname   String,
    level      UInt16,
    version    UInt64,
    is_deleted UInt8
)
ENGINE = ReplacingMergeTree(version, is_deleted)
ORDER BY player_id;

INSERT INTO game.profiles SELECT * FROM lab3.player_changes;

CREATE VIEW game.v_profiles AS
SELECT player_id, nickname, level
FROM game.profiles FINAL;
```

**Vì sao**
- Tham số thứ hai là cờ xoá (`UInt8`, 1 là xoá). `FINAL` giữ dòng version cao nhất rồi bỏ luôn dòng đó nếu cờ bằng 1.

**Lỗi hay gặp:** không dùng `FINAL` mà viết `WHERE is_deleted = 0`: dòng xoá bị lọc mất, phiên bản cũ hơn hiện ra và player đã xoá "sống lại". Dùng `argMax` cũng vậy: phải lọc bằng `HAVING argMax(is_deleted, version) = 0`, không được lọc bằng `WHERE`.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree

## Task 12: Cập nhật theo snapshot với CollapsingMergeTree

```sql
CREATE TABLE game.scores
(
    player_id UInt32,
    score     UInt32,
    sign      Int8
)
ENGINE = CollapsingMergeTree(sign)
ORDER BY player_id;

INSERT INTO game.scores SELECT player_id, score, 1 FROM lab3.scores_monday;

-- 1) huỷ dòng cũ của player có điểm thay đổi
INSERT INTO game.scores
SELECT old.player_id, old.score, -1
FROM lab3.scores_monday AS old
INNER JOIN lab3.scores_tuesday AS new ON new.player_id = old.player_id
WHERE new.score != old.score;

-- 2) ghi điểm mới của player thay đổi, và player mới
INSERT INTO game.scores
SELECT player_id, score, 1
FROM lab3.scores_tuesday
WHERE (player_id, score) NOT IN (SELECT player_id, score FROM lab3.scores_monday);

CREATE VIEW game.v_score_summary AS
SELECT sum(sign) AS players, sum(toInt64(score) * sign) AS total_score
FROM game.scores;
```

**Vì sao**
- `sum(sign)` là số dòng còn hiệu lực, `sum(score * sign)` là tổng đã trừ phần bị huỷ. Cả hai đúng dù merge hay chưa, và không cần `FINAL`.
- `(player_id, score) NOT IN (...)` bắt được cả player mới lẫn player đổi điểm.

**Lỗi hay gặp:** dùng `count()` hoặc `sum(score)`: chúng đếm cả dòng đã huỷ.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree
