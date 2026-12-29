# Lời giải đề 8: Logistics and delivery

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 8 <task>`.

## Task 1: Kiểu dữ liệu gọn, giữ mili giây và NULL

```sql
CREATE DATABASE IF NOT EXISTS ship;
CREATE TABLE ship.scans
(
    scan_id     UInt64,
    depot_id    UInt16,
    event       LowCardinality(String),
    temp_c      Int8,
    damage_note Nullable(String),
    scanned_at  DateTime64(3)
)
ENGINE = MergeTree
ORDER BY scan_id;

INSERT INTO ship.scans SELECT * FROM file('ship_scans.tsv', 'TSVWithNames',
    'scan_id UInt64, depot_id UInt16, event String, temp_c Int8, damage_note Nullable(String), scanned_at DateTime64(3)');
```

**Vì sao**
- `UInt32` chỉ tới khoảng 4,29 tỷ, nên `scan_id` trên 5 tỷ cần `UInt64`. `depot_id` tới 900 vượt `UInt8` (255) nên dùng `UInt16`.
- Nhiệt độ có số âm nên cần kiểu có dấu: `Int8` chứa từ -128 tới 127.
- `DateTime64(3)` là đúng mili giây. `DateTime` không giữ được phần lẻ, còn `DateTime64(6)` lưu độ chính xác không ai cần.
- `damage_note` cần phân biệt "không có" với chuỗi rỗng nên mới dùng `Nullable`. Trong TSV, `NULL` được viết là `\N`.

**Lỗi hay gặp:** tạo bảng bằng kiểu mà ClickHouse tự suy ra từ file. Khi đó mọi cột đều là `Nullable` và số nguyên đều là `Int64`.

Docs: https://clickhouse.com/docs/sql-reference/data-types/datetime64

## Task 2: Làm sạch số có đơn vị và dấu phẩy

```sql
CREATE TABLE ship.parcels
(
    parcel_id      UInt32,
    weight_g       UInt32,
    declared_value Decimal(10, 2),
    volume_cm3     UInt32
)
ENGINE = MergeTree
ORDER BY parcel_id;

INSERT INTO ship.parcels
WITH
    replaceRegexpAll(weight, '[^0-9.]', '') AS w,
    arrayMap(x -> toUInt32(x), extractAll(size, '[0-9]+')) AS dims
SELECT
    parcel_id,
    if(endsWith(weight, 'kg'), toUInt32(toDecimal64(w, 3) * 1000), toUInt32(toDecimal64(w, 3))),
    toDecimal64(replaceRegexpAll(declared_value, '[$,]', ''), 2),
    dims[1] * dims[2] * dims[3]
FROM file('ship_parcels.csv', 'CSVWithNames', 'parcel_id UInt32, weight String, declared_value String, size String');
```

**Vì sao**
- Đọc cột bẩn dưới dạng `String` trước, làm sạch bằng hàm chuỗi, rồi mới đổi kiểu.
- `replaceRegexpAll(..., '[^0-9.]', '')` bỏ dấu phẩy, khoảng trắng và đơn vị trong một lượt.
- `extractAll` trả về mảng các đoạn khớp: `30x20x10 cm` thành `['30','20','10']`.
- Đổi qua `Decimal` thì `2.3 * 1000` ra đúng `2300`.

**Lỗi hay gặp:** dùng `toFloat32('2.3') * 1000` rồi `toUInt32`: kết quả là `2299`, vì 2.3 không biểu diễn chính xác được bằng số thực và `toUInt32` cắt phần lẻ chứ không làm tròn.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-replace-functions

## Task 3: File trên S3 không có header

```sql
CREATE TABLE ship.rates
(
    postal_code String,
    district    String,
    zone        LowCardinality(String),
    price       Decimal(8, 2),
    valid_from  Date
)
ENGINE = MergeTree
ORDER BY (postal_code, valid_from);

INSERT INTO ship.rates
SELECT *
FROM s3('http://s3:9000/exam/ship/rates.csv', 'examuser', 'exampass123', 'CSV',
        'postal_code String, district String, zone String, price Decimal(8, 2), valid_from Date');
```

**Vì sao**
- Không có header thì dùng format `CSV`, không phải `CSVWithNames`. Tham số cuối của `s3` là cấu trúc: tên và kiểu theo đúng thứ tự cột trong file.
- Nếu ClickHouse phải tự đoán kiểu, `00107` bị coi là số và thành `107`. Thử `SELECT * FROM s3(...)` không có cấu trúc là thấy ngay.
- Riêng `INSERT INTO ship.rates SELECT * FROM s3(...)` không kèm cấu trúc vẫn đúng, vì ClickHouse mượn kiểu của bảng đích. Ghi cấu trúc rõ ràng thì chắc chắn hơn, và vẫn đúng khi `SELECT` có thêm biểu thức.

**Lỗi hay gặp**
- Dùng `CSVWithNames`: dòng dữ liệu đầu tiên bị coi là tên cột, nên thiếu một dòng.
- Viết `toString(c1)` trên file không có cấu trúc: cột đã bị đọc thành số rồi, đổi sang chuỗi không lấy lại được số 0.

**Cách khác** nếu đã lỡ mất số 0 và biết chắc độ dài là 5:

```sql example
SELECT leftPad(toString(c1), 5, '0') AS postal_code, c2 AS district, c3 AS zone, toDecimal64(toString(c4), 2) AS price, c5 AS valid_from
FROM s3('http://s3:9000/exam/ship/rates.csv', 'examuser', 'exampass123', 'CSV');
```

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

## Task 4: Partition theo tháng, key cho điều kiện bằng và khoảng

```sql
CREATE TABLE ship.shipments
(
    created_at DateTime,
    carrier_id UInt16,
    depot_id   UInt16,
    weight_g   UInt32,
    fee        UInt32
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(created_at)
ORDER BY (carrier_id, weight_g);

INSERT INTO ship.shipments SELECT * FROM lab8.shipments;
```

**Vì sao**
- Cột so sánh bằng (`carrier_id`) đứng trước, cột lọc theo khoảng (`weight_g`) đứng sau. Trong phần dữ liệu của một carrier, `weight_g` đã được sắp xếp nên khoảng 20000 tới 23000 là một đoạn liền nhau.
- Query B lọc đúng một tháng. Partition đã bỏ qua các tháng khác, nên không cần đưa `created_at` vào đầu key.

**Lỗi hay gặp**
- `ORDER BY (weight_g, carrier_id)`: cột khoảng đứng trước thì `carrier_id` gần như không lọc thêm được, và query B phải đọc cả tháng.
- `ORDER BY (carrier_id, created_at)`: tốt cho query B nhưng query A phải đọc mọi dòng của carrier.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/custom-partitioning-key

## Task 5: Lần quét đầu và cuối của mỗi kiện hàng

```sql
CREATE VIEW ship.v_open_parcels AS
SELECT
    parcel_id,
    argMin(depot_id, scanned_at) AS first_depot,
    argMax(depot_id, scanned_at) AS last_depot,
    argMax(status, scanned_at)   AS last_status,
    dateDiff('millisecond', min(scanned_at), max(scanned_at)) AS duration_ms,
    count()                      AS scans
FROM lab8.scan_log
GROUP BY parcel_id
HAVING last_status != 'delivered';
```

**Vì sao**
- `argMin(x, t)` trả về `x` ở dòng có `t` nhỏ nhất, `argMax(x, t)` ở dòng có `t` lớn nhất. Không cần self join hay window function.
- Điều kiện nói về lần quét **cuối**, tức là một kết quả aggregate, nên phải dùng `HAVING`.

**Lỗi hay gặp**
- `WHERE status != 'delivered'`: các dòng `delivered` bị bỏ trước khi gom nhóm, nên lần quét "cuối" thành sai.
- Đổi `scanned_at` sang `DateTime`: các lần quét cách nhau vài trăm mili giây có thể trùng thời điểm, và `argMax` chọn dòng không xác định.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/argmax

## Task 6: Quantile thời gian giao theo quý và tuyến

```sql
CREATE VIEW ship.v_route_times AS
SELECT
    toStartOfQuarter(picked_up_at) AS quarter,
    route,
    count()                        AS deliveries,
    quantileExact(0.5)(secs)       AS median_s,
    quantileExact(0.95)(secs)      AS p95_s,
    countIf(secs > 72 * 3600)      AS late
FROM
(
    SELECT picked_up_at, route, dateDiff('second', picked_up_at, delivered_at) AS secs
    FROM lab8.deliveries
    WHERE delivered_at IS NOT NULL
)
GROUP BY quarter, route;
```

**Vì sao**
- `toStartOfQuarter` trả về ngày đầu quý, kiểu `Date`.
- `quantileExact` cho kết quả chính xác nhưng giữ mọi giá trị trong bộ nhớ. `quantile` thường chỉ lấy mẫu nên là gần đúng.
- Hàm aggregate bỏ qua `NULL`, nhưng `count()` thì không, nên phải lọc `delivered_at IS NOT NULL`.

**Lỗi hay gặp:** `dateDiff('hour', a, b) > 72`: `dateDiff` đếm số mốc giờ đi qua chứ không phải số giờ trọn vẹn. Từ 10:59 tới 11:01 đã tính là 1 giờ.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/quantileexact

## Task 7: Tồn kho theo ngày với SummingMergeTree

```sql
CREATE TABLE ship.depot_daily
(
    depot_id UInt16,
    day      Date,
    arrived  UInt64,
    departed UInt64
)
ENGINE = SummingMergeTree
ORDER BY (depot_id, day);

CREATE MATERIALIZED VIEW ship.mv_depot_daily TO ship.depot_daily AS
SELECT
    depot_id,
    toDate(moved_at)                    AS day,
    sumIf(parcels, direction = 'in')    AS arrived,
    sumIf(parcels, direction = 'out')   AS departed
FROM lab8.movements
GROUP BY depot_id, day;

INSERT INTO ship.depot_daily
SELECT depot_id, toDate(moved_at) AS day, sumIf(parcels, direction = 'in'), sumIf(parcels, direction = 'out')
FROM lab8.movements
GROUP BY depot_id, day;

INSERT INTO lab8.movements SELECT * FROM lab8.movements_new;

CREATE VIEW ship.v_depot_daily AS
SELECT
    depot_id,
    day,
    a AS arrived,
    d AS departed,
    sum(toInt64(a) - toInt64(d)) OVER (PARTITION BY depot_id ORDER BY day) AS balance
FROM
(
    SELECT depot_id, day, sum(arrived) AS a, sum(departed) AS d
    FROM ship.depot_daily
    GROUP BY depot_id, day
);
```

**Vì sao**
- SummingMergeTree chỉ cộng các dòng cùng key khi merge. Trước đó một depot và ngày có thể nằm ở nhiều dòng, nên view phải `sum` và `GROUP BY` trước, rồi mới tính luỹ kế.
- `balance` không thể lưu sẵn trong bảng: nó phụ thuộc vào mọi ngày trước đó, còn materialized view chỉ thấy lô dữ liệu vừa insert.
- `PARTITION BY depot_id` để mỗi depot có luỹ kế riêng.

**Lỗi hay gặp:** quên nạp dữ liệu có sẵn. Materialized view chỉ xử lý những dòng insert **sau** khi nó được tạo.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/summingmergetree

## Task 8: Materialized view thêm thông tin từ dictionary

```sql
CREATE DICTIONARY ship.dict_depots
(
    code   String,
    city   String DEFAULT 'unknown',
    region String DEFAULT 'unknown'
)
PRIMARY KEY code
SOURCE(CLICKHOUSE(DB 'lab8' TABLE 'depots'))
LAYOUT(COMPLEX_KEY_HASHED())
LIFETIME(300);

CREATE TABLE ship.arrivals
(
    arrived_at DateTime,
    parcel_id  UInt32,
    depot_code LowCardinality(String),
    city       LowCardinality(String),
    region     LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (depot_code, arrived_at);

CREATE MATERIALIZED VIEW ship.mv_arrivals TO ship.arrivals AS
SELECT
    arrived_at,
    parcel_id,
    depot_code,
    dictGet('ship.dict_depots', 'city', depot_code)   AS city,
    dictGet('ship.dict_depots', 'region', depot_code) AS region
FROM lab8.arrivals;

INSERT INTO ship.arrivals
SELECT
    arrived_at,
    parcel_id,
    depot_code,
    dictGet('ship.dict_depots', 'city', depot_code),
    dictGet('ship.dict_depots', 'region', depot_code)
FROM lab8.arrivals;

INSERT INTO lab8.arrivals SELECT * FROM lab8.arrivals_new;
```

**Vì sao**
- Key là chuỗi thì dùng layout có `COMPLEX_KEY`. `FLAT` chỉ nhận key kiểu `UInt64`. Ở 25.8, nếu viết `HASHED` với key chuỗi thì ClickHouse tự đổi sang `COMPLEX_KEY_HASHED`.
- Dictionary nằm trong bộ nhớ, nên tra cứu lúc insert rất nhanh. Materialized view không có `GROUP BY` vẫn hợp lệ: mỗi dòng vào cho ra một dòng.

**Lỗi hay gặp**
- Giá trị được ghi cứng lúc insert. Sau này bảng `depots` đổi thì các dòng cũ trong `ship.arrivals` không đổi theo.
- Tên cột trong `SELECT` của view phải khớp tên cột của bảng đích. Thiếu `AS city` thì lệnh `CREATE MATERIALIZED VIEW` báo lỗi.

Docs: https://clickhouse.com/docs/sql-reference/functions/ext-dict-functions

## Task 9: Gộp bản export và nhật ký thay đổi

```sql
CREATE TABLE ship.manifest
(
    parcel_id  UInt32,
    status     LowCardinality(String),
    depot_id   UInt16,
    version    DateTime64(3),
    is_deleted UInt8
)
ENGINE = ReplacingMergeTree(version, is_deleted)
ORDER BY parcel_id;

INSERT INTO ship.manifest
SELECT parcel_id, status, depot_id, exported_at, 0
FROM lab8.manifest_dump;

INSERT INTO ship.manifest
SELECT parcel_id, status, depot_id, changed_at, op = 'D'
FROM lab8.manifest_changes;

CREATE VIEW ship.v_manifest AS
SELECT parcel_id, status, depot_id
FROM ship.manifest FINAL;
```

**Vì sao**
- Cột version quyết định dòng nào thắng, không phải thứ tự insert. Nhờ vậy thay đổi cũ hơn bản export tự động thua dù được nạp sau.
- Hai nguồn có hình dạng khác nhau chỉ cần đưa về cùng một dạng `(version, is_deleted)`.
- Cột version có thể là số nguyên không dấu, `Date`, `DateTime` hoặc `DateTime64`.

**Lỗi hay gặp**
- `ReplacingMergeTree` không có tham số: dòng nạp sau cùng thắng, nên thay đổi cũ đè lên bản export.
- Bỏ qua các dòng `D` khi nạp: parcel đã xoá vẫn còn nguyên từ bản export.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree

## Task 10: Lightweight delete theo hai cột

```sql
DELETE FROM lab8.labels
WHERE (order_id, box_no) IN (SELECT order_id, box_no FROM lab8.cancelled_boxes);
```

**Vì sao**
- `IN` so sánh được cả một tuple: cặp `(order_id, box_no)` phải cùng nằm trên một dòng của subquery.

**Lỗi hay gặp:** tách thành `order_id IN (...) AND box_no IN (...)`. Hai điều kiện độc lập với nhau, nên cả đơn bị xoá vì số thùng 1 tới 4 đều xuất hiện ở đâu đó trong danh sách.

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

## Task 11: Projection không chứa cột lớn

```sql
ALTER TABLE lab8.tracking
    ADD PROJECTION p_code
    (
        SELECT tracking_code, scanned_at, depot_id, status
        ORDER BY tracking_code, scanned_at
    );

ALTER TABLE lab8.tracking
    MATERIALIZE PROJECTION p_code SETTINGS mutations_sync = 1;
```

**Vì sao**
- Projection là một bản sao của dữ liệu, sắp xếp theo thứ tự khác. ClickHouse tự chọn nó khi nó có đủ cột cho query và đọc ít granule hơn.
- Chỉ liệt kê các cột cần dùng thì tốn ít đĩa hơn nhiều so với `SELECT *`.

**Lỗi hay gặp:** thiếu một cột mà query cần (ví dụ `status`): projection không được dùng, và không có thông báo nào. Kiểm tra bằng `EXPLAIN`. Quên `MATERIALIZE` thì chỉ dữ liệu mới có projection.

Docs: https://clickhouse.com/docs/data-modeling/projections

## Task 12: Index minmax trên cột chữ

```sql
ALTER TABLE lab8.pallets
    ADD INDEX idx_batch batch_code TYPE minmax GRANULARITY 1;

ALTER TABLE lab8.pallets
    MATERIALIZE INDEX idx_batch SETTINGS mutations_sync = 1;
```

**Vì sao**
- `minmax` dùng được cho mọi kiểu so sánh được thứ tự, kể cả `String`. Chuỗi được so theo từng ký tự từ trái sang.
- Mã luôn có đủ 8 chữ số nên thứ tự chữ trùng với thứ tự số. Mã tăng gần theo `seen_at`, vì vậy mỗi khối có một khoảng min-max hẹp.
- `set` phải lưu hàng nghìn mã mỗi khối. `set(100)` thì khối nào cũng vượt giới hạn và không lọc được gì, còn `set(0)` lọc được nhưng index rất lớn.

**Lỗi hay gặp:** áp dụng cách này cho mã không có số 0 ở đầu. Khi đó `B9` lớn hơn `B10`, khoảng min-max của các khối chồng lên nhau và index kém tác dụng.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes
