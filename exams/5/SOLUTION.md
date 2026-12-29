# Lời giải đề 5: Ride hailing

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 5 <task>`.

## Task 1: Làm sạch file TSV nhập tay

```sql
CREATE DATABASE IF NOT EXISTS ride;
CREATE TABLE ride.drivers
(
    driver_id UInt16,
    phone     String,
    vehicle   LowCardinality(String),
    rating    Nullable(Float32),
    total_km  UInt32,
    joined    Date
)
ENGINE = MergeTree
ORDER BY driver_id;

INSERT INTO ride.drivers
SELECT
    driver_id,
    replaceRegexpAll(phone, '[^0-9]', ''),
    lower(trim(vehicle)),
    toFloat32OrNull(rating),
    toUInt32(replaceAll(total_km, ',', '')),
    toDate(parseDateTime(joined, '%d.%m.%Y'))
FROM file('ride_drivers.tsv', 'TSVWithNames',
    'driver_id UInt16, phone String, vehicle String, rating String, total_km String, joined String');
```

**Vì sao**
- Khai báo mọi cột bẩn là `String` rồi tự đổi kiểu. Nếu để ClickHouse đọc thẳng `12,345` vào `UInt32` thì sẽ báo lỗi.
- `toFloat32OrNull` trả về `NULL` cho mọi chuỗi không phải số, nên xử lý được cả `n/a` lẫn chuỗi rỗng.
- `replaceRegexpAll(..., '[^0-9]', '')` xoá mọi ký tự không phải chữ số, khỏi phải liệt kê từng dấu.
- `UInt16` chứa tới 65.535.

**Lỗi hay gặp:**
- `toFloat32OrZero(rating)`: người chưa có điểm thành điểm 0, kéo trung bình xuống.
- `replaceOne` chỉ thay lần xuất hiện **đầu tiên**.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-replace-functions

## Task 2: Lấy cột từ tên file

```sql
CREATE TABLE ride.city_trips
(
    trip_id    UInt32,
    city       LowCardinality(String),
    started_at DateTime,
    distance_m UInt32,
    fare_vnd   UInt32
)
ENGINE = MergeTree
ORDER BY (city, started_at);

INSERT INTO ride.city_trips
SELECT
    trip_id,
    splitByChar('_', _file)[2] AS city,
    started_at,
    distance_m,
    fare_vnd
FROM s3('http://s3:9000/exam/ride/trips_{hanoi,danang,saigon}_2025.csv',
        'examuser', 'exampass123', 'CSVWithNames');
```

**Vì sao**
- `{hanoi,danang,saigon}` liệt kê đúng ba file cần đọc, nên file `sandbox` không bao giờ được mở.
- `_file` là cột ảo chứa tên file của từng dòng. Tách theo `_` thì phần thứ hai là thành phố.

**Lỗi hay gặp:**
- `trips_*_2025.csv` khớp cả `sandbox`. Dùng `*` thì phải lọc thêm bằng `WHERE _file NOT LIKE '%sandbox%'`.
- `INSERT ... SELECT` ghép cột theo **thứ tự**, không theo tên. Đặt `city` sai chỗ sẽ lệch cột.

**Cách khác:** `extract(_file, 'trips_(.*)_2025')`.

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

## Task 3: Khi query nào cũng lọc theo cùng một cột

```sql
CREATE TABLE ride.trip_log
(
    requested_at DateTime,
    zone_id      UInt16,
    driver_id    UInt32,
    distance_m   UInt32,
    fare_vnd     UInt32
)
ENGINE = MergeTree
ORDER BY (driver_id, zone_id);

INSERT INTO ride.trip_log SELECT * FROM lab5.trip_log;
```

**Vì sao**
- Cả hai query đều có `driver_id = ...`. Đặt nó đầu tiên thì mọi dòng của một tài xế nằm liền nhau: khoảng 600 dòng, tức một hai granule.
- Lời khuyên "cột ít giá trị đứng trước" chỉ áp dụng khi query có lọc theo cột đó. Query A không lọc theo `zone_id`, nên với `(zone_id, driver_id)` nó phải tìm tài xế này trong **từng** zone của 40 zone.
- Query B cũng không thiệt: 600 dòng đã nằm gọn trong một hai granule rồi.

**Lỗi hay gặp:** chọn `(zone_id, driver_id)` vì chỉ nhìn query B, hoặc áp dụng quy tắc cardinality một cách máy móc.

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

## Task 4: Thời lượng chuyến đi

```sql
CREATE VIEW ride.v_city_durations AS
SELECT
    city,
    count() AS completed,
    round(avg(dateDiff('second', started_at, finished_at)) / 60, 2) AS avg_min,
    round(avgIf(dateDiff('second', started_at, finished_at), to_airport) / 60, 2) AS avg_airport_min,
    countIf(toDate(finished_at) > toDate(started_at)) AS overnight
FROM lab5.rides
WHERE status = 'completed'
GROUP BY city;
```

**Vì sao**
- `dateDiff('minute', a, b)` đếm số lần **bước qua ranh giới phút**, không phải thời lượng thật: từ 10:00:59 tới 10:01:00 được tính là 1 phút. Lấy giây rồi chia 60 mới chính xác.
- `started_at` và `finished_at` có đủ ngày giờ, nên chuyến đi qua nửa đêm không cần xử lý gì đặc biệt.
- `avgIf(x, điều_kiện)` chỉ tính trên các dòng thoả điều kiện.

**Lỗi hay gặp:** chỉ lọc `finished_at IS NOT NULL`. Chuyến bị huỷ cũng có `finished_at`, thời lượng rất ngắn, làm trung bình bị kéo xuống.

Docs: https://clickhouse.com/docs/sql-reference/functions/date-time-functions

## Task 5: Quantile chính xác theo nửa giờ

```sql
CREATE VIEW ride.v_wait_times AS
SELECT
    toStartOfInterval(requested_at, INTERVAL 30 MINUTE) AS bucket,
    count() AS requests,
    quantilesExactIf(0.5, 0.9, 0.99)(wait_s, accepted)[1] AS p50,
    quantilesExactIf(0.5, 0.9, 0.99)(wait_s, accepted)[2] AS p90,
    quantilesExactIf(0.5, 0.9, 0.99)(wait_s, accepted)[3] AS p99
FROM lab5.ride_requests
WHERE requested_at >= '2025-03-08' AND requested_at < '2025-03-09'
GROUP BY bucket
ORDER BY bucket;
```

**Vì sao**
- `quantilesExact(a, b, c)(x)` trả về một **mảng**, chỉ cần gom giá trị một lần cho cả ba mức. Ba biểu thức giống hệt nhau chỉ được tính một lần.
- Đuôi `If` ghép được vào mọi hàm aggregate, tham số điều kiện đứng cuối.
- `requests` tính mọi yêu cầu nên không được đưa `accepted` vào `WHERE`.

**Lỗi hay gặp:**
- `quantile` và `quantiles` (không có `Exact`) lấy mẫu, kết quả là gần đúng.
- Để nguyên mảng trong một cột, trong khi đề yêu cầu ba cột riêng.

**Cách khác:** ba lần `quantileExactIf(0.5)(wait_s, accepted)`, dễ đọc hơn. Mốc thời gian có thể dùng `toStartOfInterval(requested_at, toIntervalMinute(30))`.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/quantiles

## Task 6: Lưu tổng, tính trung bình lúc đọc

```sql
CREATE TABLE ride.city_daily
(
    city       LowCardinality(String),
    day        Date,
    rides      UInt64,
    distance_m UInt64,
    fare_vnd   UInt64
)
ENGINE = SummingMergeTree
ORDER BY (city, day);

CREATE MATERIALIZED VIEW ride.mv_city_daily TO ride.city_daily AS
SELECT
    city,
    toDate(finished_at) AS day,
    count()             AS rides,
    sum(distance_m)     AS distance_m,
    sum(fare_vnd)       AS fare_vnd
FROM lab5.finished_rides
GROUP BY city, day;

INSERT INTO ride.city_daily
SELECT city, toDate(finished_at) AS day, count(), sum(distance_m), sum(fare_vnd)
FROM lab5.finished_rides
GROUP BY city, day;

INSERT INTO lab5.finished_rides SELECT * FROM lab5.finished_rides_new;

CREATE VIEW ride.v_city_daily AS
SELECT
    city,
    day,
    sum(rides) AS rides,
    round(sum(fare_vnd) / sum(city_daily.rides), 2)      AS avg_fare,
    round(sum(fare_vnd) / (sum(distance_m) / 1000), 2)   AS fare_per_km
FROM ride.city_daily
GROUP BY city, day;
```

**Vì sao**
- SummingMergeTree cộng các cột số khi merge. Vì vậy chỉ lưu thứ **cộng được**: số chuyến, tổng mét, tổng tiền. Trung bình tính lúc đọc bằng tổng chia tổng.
- Một ngày của một thành phố có khoảng 25.000 chuyến, tổng trên 6 tỷ đồng, vượt giới hạn khoảng 4,29 tỷ của `UInt32`. Vì vậy cột tổng phải là `UInt64`.
- Merge chạy nền vào lúc không biết trước, nên view vẫn phải `sum` và `GROUP BY`.
- Trong view, `rides` vừa là tên cột vừa là alias của `sum(rides)`. Viết `city_daily.rides` để chỉ rõ là cột, tránh lỗi aggregate lồng trong aggregate.

**Lỗi hay gặp:**
- Lưu cột `avg_fare` trong bảng: SummingMergeTree sẽ **cộng** các giá trị trung bình lại với nhau.
- Dùng `UInt32` cho `fare_vnd`: số bị tràn và quay vòng về giá trị nhỏ mà không báo lỗi.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/summingmergetree

## Task 7: Materialized view tách dòng bị huỷ

```sql
CREATE TABLE ride.cancellations
(
    ts           DateTime,
    ride_id      UInt32,
    cancelled_by LowCardinality(String),
    reason       LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (cancelled_by, ts);

CREATE MATERIALIZED VIEW ride.mv_cancellations TO ride.cancellations AS
SELECT
    ts,
    ride_id,
    lower(splitByChar(':', note)[1])                       AS cancelled_by,
    replaceAll(lower(splitByChar(':', note)[2]), ' ', '_') AS reason
FROM lab5.ride_stream
WHERE lower(status) = 'cancelled';

INSERT INTO ride.cancellations
SELECT
    ts,
    ride_id,
    lower(splitByChar(':', note)[1]),
    replaceAll(lower(splitByChar(':', note)[2]), ' ', '_')
FROM lab5.ride_stream
WHERE lower(status) = 'cancelled';

INSERT INTO lab5.ride_stream SELECT * FROM lab5.ride_stream_new;
```

**Vì sao**
- Materialized view không bắt buộc có `GROUP BY`. Ở đây nó đóng vai bộ lọc: mỗi lô insert vào bảng nguồn được lọc, biến đổi rồi ghi sang bảng đích.
- Với `TO`, cột được ghép theo **tên**, nên alias trong `SELECT` phải trùng tên cột của bảng đích.

**Lỗi hay gặp:**
- Thiếu alias `AS reason`: ClickHouse báo lỗi ngay lúc tạo view, vì bảng đích không có cột trùng tên với biểu thức.
- `status = 'cancelled'` bỏ sót `Cancelled` và `CANCELLED`.

Docs: https://clickhouse.com/docs/materialized-view/incremental-materialized-view

## Task 8: Projection gọn

```sql
ALTER TABLE lab5.payments
    ADD PROJECTION p_rider
    (
        SELECT rider_id, paid_at, amount_vnd
        ORDER BY rider_id, paid_at
    );

ALTER TABLE lab5.payments
    MATERIALIZE PROJECTION p_rider SETTINGS mutations_sync = 1;
```

**Vì sao**
- Projection là bản sao ẩn của dữ liệu theo thứ tự khác. Query lọc `rider_id` đọc bản sao này thay vì quét cả bảng, và không phải sửa query.
- Chỉ lưu ba cột cần dùng thì không tốn chỗ cho `card_token` và `receipt`, vốn là các cột nặng nhất.

**Lỗi hay gặp:**
- `SELECT *` lưu lại toàn bộ bảng lần nữa.
- Thiếu một cột mà query cần, ví dụ `amount_vnd`: projection thường không dùng được cho query đó.
- Quên `MATERIALIZE PROJECTION`: chỉ dữ liệu insert về sau mới có projection.

Docs: https://clickhouse.com/docs/sql-reference/statements/alter/projection

## Task 9: Tìm cột hợp với minmax

```sql
ALTER TABLE lab5.invoices
    ADD INDEX idx_search trace_id TYPE minmax GRANULARITY 1;

ALTER TABLE lab5.invoices
    MATERIALIZE INDEX idx_search SETTINGS mutations_sync = 1;
```

**Vì sao**
- `minmax` lưu giá trị nhỏ nhất và lớn nhất của mỗi khối. Nó chỉ có ích khi khoảng này **hẹp**, tức là cột tăng hoặc giảm cùng với khoá sắp xếp.
- `trace_id` tăng gần như cùng nhịp với `ride_id`. `driver_id` và `coupon_id` rải ngẫu nhiên, khối nào cũng có min gần 0 và max gần cực đại, nên không bỏ qua được khối nào.

Cách tìm ra: xem khoảng giá trị trong từng khối 8192 dòng.

```sql example
SELECT
    intDiv(ride_id, 8192) AS block,
    min(driver_id), max(driver_id),
    min(coupon_id), max(coupon_id),
    min(trace_id),  max(trace_id)
FROM lab5.invoices
GROUP BY block
ORDER BY block
LIMIT 5;
```

**Lỗi hay gặp:** thêm index cho mọi cột "cho chắc". Index không lọc được gì vẫn tốn chỗ và tốn thời gian kiểm tra ở mỗi query.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 10: Đếm theo trạng thái với CollapsingMergeTree

```sql
CREATE TABLE ride.driver_status
(
    driver_id UInt32,
    status    LowCardinality(String),
    sign      Int8
)
ENGINE = CollapsingMergeTree(sign)
ORDER BY driver_id;

INSERT INTO ride.driver_status SELECT driver_id, status, 1 FROM lab5.shift_start;

-- 1) huỷ trạng thái cũ của mọi tài xế có thay đổi
INSERT INTO ride.driver_status
SELECT driver_id, old_status, -1 FROM lab5.shift_changes;

-- 2) ghi trạng thái mới, trừ người đã về
INSERT INTO ride.driver_status
SELECT driver_id, new_status, 1 FROM lab5.shift_changes WHERE new_status != '';

CREATE VIEW ride.v_status_count AS
SELECT status, sum(sign) AS drivers
FROM ride.driver_status
GROUP BY status
HAVING drivers > 0;
```

**Vì sao**
- Dòng `-1` lặp lại đúng trạng thái cũ để triệt tiêu dòng `+1` trước đó. Người đã về chỉ cần dòng huỷ, không có dòng mới.
- `sum(sign)` theo `status` cộng `+1` và trừ `-1`, nên luôn đúng dù đã merge hay chưa.
- Mọi người ở `training` đã chuyển đi. Trước khi merge, các dòng của họ vẫn nằm trong bảng với tổng bằng 0, nên cần `HAVING drivers > 0`.

**Lỗi hay gặp:**
- Dùng `count()`: đếm cả dòng đã huỷ lẫn dòng huỷ.
- Ghi dòng `-1` với trạng thái **mới**: tổng theo từng trạng thái sẽ sai.

**Cách khác:** `SELECT status, count() FROM ride.driver_status FINAL GROUP BY status`. Đúng, nhưng phải gộp dữ liệu lúc đọc nên thường chậm hơn.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree

## Task 11: Dictionary theo khoảng ngày

```sql
CREATE DICTIONARY ride.dict_tariffs
(
    city_id    UInt64,
    valid_from Date,
    valid_to   Date,
    vnd_per_km UInt32
)
PRIMARY KEY city_id
SOURCE(CLICKHOUSE(DB 'lab5' TABLE 'tariffs'))
LAYOUT(RANGE_HASHED())
RANGE(MIN valid_from MAX valid_to)
LIFETIME(300);

CREATE VIEW ride.v_city_income AS
SELECT
    city_id,
    sum(km * dictGet('ride.dict_tariffs', 'vnd_per_km', city_id, trip_date)) AS income,
    countIf(NOT dictHas('ride.dict_tariffs', city_id, trip_date))            AS no_tariff
FROM lab5.city_trips
GROUP BY city_id;
```

**Vì sao**
- `RANGE_HASHED` cho phép một key có nhiều dòng, mỗi dòng hiệu lực trong một khoảng. `RANGE(MIN ... MAX ...)` chỉ ra hai cột đầu và cuối khoảng, và **cả hai đầu đều được tính**.
- `dictGet` nhận thêm tham số thứ tư là ngày cần tra. Không có khoảng nào khớp thì trả về giá trị mặc định, với `UInt32` là 0, nên chuyến đó cộng 0 vào `income`.

**Lỗi hay gặp:** dùng `HASHED` với key `city_id`: mỗi thành phố chỉ giữ được một mức giá, các mức còn lại bị bỏ đi mà không báo lỗi.

Docs: https://clickhouse.com/docs/sql-reference/statements/create/dictionary

## Task 12: Xoá bản ghi hỏng

```sql
DELETE FROM lab5.meter_readings
WHERE finished_at < started_at
   OR (distance_m = 0 AND fare_vnd > 0);
```

**Vì sao**
- So sánh với `NULL` cho kết quả `NULL`, và `WHERE` chỉ nhận dòng có điều kiện đúng. Vì vậy chuyến chưa kết thúc không bị xoá bởi điều kiện đầu.
- `NULL OR true` là `true`, nên chuyến chưa kết thúc nhưng có khoảng cách 0 và có tiền vẫn bị xoá, đúng yêu cầu.

**Lỗi hay gặp:**
- `ifNull(finished_at, toDateTime(0)) < started_at`: xoá luôn mọi chuyến đang chạy.
- Thêm `finished_at IS NOT NULL AND (...)` cho cả hai điều kiện: bỏ sót chuyến chưa kết thúc bị hỏng theo điều kiện thứ hai.

Docs: https://clickhouse.com/docs/guides/developer/lightweight-delete
