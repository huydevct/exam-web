# Lời giải đề 2: IoT telemetry

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 2 <task>`.

## Task 1: Tạo bảng khớp file Parquet

```sql
CREATE DATABASE IF NOT EXISTS iot;
CREATE TABLE iot.devices
(
    device_id    UInt16,
    name         String,
    model        LowCardinality(String),
    battery      Float32,
    installed_on Date,
    retired_on   Nullable(Date)
)
ENGINE = MergeTree
ORDER BY device_id;

INSERT INTO iot.devices FROM INFILE 'devices.parquet' FORMAT Parquet;
```

**Vì sao**
- Chạy `DESCRIBE file('devices.parquet')` trước để xem tên cột và kiểu gốc.
- `Nullable` tốn thêm một file mask và làm query chậm hơn, nên chỉ dùng cho cột thật sự cần phân biệt "không có giá trị".

**Lỗi hay gặp:** để `retired_on Date` thường: `NULL` thành `1970-01-01`, mất thông tin.

Docs: https://clickhouse.com/docs/integrations/data-formats/parquet

## Task 2: TSV không header, có biến đổi

```sql
CREATE TABLE iot.temperatures
(
    device_id   UInt32,
    measured_at DateTime,
    temp_c      Float32,
    humidity    Int8
)
ENGINE = MergeTree
ORDER BY (device_id, measured_at);

INSERT INTO iot.temperatures
SELECT
    toUInt32(substring(device, 5)),
    parseDateTimeBestEffort(at),
    round((temp_f - 32) * 5 / 9, 1),
    ifNull(humidity, -1)
FROM file('temperatures.tsv', 'TSV',
          'device String, at String, temp_f Float64, humidity Nullable(Int8)');
```

**Vì sao**
- File không có header nên dùng `TSV` và tự đặt tên cột theo thứ tự.
- Trong TSV, `\N` là `NULL`. Phải khai báo `Nullable(Int8)` thì `ifNull` mới có tác dụng.
- `substring` đếm từ 1: `DEV-` chiếm 4 ký tự nên số bắt đầu ở vị trí 5. `toUInt32('00012')` trả về 12.

**Lỗi hay gặp:** khai báo `humidity Int8` không có `Nullable`: `\N` bị đổi thành 0 thay vì -1.

**Xem nhanh nội dung file:** `SELECT * FROM file('temperatures.tsv', 'LineAsString') LIMIT 5`, hoặc `./exam shell` rồi `head temperatures.tsv`.

Docs: https://clickhouse.com/docs/sql-reference/table-functions/file

## Task 3: Load nhiều file từ S3

```sql
CREATE TABLE iot.usage
(
    day         Date,
    device_id   UInt32,
    wh          UInt32,
    source_file LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (device_id, day);

INSERT INTO iot.usage
SELECT day, device_id, wh, _file
FROM s3('http://s3:9000/exam/iot/usage_2025_*.csv', 'examuser', 'exampass123', 'CSVWithNames');
```

**Vì sao**
- Đường dẫn hỗ trợ glob: `*`, `?`, `{a,b}`, `{1..3}`. Ở đây `usage_2025_0{1..3}.csv` cũng đúng.
- `_file` là cột ảo chứa tên file, `_path` là đường dẫn đầy đủ. Cột ảo không có trong `SELECT *`, phải gọi tên.

**Lỗi hay gặp:** `usage_*.csv` lấy luôn file tháng 12/2024.

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

## Task 4: Primary key và partition

```sql
CREATE TABLE iot.metrics
(
    ts        DateTime,
    site_id   UInt16,
    metric    LowCardinality(String),
    device_id UInt32,
    value     Float64
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(ts)
ORDER BY (site_id, metric, ts);

INSERT INTO iot.metrics SELECT * FROM lab2.metrics;
```

**Vì sao**
- Query A chỉ lọc `site_id`, nên nó đứng đầu.
- Query B lọc bằng (`=`) trên `site_id`, `metric` và lọc khoảng trên `ts`. Quy tắc: cột lọc bằng đứng trước, cột lọc khoảng đứng sau.
- Partition theo tháng để xoá dữ liệu cũ tức thì: `ALTER TABLE iot.metrics DROP PARTITION 202501`.

**Lỗi hay gặp**
- Chen `device_id` trước `ts`: có 3.000 device nên `ts` bị xáo trộn, query B phải đọc nhiều hơn hẳn.
- Partition theo ngày hoặc theo device: sinh ra quá nhiều part. Partition để quản lý dữ liệu, không phải để tăng tốc query.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/custom-partitioning-key

## Task 5: INSERT SELECT kèm đọc JSON

```sql
CREATE TABLE iot.alerts
(
    received_at DateTime,
    device_id   UInt32,
    severity    LowCardinality(String),
    code        LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (severity, received_at);

INSERT INTO iot.alerts
SELECT
    received_at,
    JSONExtractUInt(payload, 'device'),
    upper(JSONExtractString(payload, 'severity')),
    JSONExtractString(payload, 'info', 'code')
FROM lab2.raw_alerts
WHERE NOT JSONExtractBool(payload, 'test');
```

**Vì sao**
- Trường lồng nhau thì truyền lần lượt các key: `'info', 'code'`.
- `INSERT ... SELECT` khớp cột theo **thứ tự**, không theo tên.

**Lỗi hay gặp:** `JSONExtractString(payload, 'info.code')` trả về chuỗi rỗng mà không báo lỗi.

Docs: https://clickhouse.com/docs/sql-reference/functions/json-functions

## Task 6: Gom nhóm 15 phút

```sql
CREATE VIEW iot.v_temp_15m AS
SELECT
    toStartOfInterval(ts, INTERVAL 15 MINUTE) AS bucket,
    round(avg(temp), 2) AS avg_temp,
    max(temp)           AS max_temp,
    count()             AS samples
FROM lab2.temps
WHERE device_id = 42 AND ts >= '2025-02-10' AND ts < '2025-02-11'
GROUP BY bucket
ORDER BY bucket;
```

**Vì sao**
- `toStartOfInterval` dùng được cho mọi khoảng. `toStartOfFifteenMinutes(ts)` cho cùng kết quả.

**Lỗi hay gặp:** dùng `BETWEEN '2025-02-10' AND '2025-02-11'`, dư một dòng lúc 00:00 ngày hôm sau.

Docs: https://clickhouse.com/docs/sql-reference/functions/date-time-functions

## Task 7: Aggregate có điều kiện, top 5

```sql
CREATE VIEW iot.v_worst_devices AS
SELECT
    device_id,
    countIf(ok = 0)                              AS failures,
    round(failures / count(), 4)                 AS failure_rate,
    quantileExactIf(0.99)(latency_ms, ok = 1)    AS p99_latency,
    argMax(latency_ms, ts)                       AS last_latency
FROM lab2.pings
GROUP BY device_id
ORDER BY failures DESC, device_id ASC
LIMIT 5;
```

**Vì sao**
- Thêm đuôi `-If` vào hầu hết aggregate để lọc riêng cho cột đó, tham số cuối là điều kiện.
- `argMax(x, y)` trả `x` ở dòng có `y` lớn nhất, đúng kiểu "giá trị mới nhất".
- ClickHouse cho dùng lại alias (`failures`) ngay trong cùng `SELECT`.

**Lỗi hay gặp:** đặt `WHERE ok = 0` cho cả query, làm hỏng `failure_rate` và `p99_latency`.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/combinators

## Task 8: Materialized view không aggregate

```sql
CREATE TABLE iot.overheat
(
    ts        DateTime,
    device_id UInt32,
    temp_f    Float64,
    note      String
)
ENGINE = MergeTree
ORDER BY (device_id, ts);

CREATE MATERIALIZED VIEW iot.mv_overheat TO iot.overheat AS
SELECT ts, device_id, round(temp_c * 9 / 5 + 32, 1) AS temp_f, trim(note) AS note
FROM lab2.stream
WHERE temp_c >= 80;

INSERT INTO iot.overheat
SELECT ts, device_id, round(temp_c * 9 / 5 + 32, 1), trim(note)
FROM lab2.stream
WHERE temp_c >= 80;

INSERT INTO lab2.stream SELECT * FROM lab2.stream_new;
```

**Vì sao**
- MV hoạt động như trigger khi insert: mỗi lô insert vào bảng nguồn được chạy qua câu `SELECT` rồi ghi vào bảng đích.
- Nên dùng dạng `TO bảng_đích`: quản lý bảng đích riêng, dễ sửa và dễ backfill.
- Tránh `POPULATE`: dữ liệu insert đúng lúc tạo view sẽ bị sót, và nó không dùng được cùng với `TO`.

Docs: https://clickhouse.com/docs/sql-reference/statements/create/view

## Task 9: Materialized view với SummingMergeTree

```sql
CREATE TABLE iot.energy_hourly
(
    site_id UInt16,
    hour    DateTime,
    wh      UInt64,
    samples UInt64
)
ENGINE = SummingMergeTree
ORDER BY (site_id, hour);

CREATE MATERIALIZED VIEW iot.mv_energy_hourly TO iot.energy_hourly AS
SELECT site_id, toStartOfHour(ts) AS hour, sum(wh) AS wh, count() AS samples
FROM lab2.energy
GROUP BY site_id, hour;

INSERT INTO iot.energy_hourly
SELECT site_id, toStartOfHour(ts) AS hour, sum(wh), count()
FROM lab2.energy
GROUP BY site_id, hour;

INSERT INTO lab2.energy SELECT * FROM lab2.energy_new;

CREATE VIEW iot.v_energy_hourly AS
SELECT site_id, hour, sum(wh) AS wh, sum(samples) AS samples
FROM iot.energy_hourly
GROUP BY site_id, hour;
```

**Vì sao**
- SummingMergeTree cộng các cột số của những dòng có cùng `ORDER BY`, nhưng **chỉ khi merge**. Vì vậy lúc đọc luôn phải `sum(...) GROUP BY`.
- Cột tổng để `UInt64` cho khỏi tràn.

**Lỗi hay gặp**
- Đọc thẳng bảng: có giờ ra hai dòng (phần cũ và phần mới).
- Lưu `avg` vào SummingMergeTree: trung bình không cộng dồn được. Hãy lưu tổng và số lượng, hoặc dùng `avgState` với AggregatingMergeTree.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/summingmergetree

## Task 10: Skipping index kiểu set

```sql
ALTER TABLE lab2.gateway_logs
    ADD INDEX idx_error error_code TYPE set(100) GRANULARITY 1;

ALTER TABLE lab2.gateway_logs
    MATERIALIZE INDEX idx_error SETTINGS mutations_sync = 1;
```

**Vì sao**
- `set(N)` lưu tập giá trị khác nhau trong mỗi khối. Khối nào không chứa giá trị cần tìm thì bỏ qua.
- `N` là số giá trị tối đa mỗi khối. Vượt quá thì index của khối đó bị bỏ trống và không lọc được gì. `set(0)` là không giới hạn.
- `minmax` kém hiệu quả ở đây: khoảng min-max của mỗi khối rộng nên thường vẫn bao trùm giá trị cần tìm.

**Lỗi hay gặp:** chọn `N` quá nhỏ, ví dụ `set(1)`, trong khi mỗi khối có 3 giá trị.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 11: CollapsingMergeTree

```sql
CREATE TABLE iot.device_state
(
    device_id UInt32,
    status    LowCardinality(String),
    battery   UInt8,
    sign      Int8
)
ENGINE = CollapsingMergeTree(sign)
ORDER BY device_id;

INSERT INTO iot.device_state SELECT device_id, status, battery, 1 FROM lab2.state_initial;

-- 1) huỷ trạng thái cũ của các device có thay đổi
INSERT INTO iot.device_state
SELECT device_id, status, battery, -1
FROM iot.device_state
WHERE device_id IN (SELECT device_id FROM lab2.state_changes);

-- 2) ghi trạng thái mới
INSERT INTO iot.device_state SELECT device_id, status, battery, 1 FROM lab2.state_changes;

CREATE VIEW iot.v_device_state AS
SELECT device_id, status, battery
FROM iot.device_state FINAL;
```

**Vì sao**
- Không sửa dòng cũ mà ghi thêm một dòng "huỷ" (`sign = -1`) có **giá trị giống hệt dòng cũ**, rồi ghi dòng mới (`sign = 1`). Khi merge, cặp 1 và -1 triệt tiêu nhau.
- Phải ghi dòng huỷ trước, dòng mới sau. CollapsingMergeTree phụ thuộc thứ tự insert. Nếu không đảm bảo được thứ tự thì dùng VersionedCollapsingMergeTree.

**Cách khác không dùng `FINAL`**

```sql example
SELECT device_id, status, battery
FROM iot.device_state
GROUP BY device_id, status, battery
HAVING sum(sign) > 0;
```

**Lỗi hay gặp:** quên dòng huỷ, hoặc ghi dòng huỷ với giá trị mới. Đọc bằng `FINAL` có thể vẫn trông đúng, nhưng mọi phép tính kiểu `sum(sign)` hay `sum(battery * sign)` sẽ sai. Bộ chấm kiểm tra cả điều này.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree

## Task 12: Dictionary khoá ghép

```sql
CREATE DICTIONARY iot.dict_limits
(
    site      String,
    kind      String,
    max_value Float64
)
PRIMARY KEY site, kind
SOURCE(CLICKHOUSE(DB 'lab2' TABLE 'limits'))
LAYOUT(COMPLEX_KEY_HASHED())
LIFETIME(300);

CREATE VIEW iot.v_over_limit AS
SELECT site, count() AS over_limit
FROM lab2.samples
WHERE dictHas('iot.dict_limits', (site, kind))
  AND value > dictGet('iot.dict_limits', 'max_value', (site, kind))
GROUP BY site;
```

**Vì sao**
- Khoá là `String` hoặc gồm nhiều cột thì phải dùng layout `COMPLEX_KEY_*`. Khi tra, truyền key dạng tuple.
- Site không có trong dictionary trả về mặc định 0, nên hầu hết giá trị đều "vượt ngưỡng". `dictHas` loại chúng ra.

**Cách khác:** `dictGetOrNull(...)`: so sánh với `NULL` không bao giờ đúng nên dòng đó tự bị loại.

**Lỗi hay gặp:** dùng `LAYOUT(HASHED())` cho khoá chuỗi, sẽ báo lỗi.

Docs: https://clickhouse.com/docs/sql-reference/dictionaries
