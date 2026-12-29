# Lời giải đề 7: Web analytics and ads

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 7 <task>`.

## Task 1: Khoảng giá trị số và mili giây

```sql
CREATE DATABASE IF NOT EXISTS ads;
CREATE TABLE ads.keywords
(
    keyword_id        UInt32,
    keyword           String,
    match_type        LowCardinality(String),
    bid_adjustment    Int16,
    total_impressions UInt64,
    updated_at        DateTime64(3)
)
ENGINE = MergeTree
ORDER BY keyword_id;

INSERT INTO ads.keywords
SELECT * FROM file('ads_keywords.tsv', 'TSVWithNames',
    'keyword_id UInt32, keyword String, match_type String, bid_adjustment Int16, total_impressions UInt64, updated_at DateTime64(3)');
```

**Vì sao**
- 3 tỷ vượt quá `Int32` (khoảng 2,15 tỷ) nhưng vừa `UInt32` (khoảng 4,29 tỷ). 40 tỷ thì phải dùng `UInt64`.
- Từ -90 đến 900 có số âm và vượt quá `Int8` (tối đa 127), nên là `Int16`.
- `DateTime64(3)` giữ được mili giây.

**Lỗi hay gặp:** dùng `DateTime` cho `updated_at`: phần mili giây không được lưu.

Docs: https://clickhouse.com/docs/sql-reference/data-types/int-uint

## Task 2: Tách URL và tham số UTM

```sql
CREATE TABLE ads.clicks
(
    clicked_at   DateTime,
    user_id      UInt32,
    site         LowCardinality(String),
    page         String,
    utm_source   LowCardinality(String),
    utm_campaign String
)
ENGINE = MergeTree
ORDER BY (site, clicked_at);

INSERT INTO ads.clicks
WITH lower(extractURLParameter(url, 'utm_source')) AS src
SELECT
    clicked_at,
    user_id,
    domainWithoutWWW(url),
    path(url),
    if(src = '', 'direct', src),
    decodeURLComponent(extractURLParameter(url, 'utm_campaign'))
FROM file('ads_clicks.csv', 'CSVWithNames', 'clicked_at DateTime, user_id UInt32, url String');
```

**Vì sao**
- `path` trả về đường dẫn, không kèm query string và fragment (`#reviews`).
- `extractURLParameter` trả về chuỗi rỗng khi không có tham số, không phải `NULL`. Vì vậy `ifNull` hay `coalesce` không có tác dụng ở đây.
- Giá trị lấy ra vẫn còn mã hoá, `decodeURLComponent` đổi `%20` thành dấu cách và `%26` thành `&`.

**Lỗi hay gặp:** decode cả URL trước rồi mới tách. Ký tự `%26` biến thành `&` thật, và `summer & sun` bị cắt còn `summer `.

Docs: https://clickhouse.com/docs/sql-reference/functions/url-functions

## Task 3: Cột lồng nhau trong Parquet

```sql
CREATE TABLE ads.impressions
(
    shown_at    DateTime,
    user_id     UInt32,
    os          LowCardinality(String),
    browser     LowCardinality(String),
    cost        Decimal(10, 6),
    is_viewable Bool,
    topics      Array(LowCardinality(String))
)
ENGINE = MergeTree
ORDER BY shown_at;

INSERT INTO ads.impressions
SELECT
    toDateTime(intDiv(shown_us, 1000000)),
    toUInt32(substring(visitor, 3)),
    device.os,
    device.browser,
    toDecimal64(cost_micros, 6) / 1000000,
    viewable = 'Y',
    topics
FROM s3('http://s3:9000/exam/ads/impressions.parquet', 'examuser', 'exampass123', 'Parquet');
```

**Vì sao**
- Xem cấu trúc file trước bằng `DESCRIBE s3(...)`. Struct của Parquet được đọc thành `Tuple`, lấy từng trường bằng dấu chấm: `device.os`.
- `toDateTime` nhận **giây**, nên phải chia cho 1.000.000. `intDiv` bỏ luôn phần lẻ.
- `toUInt32('00000123')` ra `123`, các số 0 ở đầu không ảnh hưởng.
- `viewable = 'Y'` cho ra 0 hoặc 1, ghi thẳng vào cột `Bool` được.

**Lỗi hay gặp:** `toDateTime(shown_us)` không chia trước: số micro giây vượt xa phạm vi của `DateTime`, thời gian sai hoàn toàn mà không có lỗi nào được báo. Tương tự, `cost_micros / 1000000` ra số thực, và khi ghi vào `Decimal` phần dư bị cắt chứ không làm tròn, nên một số dòng lệch ở chữ số cuối. Hãy đổi sang `Decimal` trước khi chia.

**Cách khác:** `fromUnixTimestamp64Micro(shown_us)` rồi đổi sang `DateTime`.

Docs: https://clickhouse.com/docs/integrations/data-formats/parquet

## Task 4: Cột ít giá trị đứng trước

```sql
CREATE TABLE ads.bids
(
    ts          DateTime,
    device      LowCardinality(String),
    country     LowCardinality(String),
    campaign_id UInt32,
    user_id     UInt64,
    price       Decimal(10, 4)
)
ENGINE = MergeTree
ORDER BY (device, country, campaign_id);

INSERT INTO ads.bids SELECT * FROM lab7.bids;
```

**Vì sao**
- Query C chỉ lọc cột thứ ba của key, nhưng vẫn bỏ qua được phần lớn bảng. Hai cột đầu chỉ có 3 x 4 = 12 tổ hợp, trong mỗi tổ hợp dữ liệu được sắp theo `campaign_id`, nên chỉ vài granule của mỗi tổ hợp có thể chứa campaign 555.
- Xếp cột ít giá trị trước thì các cột đứng sau vẫn dùng được, kể cả khi query không lọc cột đứng trước. Cách này còn giúp nén tốt hơn.

**Lỗi hay gặp**
- `(campaign_id, device, country)`: C rất nhanh, nhưng A phải đọc gần hết bảng, vì mỗi campaign đều có đủ 3 device.
- `(device, country, ts)`: A và B tốt, nhưng C đọc toàn bảng.

**Cách khác:** `(country, device, campaign_id)` cũng đạt.

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

## Task 5: CTR và chia cho 0

```sql
CREATE VIEW ads.v_campaign_ctr AS
SELECT
    campaign_id,
    countIf(event = 'impression') AS impressions,
    countIf(event = 'click')      AS clicks,
    if(impressions = 0, 0, round(clicks / impressions * 100, 2))     AS ctr,
    round(sumIf(cost, event = 'click') / nullIf(clicks, 0), 2)       AS cpc
FROM lab7.ad_events
GROUP BY campaign_id;
```

**Vì sao**
- `countIf` đếm hai loại sự kiện trong một lần đọc bảng.
- Trong ClickHouse, `/` trả về số thực và chia cho 0 **không báo lỗi**: kết quả là `inf` hoặc `nan`. Phải tự xử lý.
- `nullIf(clicks, 0)` đổi 0 thành `NULL`, và phép chia cho `NULL` ra `NULL`. Đúng ý nghĩa của `cpc` là "không có giá trị".

**Lỗi hay gặp:** chỉ dùng `ifNull(clicks / impressions, 0)`: `inf` không phải `NULL`, nên vẫn còn nguyên.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/combinators

## Task 6: Lưu state theo ngày, báo cáo theo tuần

```sql
CREATE TABLE ads.site_daily
(
    site  LowCardinality(String),
    day   Date,
    loads SimpleAggregateFunction(sum, UInt64),
    users AggregateFunction(uniqExact, UInt32),
    p95   AggregateFunction(quantileExact(0.95), UInt32)
)
ENGINE = AggregatingMergeTree
ORDER BY (site, day);

CREATE MATERIALIZED VIEW ads.mv_site_daily TO ads.site_daily AS
SELECT
    site,
    toDate(ts)                         AS day,
    count()                            AS loads,
    uniqExactState(user_id)            AS users,
    quantileExactState(0.95)(load_ms)  AS p95
FROM lab7.page_loads
GROUP BY site, day;

INSERT INTO ads.site_daily
SELECT site, toDate(ts) AS day, count(), uniqExactState(user_id), quantileExactState(0.95)(load_ms)
FROM lab7.page_loads
GROUP BY site, day;

INSERT INTO lab7.page_loads SELECT * FROM lab7.page_loads_new;

CREATE VIEW ads.v_site_weekly AS
SELECT
    site,
    toMonday(day)                   AS week,
    sum(loads)                      AS loads,
    uniqExactMerge(users)           AS users,
    quantileExactMerge(0.95)(p95)   AS p95_ms
FROM ads.site_daily
GROUP BY site, week;
```

**Vì sao**
- State có thể gộp tiếp lên mức lớn hơn: từ ngày lên tuần mà kết quả vẫn chính xác. Đây là lợi ích chính so với lưu sẵn con số cuối cùng.
- Tham số `0.95` phải có ở cả ba chỗ: kiểu cột, `quantileExactState(0.95)` và `quantileExactMerge(0.95)`.
- Số lượt tải chỉ cần `SimpleAggregateFunction(sum, UInt64)`, vì tổng của các tổng vẫn đúng.

**Lỗi hay gặp**
- Lưu số user của từng ngày rồi `sum` theo tuần: một người vào ba ngày bị đếm ba lần.
- Lấy trung bình p95 của các ngày: không phải p95 của tuần.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/combinators

## Task 7: Khung thời gian không bị thiếu

```sql
CREATE VIEW ads.v_clicks_10m AS
SELECT
    toStartOfInterval(ts, INTERVAL 10 MINUTE) AS bucket,
    count()                                   AS clicks,
    sum(cost)                                 AS cost
FROM lab7.click_stream
WHERE campaign_id = 7 AND ts >= '2025-03-05 00:00:00' AND ts < '2025-03-06 00:00:00'
GROUP BY bucket
ORDER BY bucket WITH FILL
    FROM toDateTime('2025-03-05 00:00:00')
    TO toDateTime('2025-03-06 00:00:00')
    STEP INTERVAL 10 MINUTE;
```

**Vì sao**
- `GROUP BY` chỉ tạo ra nhóm có dữ liệu. `WITH FILL` thêm các dòng còn thiếu, cột khác nhận giá trị mặc định của kiểu, ở đây là 0.
- `FROM` tính cả mốc đầu, `TO` **không** tính mốc cuối. Vì vậy `TO` là 00:00 ngày hôm sau.

**Lỗi hay gặp:** bỏ `FROM` và `TO`: chỉ lấp khoảng trống ở giữa. Campaign này không có click trước 02:00 và sau 22:00, nên hai đầu ngày vẫn thiếu.

Docs: https://clickhouse.com/docs/sql-reference/statements/select/order-by

## Task 8: Index set trên một biểu thức

```sql
ALTER TABLE lab7.bid_log ADD INDEX idx_campaign lower(campaign) TYPE set(100) GRANULARITY 1;
ALTER TABLE lab7.bid_log MATERIALIZE INDEX idx_campaign SETTINGS mutations_sync = 1;
```

**Vì sao**
- Query lọc theo `lower(campaign)`, nên index phải được tạo trên đúng biểu thức đó.
- `set(N)` lưu tối đa N giá trị khác nhau mỗi khối. Khối nào có nhiều hơn N giá trị thì không lưu gì, và index không loại được khối đó. Mỗi khối có tối đa 80 campaign nên `set(100)` là đủ.
- `set` có ích ở đây vì mỗi campaign chỉ nằm trong một đoạn ngắn của bảng.

**Lỗi hay gặp**
- Tạo index trên `campaign`: điều kiện `lower(campaign) = ...` không dùng được để loại granule như mong muốn.
- `set(10)`: index tồn tại nhưng không loại được khối nào.

**Cách khác:** `set(0)` là không giới hạn số giá trị.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 9: Ẩn campaign đã lưu trữ sau khi loại bản cũ

```sql
CREATE TABLE ads.campaigns
(
    account_id   UInt32,
    campaign_no  UInt32,
    name         String,
    status       LowCardinality(String),
    daily_budget Decimal(10, 2),
    changed_at   DateTime
)
ENGINE = ReplacingMergeTree(changed_at)
ORDER BY (account_id, campaign_no);

INSERT INTO ads.campaigns SELECT * FROM lab7.campaign_changes;

CREATE VIEW ads.v_campaigns AS
SELECT account_id, campaign_no, name, status, daily_budget
FROM ads.campaigns FINAL
WHERE status != 'archived';
```

**Vì sao**
- ReplacingMergeTree coi các dòng có cùng `ORDER BY` là một bản ghi, nên key phải là đủ cặp `(account_id, campaign_no)`.
- Khi có `FINAL`, điều kiện `WHERE` trên cột không thuộc key được áp dụng **sau** khi chọn dòng mới nhất. Campaign có bản mới nhất là `archived` vì vậy biến mất hoàn toàn.

**Lỗi hay gặp**
- Lọc trước rồi mới tìm bản mới nhất, ví dụ `argMax(...) ... WHERE status != 'archived' GROUP BY ...`: bản `archived` bị bỏ, bản cũ hơn hiện ra như đang chạy. Lỗi này có thể bị che đi khi dữ liệu vừa insert đã được gộp sẵn, nên phải đọc kỹ thứ tự lọc.
- `ORDER BY campaign_no`: campaign số 1 của mọi account bị gộp thành một.

**Cách khác:** gom nhóm và lọc bằng `HAVING`.

```sql example
SELECT account_id, campaign_no, argMax(name, changed_at), argMax(status, changed_at) AS current_status
FROM ads.campaigns
GROUP BY account_id, campaign_no
HAVING current_status != 'archived';
```

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree

## Task 10: Bổ sung cột từ dictionary khi insert

```sql
CREATE DICTIONARY ads.dict_channels
(
    source  String,
    channel String DEFAULT 'other',
    is_paid UInt8 DEFAULT 0
)
PRIMARY KEY source
SOURCE(FILE(PATH '/var/lib/clickhouse/user_files/ads_channels.csv' FORMAT 'CSV'))
LAYOUT(COMPLEX_KEY_HASHED())
LIFETIME(300);

CREATE TABLE ads.visits
(
    visited_at DateTime,
    visitor_id UInt32,
    source     LowCardinality(String),
    channel    LowCardinality(String),
    is_paid    UInt8
)
ENGINE = MergeTree
ORDER BY visited_at;

INSERT INTO ads.visits
WITH lower(utm_source) AS src
SELECT
    visited_at,
    visitor_id,
    src,
    dictGet('ads.dict_channels', 'channel', tuple(src)),
    dictGet('ads.dict_channels', 'is_paid', tuple(src))
FROM lab7.visits_raw;
```

**Vì sao**
- File không có header nên dùng format `CSV`: cột được ghép theo **thứ tự** khai báo trong dictionary. Nếu dùng `CSVWithNames`, dòng đầu (`google`) bị coi là header.
- Key kiểu `String` cần layout `COMPLEX_KEY_HASHED`. `FLAT` không dùng được cho key chuỗi. `HASHED()` thì chạy, vì ClickHouse 25.8 tự đổi sang bản complex key.
- Dictionary phân biệt hoa thường, nên phải `lower` trước khi tra.
- Ghi sẵn `channel` vào bảng thì lúc đọc không cần tra lại. Đổi lại, khi file thay đổi, các dòng cũ vẫn giữ giá trị cũ.

Docs: https://clickhouse.com/docs/sql-reference/statements/create/dictionary

## Task 11: Lightweight delete theo dải IP

```sql
DELETE FROM lab7.page_hits
WHERE isIPAddressInRange(ip, '10.20.0.0/16')
  AND hit_at < '2025-02-01 00:00:00';
```

**Vì sao**
- `isIPAddressInRange` hiểu ký hiệu CIDR, không cần tự cắt chuỗi.

**Lỗi hay gặp:** `ip LIKE '10.20%'` xoá nhầm cả `10.200.x.x`, còn `ip LIKE '%10.20.%'` xoá nhầm cả `110.20.x.x`.

**Cách khác:** `startsWith(ip, '10.20.')`, có dấu chấm ở cuối, vì `/16` trùng đúng với hai số đầu của địa chỉ.

Docs: https://clickhouse.com/docs/sql-reference/functions/ip-address-functions

## Task 12: Nguồn đầu tiên đưa user tới

```sql
CREATE VIEW ads.v_first_touch AS
SELECT
    t.source                AS source,
    count()                 AS users,
    countIf(o.orders > 0)   AS buyers,
    sum(o.revenue)          AS revenue
FROM
(
    SELECT user_id, argMin(source, touched_at) AS source
    FROM lab7.touches
    GROUP BY user_id
) AS t
LEFT JOIN
(
    SELECT user_id, count() AS orders, sum(amount) AS revenue
    FROM lab7.orders
    GROUP BY user_id
) AS o ON o.user_id = t.user_id
GROUP BY source
ORDER BY revenue DESC;
```

**Vì sao**
- `argMin(source, touched_at)` lấy nguồn của lần chạm sớm nhất, mỗi user còn đúng một dòng.
- Gom đơn hàng theo user trước khi join, nên mỗi user vẫn chỉ có một dòng và `count()` đúng là số user.
- Với `LEFT JOIN`, dòng không khớp nhận giá trị mặc định (0) chứ không phải `NULL`, trừ khi bật `join_use_nulls`.

**Lỗi hay gặp:** join thẳng `touches` với `orders` rồi mới gom: mỗi đơn hàng bị nhân lên theo số lần chạm của user.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/argmin
