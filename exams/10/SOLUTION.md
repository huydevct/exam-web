# Lời giải đề 10: Observability platform

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 10 <task>`.

## Task 1: Tách dòng log thô thành cột

```sql
CREATE DATABASE IF NOT EXISTS obs;
CREATE TABLE obs.gateway_logs
(
    ts          DateTime64(3),
    level       LowCardinality(String),
    service     LowCardinality(String),
    method      LowCardinality(String),
    path        String,
    status      UInt16,
    duration_ms UInt32
)
ENGINE = MergeTree
ORDER BY (service, ts);

INSERT INTO obs.gateway_logs
WITH
    splitByChar(' ', line)                    AS p,
    extract(line, 'took=([0-9.]+)')           AS took
SELECT
    parseDateTime64BestEffort(p[1], 3, 'UTC') AS ts,
    trim(BOTH '[]' FROM p[2])                 AS level,
    p[3]                                      AS service,
    p[4]                                      AS method,
    cutQueryString(p[5])                      AS path,
    toUInt16(extract(line, 'status=([0-9]+)')) AS status,
    if(endsWith(line, 'ms'), toUInt32OrZero(took), toUInt32(round(toFloat64(took) * 1000))) AS duration_ms
FROM file('obs_gateway.tsv', 'TSV', 'line String')
WHERE NOT startsWith(line, '#');
```

**Vì sao**
- File không có ký tự tab nên đọc bằng `TSV` với đúng một cột `line String` là được cả dòng.
- Phần có vị trí cố định thì cắt bằng `splitByChar`, phần dạng `key=value` thì lấy bằng `extract` (trả về nhóm trong ngoặc của regex).
- `cutQueryString` bỏ phần từ dấu `?`.

**Lỗi hay gặp:** `toUInt32(toFloat64('2.01') * 1000)` ra `2009`, vì `2.01` không biểu diễn chính xác được bằng float và `toUInt32` cắt phần lẻ. Dùng `round` trước, hoặc tính bằng `toDecimal64(took, 3) * 1000`.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-search-functions

## Task 2: Glob trên S3, bỏ một file

```sql
CREATE TABLE obs.spans
(
    region      LowCardinality(String),
    span_id     UInt64,
    service     LowCardinality(String),
    started_at  DateTime64(6),
    duration_us UInt32,
    status      UInt16
)
ENGINE = MergeTree
ORDER BY (service, started_at);

INSERT INTO obs.spans
SELECT
    extract(_file, 'spans_(\\w+)\\.parquet') AS region,
    span_id,
    service,
    fromUnixTimestamp64Micro(start_us)       AS started_at,
    intDiv(duration_ns, 1000)                AS duration_us,
    status
FROM s3('http://s3:9000/exam/obs/spans/spans_{eu,us,ap}.parquet', 'examuser', 'exampass123', 'Parquet');
```

**Vì sao**
- `{eu,us,ap}` là danh sách tên cụ thể. File `canary` không được mở ra, và file lạ thêm vào sau này cũng không lọt vào.
- Cột ảo `_file` chứa tên file, nên lấy được region.
- `intDiv` chia lấy phần nguyên, đúng yêu cầu làm tròn xuống.

**Lỗi hay gặp:** dùng `spans_*.parquet` mà quên loại file canary.

**Cách khác**

```sql example
FROM s3('http://s3:9000/exam/obs/spans/spans_*.parquet', 'examuser', 'exampass123', 'Parquet')
WHERE _file != 'spans_canary.parquet'
```

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

## Task 3: Một bảng phục vụ bốn query

```sql
CREATE TABLE obs.logs
(
    ts          DateTime,
    service     LowCardinality(String),
    level       LowCardinality(String),
    trace_id    UInt64,
    duration_ms UInt32,
    PROJECTION p_trace (SELECT * ORDER BY trace_id)
)
ENGINE = MergeTree
ORDER BY (service, level, ts);

INSERT INTO obs.logs SELECT * FROM lab10.logs;
```

**Vì sao**
- Query A, B, C lọc theo các tiền tố lồng nhau `service`, `level`, `ts`. Cột lọc bằng `=` đứng trước, cột lọc theo khoảng (`ts`) đứng cuối.
- `trace_id` có 400.000 giá trị, không nằm trong tiền tố của key, nên query D sẽ quét cả bảng. Projection lưu thêm một bản dữ liệu sắp theo `trace_id`, và ClickHouse tự chọn nó.
- Khai báo projection ngay trong `CREATE TABLE` thì mọi `INSERT` đều ghi vào nó, không cần `MATERIALIZE`.

**Lỗi hay gặp**
- Đặt `ts` trước `level`: query B phải đọc toàn bộ dữ liệu của service đó.
- `ADD PROJECTION` sau khi đã nạp dữ liệu mà quên `MATERIALIZE PROJECTION`: chỉ part mới có projection.

**Cách khác:** `ORDER BY (level, service, ts)` cũng được chấp nhận, vì `level` chỉ có 4 giá trị nên query A vẫn bỏ qua được phần lớn granule.

Docs: https://clickhouse.com/docs/data-modeling/projections

## Task 4: Tỉ lệ lỗi vượt ngưỡng

```sql
CREATE VIEW obs.v_error_spikes AS
SELECT
    toStartOfFiveMinutes(ts)               AS bucket,
    service,
    count()                                AS requests,
    countIf(status >= 500)                 AS errors,
    round(errors / requests * 100, 2)      AS error_rate
FROM lab10.http_requests
GROUP BY bucket, service
HAVING requests >= 50 AND errors / requests > 0.1
ORDER BY bucket, service;
```

**Vì sao**
- `WHERE` lọc dòng trước khi gom nhóm, `HAVING` lọc nhóm sau khi đã có kết quả aggregate. Ngưỡng ở đây là của nhóm nên phải dùng `HAVING`.
- Điều kiện 50 request loại các khoảng quá ít dữ liệu: 1 lỗi trên 5 request là 20% nhưng chưa nói lên điều gì.

**Lỗi hay gặp:** thêm `WHERE status >= 500`. Khi đó `count()` chỉ còn đếm request lỗi và tỉ lệ luôn là 100%.

Docs: https://clickhouse.com/docs/sql-reference/statements/select/having

## Task 5: Chuỗi hai materialized view

```sql
CREATE TABLE obs.latency_1m
(
    service  LowCardinality(String),
    minute   DateTime,
    requests SimpleAggregateFunction(sum, UInt64),
    avg_ms   AggregateFunction(avg, UInt32),
    p95_ms   AggregateFunction(quantileExact(0.95), UInt32)
)
ENGINE = AggregatingMergeTree
ORDER BY (service, minute);

CREATE TABLE obs.latency_1h
(
    service  LowCardinality(String),
    hour     DateTime,
    requests SimpleAggregateFunction(sum, UInt64),
    avg_ms   AggregateFunction(avg, UInt32),
    p95_ms   AggregateFunction(quantileExact(0.95), UInt32)
)
ENGINE = AggregatingMergeTree
ORDER BY (service, hour);

-- tạo cả hai view TRƯỚC khi backfill
CREATE MATERIALIZED VIEW obs.mv_latency_1m TO obs.latency_1m AS
SELECT
    service,
    toStartOfMinute(ts)                  AS minute,
    count()                              AS requests,
    avgState(latency_ms)                 AS avg_ms,
    quantileExactState(0.95)(latency_ms) AS p95_ms
FROM lab10.latency
GROUP BY service, minute;

CREATE MATERIALIZED VIEW obs.mv_latency_1h TO obs.latency_1h AS
SELECT
    service,
    toStartOfHour(minute)                  AS hour,
    sum(requests)                          AS requests,
    avgMergeState(avg_ms)                  AS avg_ms,
    quantileExactMergeState(0.95)(p95_ms)  AS p95_ms
FROM obs.latency_1m
GROUP BY service, hour;

-- backfill một lần vào bảng phút, view thứ hai tự đưa tiếp vào bảng giờ
INSERT INTO obs.latency_1m
SELECT service, toStartOfMinute(ts) AS minute, count(), avgState(latency_ms), quantileExactState(0.95)(latency_ms)
FROM lab10.latency
GROUP BY service, minute;

INSERT INTO lab10.latency SELECT * FROM lab10.latency_new;

CREATE VIEW obs.v_latency_1m AS
SELECT service, minute, sum(requests) AS requests, avgMerge(avg_ms) AS avg_ms, quantileExactMerge(0.95)(p95_ms) AS p95_ms
FROM obs.latency_1m
GROUP BY service, minute;

CREATE VIEW obs.v_latency_1h AS
SELECT service, hour, sum(requests) AS requests, avgMerge(avg_ms) AS avg_ms, quantileExactMerge(0.95)(p95_ms) AS p95_ms
FROM obs.latency_1h
GROUP BY service, hour;
```

**Vì sao**
- Materialized view chạy khi có `INSERT` vào bảng nguồn của nó. `obs.latency_1m` cũng là một bảng nguồn, nên insert vào đó (kể cả lúc backfill) sẽ kích hoạt view giờ.
- `-MergeState` gộp các state nhưng trả về state, để gộp tiếp ở tầng sau. `-Merge` trả về con số cuối, chỉ dùng khi đọc.

**Lỗi hay gặp**
- Đã có view giờ mà vẫn backfill bảng giờ bằng tay: dữ liệu cũ bị tính hai lần. Average và quantile gần như không đổi nên lỗi chỉ lộ ra ở `requests`.
- Tạo view giờ sau khi backfill bảng phút: bảng giờ thiếu toàn bộ dữ liệu cũ. Nếu đã lỡ, hãy backfill riêng bảng giờ từ `obs.latency_1m`.
- Lấy trung bình của các trung bình phút, hoặc p95 của các p95 phút: sai, vì mỗi phút có số request khác nhau.

Docs: https://clickhouse.com/docs/guides/developer/cascading-materialized-views

## Task 6: Hai index, và một cột không nên có index

```sql
ALTER TABLE lab10.agent_logs ADD INDEX idx_ingested_at ingested_at TYPE minmax GRANULARITY 1;
ALTER TABLE lab10.agent_logs ADD INDEX idx_host host TYPE set(100) GRANULARITY 1;

ALTER TABLE lab10.agent_logs MATERIALIZE INDEX idx_ingested_at SETTINGS mutations_sync = 1;
ALTER TABLE lab10.agent_logs MATERIALIZE INDEX idx_host SETTINGS mutations_sync = 1;
```

**Vì sao**
- Xem mỗi khối 8192 dòng có bao nhiêu giá trị khác nhau, rồi mới chọn index:

```sql example
SELECT intDiv(log_id, 8192) AS block, uniqExact(host), uniqExact(status), min(ingested_at), max(ingested_at)
FROM lab10.agent_logs GROUP BY block ORDER BY block LIMIT 10;
```

- `ingested_at` tăng gần theo `log_id`: khoảng min-max của mỗi khối hẹp, hợp với `minmax`.
- `host` có 40 giá trị nhưng mỗi khối chỉ có vài giá trị, lại cách xa nhau: hợp với `set`. Dùng `minmax` thì khoảng quá rộng.
- `status` có 40 giá trị và khối nào cũng có đủ cả 40. Không index nào bỏ qua được khối nào, chỉ tốn chỗ và làm insert chậm hơn.

**Lỗi hay gặp:** `set(1)`: số trong ngoặc là số giá trị tối đa được lưu cho mỗi khối. Vượt quá thì index của khối đó bị bỏ trống và không lọc được gì.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 7: CDC, xoá và dictionary

```sql
CREATE TABLE obs.hosts
(
    host_id    UInt32,
    hostname   String,
    team_id    UInt32,
    cores      UInt16,
    lsn        UInt64,
    is_deleted UInt8
)
ENGINE = ReplacingMergeTree(lsn, is_deleted)
ORDER BY host_id;

INSERT INTO obs.hosts
SELECT host_id, hostname, team_id, cores, lsn, op = 'd'
FROM lab10.host_cdc;

CREATE DICTIONARY obs.dict_teams
(
    team_id   UInt64,
    team_name String,
    on_call   String
)
PRIMARY KEY team_id
SOURCE(CLICKHOUSE(DB 'lab10' TABLE 'teams'))
LAYOUT(HASHED())
LIFETIME(MIN 60 MAX 300);

CREATE VIEW obs.v_hosts AS
SELECT
    host_id,
    hostname,
    dictGetOrDefault('obs.dict_teams', 'team_name', toUInt64(team_id), 'unassigned') AS team,
    cores
FROM obs.hosts FINAL;
```

**Vì sao**
- `ReplacingMergeTree(lsn, is_deleted)` giữ dòng có `lsn` cao nhất, không quan tâm thứ tự insert. `FINAL` còn bỏ luôn host mà dòng mới nhất là dòng xoá.
- Thay đổi bị gửi hai lần không gây hại: hai dòng giống hệt nhau được gộp thành một.
- Dictionary nằm trong bộ nhớ nên tra tên team rẻ hơn `JOIN`, và tên mới được cập nhật theo `LIFETIME`.

**Lỗi hay gặp**
- Bỏ các dòng `op = 'd'` lúc nạp: host đã xoá hiện lại với phiên bản cũ.
- Quên giá trị mặc định: `dictGet` trả về chuỗi rỗng khi không tìm thấy key.

Docs: https://clickhouse.com/docs/guides/replacing-merge-tree

## Task 8: Sự cố mở và đóng với CollapsingMergeTree

```sql
CREATE TABLE obs.incidents
(
    incident_id UInt32,
    service     LowCardinality(String),
    opened_at   DateTime,
    closed_at   Nullable(DateTime),
    sign        Int8
)
ENGINE = CollapsingMergeTree(sign)
ORDER BY incident_id;

INSERT INTO obs.incidents
SELECT incident_id, service, opened_at, NULL, 1 FROM lab10.incidents_opened;

-- 1) huỷ trạng thái mở của các sự cố đã đóng
INSERT INTO obs.incidents
SELECT incident_id, service, opened_at, NULL, -1
FROM lab10.incidents_opened
WHERE incident_id IN (SELECT incident_id FROM lab10.incidents_closed);

-- 2) ghi trạng thái đóng, mỗi sự cố một dòng
INSERT INTO obs.incidents
SELECT o.incident_id, o.service, o.opened_at, c.first_closed, 1
FROM lab10.incidents_opened AS o
INNER JOIN
(
    SELECT incident_id, min(closed_at) AS first_closed
    FROM lab10.incidents_closed
    GROUP BY incident_id
) AS c ON c.incident_id = o.incident_id;

CREATE VIEW obs.v_incident_summary AS
SELECT
    service,
    sumIf(sign, closed_at IS NULL)     AS still_open,
    sumIf(sign, closed_at IS NOT NULL) AS closed,
    sum(sign * dateDiff('second', opened_at, ifNull(closed_at, toDateTime('2025-04-01 00:00:00')))) AS open_seconds
FROM obs.incidents
GROUP BY service;
```

**Vì sao**
- Dòng huỷ phải giống hệt dòng cũ, chỉ khác `sign = -1`. Ở đây dòng cũ có `closed_at` là `NULL`.
- Nhân mọi giá trị với `sign` rồi cộng lại: dòng cũ và dòng huỷ triệt tiêu nhau, nên kết quả đúng dù merge đã chạy hay chưa.
- Gom `min(closed_at)` trước khi `JOIN`. Nếu join thẳng, sự cố được báo hai lần sinh ra hai dòng đóng cùng key. Khi các dòng đó được gộp (ngay lúc insert hoặc khi merge), dòng nào còn lại là do thứ tự, không phải do `closed_at`.

**Lỗi hay gặp:** `countIf(closed_at IS NULL)` đếm cả dòng đã bị huỷ và chính dòng huỷ.

**Cách khác:** đọc `FROM obs.incidents FINAL` rồi dùng `countIf` và `sum` bình thường.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree

## Task 9: Xoá dữ liệu của một tenant theo giờ địa phương

```sql
DELETE FROM lab10.tenant_logs
WHERE tenant = 'acme'
  AND ts >= toDateTime('2025-03-05 06:00:00', 'Asia/Ho_Chi_Minh')
  AND ts <  toDateTime('2025-03-05 18:00:00', 'Asia/Ho_Chi_Minh');
```

**Vì sao**
- `DateTime` lưu số giây Unix, còn múi giờ chỉ dùng khi đọc hoặc hiển thị chuỗi. Truyền múi giờ vào `toDateTime` thì ClickHouse tự đổi: 06:00 ở Việt Nam là 23:00 UTC ngày hôm trước.
- Dùng `>=` và `<` thay cho `BETWEEN`, vì `BETWEEN` lấy cả hai đầu.

**Lỗi hay gặp**
- So sánh với chuỗi `'2025-03-05 06:00:00'`: chuỗi được hiểu theo múi giờ của cột (UTC), lệch 7 tiếng.
- `tenant LIKE 'acme%'`: xoá luôn dữ liệu của `acme-dev`.

**Lưu ý:** lightweight delete chỉ đánh dấu dòng là đã xoá. Dữ liệu chỉ biến mất khỏi đĩa sau khi part được merge.

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

## Task 10: Mức tăng của counter theo giờ

```sql
CREATE VIEW obs.v_requests_hourly AS
SELECT
    host,
    hour,
    last_total,
    multiIf(
        rn = 1,            0,
        last_total < prev, toInt64(last_total),
        toInt64(last_total) - toInt64(prev)
    ) AS increase
FROM
(
    SELECT
        host,
        hour,
        last_total,
        row_number()           OVER (PARTITION BY host ORDER BY hour) AS rn,
        lagInFrame(last_total) OVER (PARTITION BY host ORDER BY hour) AS prev
    FROM
    (
        SELECT host, toStartOfHour(ts) AS hour, argMax(requests_total, ts) AS last_total
        FROM lab10.counters
        GROUP BY host, hour
    )
)
ORDER BY host, hour;
```

**Vì sao**
- `argMax(requests_total, ts)` lấy giá trị của mẫu mới nhất. `max(requests_total)` sai trong giờ mà host khởi động lại.
- `PARTITION BY host` để dòng đầu của một host không so với host khác.
- `lagInFrame` trả về giá trị mặc định của kiểu (ở đây là 0) khi không có dòng trước. Vì vậy cần `row_number()` để nhận ra dòng đầu, nếu không `increase` sẽ bằng cả `last_total`.

**Cách khác:** `lagInFrame(last_total, 1, last_total)` lấy chính giá trị hiện tại khi không có dòng trước, nên hiệu bằng 0.

Docs: https://clickhouse.com/docs/sql-reference/window-functions

## Task 11: Gom thông báo lỗi theo mẫu

```sql
CREATE VIEW obs.v_top_errors AS
SELECT
    replaceRegexpAll(message, '[0-9]+', '#') AS pattern,
    count()                                  AS hits,
    arraySort(groupUniqArray(service))       AS services,
    max(ts)                                  AS last_seen
FROM lab10.error_logs
GROUP BY pattern
ORDER BY hits DESC, pattern
LIMIT 5;
```

**Vì sao**
- Thay số bằng `#` thì các thông báo cùng loại trở thành một chuỗi giống nhau và gom nhóm được.
- Dấu `+` trong `[0-9]+` gộp cả cụm chữ số thành một dấu `#`.

**Lỗi hay gặp**
- `replaceRegexpOne` chỉ thay cụm số đầu tiên.
- Thứ tự phần tử của `groupUniqArray` không cố định, cần `arraySort`.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-replace-functions

## Task 12: Materialized view lọc và tách tag

```sql
CREATE TABLE obs.slow_spans
(
    ts       DateTime,
    service  LowCardinality(String),
    endpoint String,
    over_ms  UInt32
)
ENGINE = MergeTree
ORDER BY (service, ts);

CREATE MATERIALIZED VIEW obs.mv_slow_spans TO obs.slow_spans AS
SELECT
    s.ts AS ts,
    s.service AS service,
    extract(s.tags, 'endpoint=([^;]*)') AS endpoint,
    s.duration_ms - l.max_ms AS over_ms
FROM lab10.span_stream AS s
INNER JOIN lab10.slo AS l ON l.service = s.service
WHERE has(splitByChar(';', s.tags), 'env=prod')
  AND s.duration_ms > l.max_ms;

INSERT INTO obs.slow_spans
SELECT s.ts, s.service, extract(s.tags, 'endpoint=([^;]*)'), s.duration_ms - l.max_ms
FROM lab10.span_stream AS s
INNER JOIN lab10.slo AS l ON l.service = s.service
WHERE has(splitByChar(';', s.tags), 'env=prod')
  AND s.duration_ms > l.max_ms;

INSERT INTO lab10.span_stream SELECT * FROM lab10.span_stream_new;
```

**Vì sao**
- Cắt theo `;` rồi dùng `has` thì tag phải khớp trọn vẹn, và thứ tự tag không quan trọng.
- `extract` trả về chuỗi rỗng khi không khớp, đúng yêu cầu cho span thiếu `endpoint`.
- View chỉ chạy khi có insert vào bảng bên trái của `JOIN` (`span_stream`). Sửa `lab10.slo` sau này không làm thay đổi các dòng đã ghi.

**Lỗi hay gặp**
- `tags LIKE '%env=prod%'` lấy luôn cả `env=prod-test`.
- `LEFT JOIN`: service không có SLO nhận `max_ms = 0`, nên mọi span của nó đều bị coi là chậm.

**Cách khác:** `extractKeyValuePairs(tags, '=', ';')` trả về một `Map`, sau đó đọc `m['env']` và `m['endpoint']`.

Docs: https://clickhouse.com/docs/materialized-view/incremental-materialized-view
