# Nội dung ôn thi ClickHouse Certified Developer

Trang này đi theo đủ 21 mục tiêu trên trang chính thức của kỳ thi, chia thành 5 phần. Ví dụ chạy trong database riêng tên `ontap`, không ảnh hưởng tới bài thi thử.

## Kỳ thi diễn ra thế nào

- Thi thực hành 10 đến 12 task trong 2 giờ, dùng `clickhouse-client`. Không có trắc nghiệm.
- Cần 70% để đậu, các task có trọng số khác nhau.
- Được mở mọi trang trên clickhouse.com (docs, blog) và một trang dịch. Không được dùng AI và màn hình ngoài.
- Có giám sát bằng webcam và ghi màn hình. Đề bằng tiếng Anh.
- Phí 200 USD mỗi lần thi. Thi lại phải mua lượt mới và chờ 7 ngày.

Các thông tin này có thể thay đổi, hãy xem lại trước khi đăng ký: https://clickhouse.com/learn/certification

**Cách ôn gợi ý**

1. Đọc từng phần bên dưới, chạy ví dụ, rồi tự gõ lại không nhìn.
2. Làm đề 1 và 2 ở chế độ luyện tập, chấm từng câu.
3. Làm các đề còn lại ở chế độ thi thử, đúng 2 giờ, chỉ mở docs. Sau mỗi đề, đọc lời giải các câu mất điểm và ôn lại mục tương ứng.
4. Để dành đề 10 (khó nhất) cho lần tổng duyệt cuối.

## Phần 1: Mô hình dữ liệu

### 1.1 Tạo database

```sql
CREATE DATABASE IF NOT EXISTS ontap;
SHOW DATABASES LIKE 'ontap';
```

**Cần nhớ**
- `IF NOT EXISTS` giúp chạy lại không lỗi.
- Đề cho tên nào thì dùng đúng tên đó. Tên trong ClickHouse phân biệt hoa thường.

**Luyện:** [Đề 1 câu 1](#/exam/1/1)

### 1.2 Tạo bảng theo yêu cầu hoặc theo file

Quy trình nhanh: xem cấu trúc file, tạo bảng với kiểu đã tối ưu, load, rồi đếm lại số dòng.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
INSERT INTO FUNCTION file('ontap_users.csv', 'CSVWithNames')
SELECT number + 1 AS id, concat('user', toString(number)) AS name, ['VN','US'][number % 2 + 1] AS country, toDate('2025-01-01') + number AS joined
FROM numbers(100) SETTINGS engine_file_truncate_on_insert = 1;

DESCRIBE file('ontap_users.csv');

CREATE OR REPLACE TABLE ontap.users
(
    id      UInt32,
    name    String,
    country LowCardinality(String),
    joined  Date
)
ENGINE = MergeTree
ORDER BY id;

INSERT INTO ontap.users SELECT * FROM file('ontap_users.csv');
SELECT count() FROM ontap.users;
```

**Cần nhớ**
- Bảng MergeTree bắt buộc có `ENGINE` và `ORDER BY`. Không cần sắp xếp thì ghi `ORDER BY tuple()`.
- `DESCRIBE file(...)` và `DESCRIBE s3(...)` cho biết tên cột và kiểu tự đoán. Kiểu tự đoán thường là `Nullable` và khá rộng, nên thu gọn lại.
- `CREATE TABLE b AS a` chép cấu trúc của bảng có sẵn.
- `SHOW CREATE TABLE` xem lại định nghĩa bảng.

**Luyện:** [Đề 1 câu 1](#/exam/1/1), [Đề 2 câu 1](#/exam/2/1), [Đề 3 câu 1](#/exam/3/1), [Đề 4 câu 1](#/exam/4/1), [Đề 7 câu 1](#/exam/7/1)

### 1.3 Chọn kiểu dữ liệu hiệu quả

| Dữ liệu | Nên dùng | Ghi chú |
|---|---|---|
| Số nguyên không âm | `UInt8` tới 255, `UInt16` tới 65.535, `UInt32` tới khoảng 4,29 tỷ, `UInt64` | Chọn kiểu nhỏ nhất đủ chứa |
| Số nguyên có âm | `Int8` từ -128 tới 127, `Int16`, `Int32`, `Int64` | |
| Tiền | `Decimal(P, S)` | `Float` có sai số |
| Đo đạc, không cần tuyệt đối chính xác | `Float32`, `Float64` | |
| Chuỗi ít giá trị khác nhau | `LowCardinality(String)` | Mốc tham khảo: dưới 10.000 giá trị |
| Tập giá trị cố định | `Enum8` | Insert giá trị lạ sẽ báo lỗi |
| Ngày | `Date` (1970 tới 2149), `Date32` | `Date` tốn 2 byte |
| Thời điểm tới giây | `DateTime` | 4 byte |
| Cần mili giây trở lên | `DateTime64(3)` | 8 byte |
| Đúng sai | `Bool` | |
| Có thể trống thật sự | `Nullable(T)` | Tránh nếu giá trị mặc định là đủ |

```sql
SELECT
    0.1 + 0.2                                       AS float_sum,
    toDecimal64('0.1', 2) + toDecimal64('0.2', 2)   AS decimal_sum,
    toUInt8(300)                                    AS overflow;
```

**Lỗi hay gặp**
- Chọn kiểu quá nhỏ: `toUInt8(300)` ra 44 mà không báo lỗi. Hãy kiểm tra `max()` trước.
- Đặt `Nullable` cho mọi cột: tốn thêm chỗ và chậm hơn, và mặc định không được dùng trong `ORDER BY`.

**Luyện:** [Đề 1 câu 1](#/exam/1/1), [Đề 3 câu 1](#/exam/3/1), [Đề 5 câu 1](#/exam/5/1), [Đề 6 câu 1](#/exam/6/1), [Đề 8 câu 1](#/exam/8/1), [Đề 9 câu 1](#/exam/9/1)

### 1.4 Chọn primary key

Đây là mục quan trọng nhất của phần này. ClickHouse sắp xếp dữ liệu trên đĩa theo `ORDER BY` và chia thành granule 8.192 dòng. Index chỉ nhớ dòng đầu của mỗi granule, nên query nhanh khi nó **bỏ qua được nhiều granule**.

**Quy tắc chọn thứ tự cột**

1. Chỉ đưa vào các cột hay nằm trong `WHERE`.
2. Cột nào có mặt trong nhiều query nhất thì đứng đầu.
3. Cột lọc bằng (`=`) đứng trước cột lọc khoảng (`>`, `<`, `BETWEEN`).
4. Các cột ngang nhau thì cột ít giá trị khác nhau đứng trước.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.good (kind LowCardinality(String), user_id UInt32, ts DateTime)
ENGINE = MergeTree ORDER BY (kind, user_id);
CREATE OR REPLACE TABLE ontap.bad AS ontap.good
ENGINE = MergeTree ORDER BY (user_id, kind);

INSERT INTO ontap.good SELECT ['a','b','c','d'][number % 4 + 1], cityHash64(number) % 100000, now() FROM numbers(1000000);
INSERT INTO ontap.bad SELECT * FROM ontap.good;

-- cùng một query, so cột marks: số granule phải đọc
EXPLAIN ESTIMATE SELECT * FROM ontap.good WHERE kind = 'b';
EXPLAIN ESTIMATE SELECT * FROM ontap.bad WHERE kind = 'b';
```

**Cần nhớ**
- `PRIMARY KEY` nếu không ghi thì bằng `ORDER BY`. Nếu ghi riêng thì phải là phần đầu của `ORDER BY`.
- Primary key trong ClickHouse **không** đảm bảo duy nhất.
- `EXPLAIN indexes = 1` cho thấy số granule đọc trên tổng số.
- `PARTITION BY` để quản lý dữ liệu, như xoá theo tháng bằng `DROP PARTITION`. Nên có ít partition, thường là theo tháng.

**Lỗi hay gặp:** đặt cột có rất nhiều giá trị (như `user_id`, `timestamp`) lên đầu. Các cột sau nó gần như mất tác dụng.

**Luyện:** [Đề 1 câu 3](#/exam/1/3), [Đề 2 câu 4](#/exam/2/4), [Đề 3 câu 3](#/exam/3/3), [Đề 4 câu 3](#/exam/4/3), [Đề 5 câu 3](#/exam/5/3), [Đề 6 câu 3](#/exam/6/3), [Đề 7 câu 4](#/exam/7/4), [Đề 8 câu 4](#/exam/8/4), [Đề 9 câu 4](#/exam/9/4), [Đề 10 câu 3](#/exam/10/3)

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

### 1.5 Dictionary

Dictionary là bảng tra key và giá trị nằm trong RAM, thay cho `JOIN` với bảng nhỏ.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.countries (code String, name String) ENGINE = MergeTree ORDER BY code;
INSERT INTO ontap.countries VALUES ('VN', 'Vietnam'), ('JP', 'Japan');

CREATE OR REPLACE DICTIONARY ontap.dict_countries
(
    code String,
    name String DEFAULT 'unknown'
)
PRIMARY KEY code
SOURCE(CLICKHOUSE(DB 'ontap' TABLE 'countries'))
LAYOUT(COMPLEX_KEY_HASHED())
LIFETIME(MIN 300 MAX 600);

SELECT
    dictGet('ontap.dict_countries', 'name', 'VN')                    AS found,
    dictGet('ontap.dict_countries', 'name', 'XX')                    AS missing,
    dictGetOrDefault('ontap.dict_countries', 'name', 'XX', 'khác')   AS own_default,
    dictHas('ontap.dict_countries', 'XX')                            AS has;
```

**Chọn layout**

| Khoá | Layout |
|---|---|
| Một cột số, giá trị nhỏ (dưới 500.000) | `FLAT` |
| Một cột số bất kỳ | `HASHED` |
| Khoá chuỗi hoặc nhiều cột | `COMPLEX_KEY_HASHED` |
| Tra theo khoảng ngày | `RANGE_HASHED` |

**Cần nhớ**
- Bốn phần bắt buộc: `PRIMARY KEY`, `SOURCE`, `LAYOUT`, `LIFETIME`.
- Nguồn có thể là bảng, file trong `user_files`, HTTP, hoặc database khác.
- Khoá nhiều cột thì truyền tuple: `dictGet('d', 'attr', (a, b))`.
- Dữ liệu nguồn vừa đổi thì `SYSTEM RELOAD DICTIONARY ontap.dict_countries`. Dictionary lỗi thì xem `system.dictionaries`.

**Luyện:** [Đề 1 câu 7](#/exam/1/7), [Đề 2 câu 12](#/exam/2/12), [Đề 3 câu 7](#/exam/3/7), [Đề 4 câu 7](#/exam/4/7), [Đề 5 câu 11](#/exam/5/11), [Đề 6 câu 5](#/exam/6/5), [Đề 7 câu 10](#/exam/7/10), [Đề 9 câu 8](#/exam/9/8)

Docs: https://clickhouse.com/docs/sql-reference/statements/create/dictionary

## Phần 2: Insert dữ liệu

### 2.1 Load file ở máy local

Có ba cách, chọn theo việc file nằm ở đâu và có cần biến đổi không.

```sql example
-- 1) File ở phía client, load thẳng (chỉ chạy trong clickhouse-client)
INSERT INTO ontap.users FROM INFILE 'users.csv' FORMAT CSVWithNames;

-- 2) File trong thư mục user_files của server, biến đổi được
INSERT INTO ontap.users SELECT * FROM file('users.csv', 'CSVWithNames');
```

```bash
# 3) Đẩy file từ shell, biến đổi bằng input()
clickhouse-client -q "
  INSERT INTO ontap.users
  SELECT id, upper(name), country, joined
  FROM input('id UInt32, name String, country String, joined Date')
  FORMAT CSVWithNames" < users.csv
```

**Lỗi hay gặp**
- Dùng `FROM INFILE` trong Web UI: không hỗ trợ.
- Ghép `FROM input(...)` với `FROM INFILE`: lỗi cú pháp.

**Luyện:** [Đề 1 câu 1](#/exam/1/1), [Đề 1 câu 2](#/exam/1/2), [Đề 4 câu 1](#/exam/4/1), [Đề 5 câu 1](#/exam/5/1), [Đề 10 câu 1](#/exam/10/1)

### 2.2 Load file từ cloud storage

```sql example
INSERT INTO db.t
SELECT *
FROM s3('https://bucket.s3.amazonaws.com/data/*.parquet', 'ACCESS_KEY', 'SECRET_KEY', 'Parquet');
```

**Cần nhớ**
- Bucket công khai thì bỏ hai tham số key, hoặc ghi `NOSIGN`.
- Glob: `*` mọi ký tự trừ `/`, `**` cả thư mục con, `?` một ký tự, `{a,b}` danh sách, `{1..3}` dãy số.
- Format và kiểu nén được đoán từ đuôi file, ví dụ `.tsv.gz`.
- Cột ảo `_file` và `_path` cho biết dòng đến từ file nào.
- Google Cloud Storage dùng `gcs(...)`, Azure dùng `azureBlobStorage(...)`, file HTTP dùng `url(...)`.

**Luyện:** [Đề 1 câu 4](#/exam/1/4), [Đề 2 câu 3](#/exam/2/3), [Đề 3 câu 2](#/exam/3/2), [Đề 5 câu 2](#/exam/5/2), [Đề 7 câu 3](#/exam/7/3), [Đề 8 câu 3](#/exam/8/3), [Đề 9 câu 2](#/exam/9/2), [Đề 10 câu 2](#/exam/10/2)

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

### 2.3 Parquet, CSV, TSV

| Format | Khi nào dùng |
|---|---|
| `CSV` | Dấu phẩy, không có header |
| `CSVWithNames` | Dấu phẩy, dòng đầu là tên cột |
| `TSV` | Tab, không có header |
| `TSVWithNames` | Tab, dòng đầu là tên cột |
| `Parquet` | File nhị phân, có sẵn schema |
| `JSONEachRow` | Mỗi dòng một object JSON |

```sql
INSERT INTO FUNCTION file('ontap_semicolon.csv', 'CSVWithNames')
SELECT 1 AS id, 'a;b' AS name SETTINGS format_csv_delimiter = ';', engine_file_truncate_on_insert = 1;

-- Xem nội dung thô của file
SELECT * FROM file('ontap_semicolon.csv', 'LineAsString');

-- Đọc với dấu phân cách khác
SELECT * FROM file('ontap_semicolon.csv', 'CSVWithNames') SETTINGS format_csv_delimiter = ';';
```

**Setting hay dùng:** `format_csv_delimiter`, `input_format_csv_skip_first_lines`, `input_format_allow_errors_num`, `input_format_null_as_default`, `date_time_input_format = 'best_effort'`.

**Lỗi hay gặp:** nhầm `CSV` với `CSVWithNames`. Hãy nhìn nội dung thô trước khi load.

**Luyện:** [Đề 2 câu 1](#/exam/2/1), [Đề 2 câu 2](#/exam/2/2), [Đề 3 câu 1](#/exam/3/1), [Đề 4 câu 2](#/exam/4/2), [Đề 7 câu 1](#/exam/7/1), [Đề 7 câu 3](#/exam/7/3), [Đề 8 câu 3](#/exam/8/3)

### 2.4 Biến đổi cột khi insert

```sql
SELECT
    lower(trim('  PAID '))                                              AS trimmed,
    if('' = '', 'unknown', 'x')                                         AS filled,
    ifNull(NULL, -1)                                                    AS null_filled,
    parseDateTime('31/12/2025 23:59:58', '%d/%m/%Y %H:%i:%S')           AS custom_time,
    parseDateTimeBestEffort('2025-12-31T23:59:58Z')                     AS iso_time,
    toDateTime(1735689600)                                              AS unix_seconds,
    fromUnixTimestamp64Milli(1735689600123)                             AS unix_millis,
    toDecimal64(1250, 2) / 100                                          AS cents_to_units,
    toUInt32(substring('DEV-00012', 5))                                 AS number_in_code,
    JSONExtractString('{"info":{"code":"E1"}}', 'info', 'code')         AS nested_json;
```

**Cần nhớ**
- `INSERT INTO t SELECT ...` khớp cột theo **thứ tự**. Muốn chắc thì liệt kê: `INSERT INTO t (a, b) SELECT ...`.
- Trong `parseDateTime`, `%i` là phút, `%M` là tên tháng.
- Tự khai báo schema trong `file()` hoặc `s3()` để tránh kiểu tự đoán sai.
- `DEFAULT` và `MATERIALIZED` trong định nghĩa bảng cũng tính được cột lúc insert.

**Luyện:** [Đề 1 câu 2](#/exam/1/2), [Đề 2 câu 2](#/exam/2/2), [Đề 3 câu 2](#/exam/3/2), [Đề 4 câu 4](#/exam/4/4), [Đề 5 câu 1](#/exam/5/1), [Đề 6 câu 2](#/exam/6/2), [Đề 7 câu 2](#/exam/7/2), [Đề 8 câu 2](#/exam/8/2), [Đề 9 câu 3](#/exam/9/3), [Đề 10 câu 1](#/exam/10/1)

### 2.5 Insert từ bảng này sang bảng khác

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.src (id UInt32, ok Bool) ENGINE = MergeTree ORDER BY id;
INSERT INTO ontap.src SELECT number, number % 3 = 0 FROM numbers(9);

CREATE OR REPLACE TABLE ontap.dst (id UInt32) ENGINE = MergeTree ORDER BY id;
INSERT INTO ontap.dst SELECT id FROM ontap.src WHERE ok;
SELECT count() FROM ontap.dst;
```

**Mẹo:** insert nhầm thì `TRUNCATE TABLE` rồi làm lại, đừng insert thêm lần nữa.

**Luyện:** [Đề 1 câu 3](#/exam/1/3), [Đề 2 câu 5](#/exam/2/5), [Đề 6 câu 4](#/exam/6/4), [Đề 9 câu 3](#/exam/9/3)

## Phần 3: Phân tích dữ liệu

### 3.1 Viết query theo yêu cầu

**Những điểm riêng của ClickHouse**
- Dùng lại alias ngay trong cùng `SELECT`, `WHERE`, `GROUP BY`: `SELECT count() AS c, c / 2`.
- `LIMIT n BY cột` lấy n dòng đầu của mỗi nhóm.
- Có window function: `sum(x) OVER (ORDER BY day)`.
- `JOIN`: nên để bảng nhỏ ở bên phải.
- `ORDER BY ... LIMIT` nên có cột phụ để thứ tự luôn ổn định khi bằng điểm.

```sql
SELECT number % 3 AS grp, number
FROM numbers(12)
ORDER BY grp, number DESC
LIMIT 2 BY grp;
```

```sql
SELECT day, revenue, sum(revenue) OVER (ORDER BY day) AS running_total
FROM (SELECT number AS day, number * 10 AS revenue FROM numbers(1, 5))
ORDER BY day;
```

**Luyện:** [Đề 3 câu 6](#/exam/3/6), [Đề 2 câu 7](#/exam/2/7), [Đề 4 câu 6](#/exam/4/6), [Đề 6 câu 6](#/exam/6/6), [Đề 7 câu 12](#/exam/7/12), [Đề 9 câu 7](#/exam/9/7), [Đề 10 câu 10](#/exam/10/10)

### 3.2 Hàm thường

**Tìm chuỗi**

| Cần | Hàm |
|---|---|
| Có chứa, phân biệt hoa thường | `position(s, 'x') > 0`, `s LIKE '%x%'` |
| Có chứa, không phân biệt | `positionCaseInsensitive`, `s ILIKE '%x%'` |
| Chứa một trong nhiều từ | `multiSearchAny`, `multiSearchAnyCaseInsensitive` |
| Biểu thức chính quy | `match(s, 'regex')`, `extract(s, 'regex')` |
| Bắt đầu, kết thúc bằng | `startsWith`, `endsWith` |

**Thời gian**

| Cần | Hàm |
|---|---|
| Đầu giờ, ngày, tháng | `toStartOfHour`, `toDate`, `toStartOfMonth` |
| Khoảng bất kỳ | `toStartOfInterval(ts, INTERVAL 15 MINUTE)` |
| Tuần bắt đầu thứ Hai | `toMonday(ts)`, `toStartOfWeek(ts, 1)` |
| Chênh lệch | `dateDiff('day', a, b)` |
| Định dạng | `formatDateTime(ts, '%Y-%m-%d')` |

```sql
WITH toDateTime('2025-02-12 10:37:45') AS ts
SELECT
    toStartOfInterval(ts, INTERVAL 15 MINUTE) AS bucket,
    toStartOfWeek(ts)                         AS sunday,
    toMonday(ts)                              AS monday,
    'CheckOut' LIKE '%checkout%'              AS case_sensitive,
    'CheckOut' ILIKE '%checkout%'             AS case_insensitive;
```

**Lỗi hay gặp:** `ts BETWEEN '2025-02-01' AND '2025-02-28'` với cột `DateTime` làm mất ngày 28. Hãy viết `ts >= '2025-02-01' AND ts < '2025-03-01'`.

**Luyện:** [Đề 1 câu 5](#/exam/1/5), [Đề 3 câu 5](#/exam/3/5), [Đề 4 câu 12](#/exam/4/12), [Đề 7 câu 2](#/exam/7/2), [Đề 9 câu 5](#/exam/9/5), [Đề 10 câu 11](#/exam/10/11)

### 3.3 Hàm aggregate

| Cần | Hàm |
|---|---|
| Cơ bản | `count()`, `sum`, `avg`, `min`, `max` |
| Số giá trị khác nhau, chính xác | `uniqExact(x)`, `count(DISTINCT x)` |
| Số giá trị khác nhau, ước lượng | `uniq(x)` |
| Quantile chính xác | `quantileExact(0.95)(x)` |
| Quantile ước lượng | `quantile(0.95)(x)`, `quantiles(0.5, 0.9)(x)` |
| Giá trị ở dòng lớn nhất, nhỏ nhất | `argMax(x, y)`, `argMin(x, y)` |
| Gom thành mảng | `groupArray(x)`, `groupUniqArray(x)` |
| Có điều kiện | thêm đuôi `If`: `countIf(c)`, `sumIf(x, c)`, `quantileExactIf(0.9)(x, c)` |

```sql
SELECT
    count()                                   AS total,
    uniqExact(number % 10)                    AS distinct_values,
    quantileExact(0.95)(number)               AS p95,
    countIf(number > 50)                      AS above_50,
    argMax(concat('row', toString(number)), number) AS last_row
FROM numbers(100);
```

**Lỗi hay gặp**
- Đề ghi "exact" mà dùng `uniq` hoặc `quantile`.
- Viết `quantile(x, 0.95)`. Đúng là `quantile(0.95)(x)`.

**Luyện:** [Đề 1 câu 6](#/exam/1/6), [Đề 2 câu 7](#/exam/2/7), [Đề 5 câu 4](#/exam/5/4), [Đề 5 câu 5](#/exam/5/5), [Đề 7 câu 5](#/exam/7/5), [Đề 8 câu 5](#/exam/8/5), [Đề 8 câu 6](#/exam/8/6)

### 3.4 GROUP BY theo khoảng thời gian

```sql
SELECT toStartOfInterval(ts, INTERVAL 1 HOUR) AS hour, count() AS events
FROM (SELECT toDateTime('2025-01-01 00:00:00') + number * 600 AS ts FROM numbers(24) WHERE number NOT BETWEEN 6 AND 11)
GROUP BY hour
ORDER BY hour WITH FILL STEP INTERVAL 1 HOUR;
```

**Cần nhớ**
- Bucket không có dữ liệu thì không có dòng nào. Muốn lấp chỗ trống thì dùng `WITH FILL` như trên.
- `HAVING` lọc sau khi gom, `WHERE` lọc trước.
- `GROUP BY ... WITH TOTALS` hoặc `ROLLUP` cho thêm dòng tổng.

**Luyện:** [Đề 2 câu 6](#/exam/2/6), [Đề 1 câu 5](#/exam/1/5), [Đề 4 câu 5](#/exam/4/5), [Đề 6 câu 7](#/exam/6/7), [Đề 7 câu 7](#/exam/7/7), [Đề 9 câu 6](#/exam/9/6), [Đề 10 câu 4](#/exam/10/4)

## Phần 4: Tối ưu query

### 4.1 Materialized view không aggregate

Materialized view (MV) hoạt động như trigger: mỗi lô insert vào bảng nguồn sẽ chạy qua `SELECT` rồi ghi vào bảng đích.

**Ba bước luôn giống nhau:** tạo bảng đích, tạo MV với `TO bảng_đích`, backfill dữ liệu cũ.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
DROP VIEW IF EXISTS ontap.mv_errors SYNC;
CREATE OR REPLACE TABLE ontap.logs (ts DateTime, level String, msg String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO ontap.logs VALUES ('2025-01-01 00:00:00', 'error', 'cũ'), ('2025-01-01 00:00:01', 'info', 'cũ');

CREATE OR REPLACE TABLE ontap.errors (ts DateTime, msg String) ENGINE = MergeTree ORDER BY ts;
CREATE MATERIALIZED VIEW ontap.mv_errors TO ontap.errors AS
SELECT ts, msg FROM ontap.logs WHERE level = 'error';

INSERT INTO ontap.errors SELECT ts, msg FROM ontap.logs WHERE level = 'error';
INSERT INTO ontap.logs VALUES ('2025-01-01 00:00:02', 'error', 'mới');
SELECT * FROM ontap.errors ORDER BY ts;
```

**Cần nhớ**
- MV chỉ thấy dữ liệu insert **sau khi** nó được tạo.
- MV chỉ phản ứng với `INSERT`. Xoá hay sửa bảng nguồn không ảnh hưởng tới bảng đích.
- MV khớp cột với bảng đích theo **tên**, nên phải đặt alias đúng.

**Luyện:** [Đề 2 câu 8](#/exam/2/8), [Đề 5 câu 7](#/exam/5/7), [Đề 8 câu 8](#/exam/8/8), [Đề 10 câu 12](#/exam/10/12)

### 4.2 Materialized view có aggregate

| | SummingMergeTree | AggregatingMergeTree |
|---|---|---|
| Dùng cho | tổng, số lượng | mọi aggregate: `uniq`, `avg`, `quantile`, `max` |
| Kiểu cột | số bình thường | `AggregateFunction(...)` |
| Ghi bằng | `sum`, `count` | hàm đuôi `State` |
| Đọc bằng | `sum(...) GROUP BY` | hàm đuôi `Merge` và `GROUP BY` |

```sql
CREATE DATABASE IF NOT EXISTS ontap;
DROP VIEW IF EXISTS ontap.mv_daily SYNC;
CREATE OR REPLACE TABLE ontap.visits (ts DateTime, user_id UInt32, ms UInt32) ENGINE = MergeTree ORDER BY ts;

CREATE OR REPLACE TABLE ontap.daily
(
    day    Date,
    users  AggregateFunction(uniqExact, UInt32),
    avg_ms AggregateFunction(avg, UInt32),
    max_ms SimpleAggregateFunction(max, UInt32)
)
ENGINE = AggregatingMergeTree
ORDER BY day;

CREATE MATERIALIZED VIEW ontap.mv_daily TO ontap.daily AS
SELECT toDate(ts) AS day, uniqExactState(user_id) AS users, avgState(ms) AS avg_ms, max(ms) AS max_ms
FROM ontap.visits
GROUP BY day;

INSERT INTO ontap.visits VALUES ('2025-01-01 01:00:00', 1, 100), ('2025-01-01 02:00:00', 2, 200);
INSERT INTO ontap.visits VALUES ('2025-01-01 03:00:00', 1, 600);

SELECT day, uniqExactMerge(users) AS users, avgMerge(avg_ms) AS avg_ms, max(max_ms) AS max_ms
FROM ontap.daily
GROUP BY day;
```

**Cần nhớ**
- `ORDER BY` của bảng đích phải trùng các cột trong `GROUP BY` của MV.
- Việc cộng gộp chỉ xảy ra khi merge, nên lúc đọc luôn phải `GROUP BY` lại.
- `SimpleAggregateFunction` dùng cho `sum`, `min`, `max`, `any`: ghi và đọc như cột thường.

**Lỗi hay gặp**
- Lưu `avg` hoặc số người khác nhau dưới dạng số thường. Hai giá trị này không cộng dồn được.
- Kiểu trong `AggregateFunction(f, T)` khác kiểu cột nguồn.
- Backfill sau khi đã có dữ liệu mới: phần mới bị tính hai lần.

**Luyện:** [Đề 1 câu 8](#/exam/1/8), [Đề 2 câu 9](#/exam/2/9), [Đề 3 câu 8](#/exam/3/8), [Đề 4 câu 8](#/exam/4/8), [Đề 5 câu 6](#/exam/5/6), [Đề 6 câu 8](#/exam/6/8), [Đề 7 câu 6](#/exam/7/6), [Đề 8 câu 7](#/exam/8/7), [Đề 9 câu 9](#/exam/9/9), [Đề 10 câu 5](#/exam/10/5)

Docs: https://clickhouse.com/docs/materialized-view/incremental-materialized-view

### 4.3 Projection

Projection là bản sao ẩn trong cùng bảng, được sắp xếp khác hoặc aggregate sẵn. ClickHouse tự chọn dùng, không phải sửa query.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.views (ts DateTime, user_id UInt32, url String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO ontap.views SELECT toDateTime('2025-01-01 00:00:00') + number, cityHash64(number) % 10000, 'x' FROM numbers(500000);

ALTER TABLE ontap.views ADD PROJECTION p_user (SELECT * ORDER BY user_id);
ALTER TABLE ontap.views MATERIALIZE PROJECTION p_user SETTINGS mutations_sync = 1;

EXPLAIN SELECT * FROM ontap.views WHERE user_id = 42;
```

Dạng aggregate sẵn:

```sql example
ALTER TABLE t ADD PROJECTION p_day (SELECT game_id, toDate(ts), sum(amount) GROUP BY game_id, toDate(ts));
```

**Cần nhớ**
- `ADD PROJECTION` chỉ áp dụng cho dữ liệu mới, dữ liệu cũ cần `MATERIALIZE PROJECTION`.
- Kiểm tra bằng `EXPLAIN`: tên projection phải xuất hiện trong `ReadFromMergeTree`.
- Đổi lại là tốn thêm dung lượng và insert chậm hơn.

**Luyện:** [Đề 1 câu 9](#/exam/1/9), [Đề 3 câu 9](#/exam/3/9), [Đề 5 câu 8](#/exam/5/8), [Đề 6 câu 10](#/exam/6/10), [Đề 8 câu 11](#/exam/8/11), [Đề 10 câu 3](#/exam/10/3)

### 4.4 Skipping index: minmax và set

| | `minmax` | `set(N)` |
|---|---|---|
| Lưu gì mỗi khối | giá trị nhỏ nhất và lớn nhất | tối đa N giá trị khác nhau |
| Hợp khi | cột tăng hoặc giảm theo thứ tự sắp xếp | mỗi khối chỉ có vài giá trị |
| Ví dụ | `request_id` tăng theo thời gian | mã lỗi xuất hiện theo từng đợt |

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.idx (ts DateTime, request_id UInt64) ENGINE = MergeTree ORDER BY ts;
INSERT INTO ontap.idx SELECT toDateTime('2025-01-01 00:00:00') + number, 1000 + number * 2 FROM numbers(500000);

ALTER TABLE ontap.idx ADD INDEX i_req request_id TYPE minmax GRANULARITY 1;
ALTER TABLE ontap.idx MATERIALIZE INDEX i_req SETTINGS mutations_sync = 1;

EXPLAIN indexes = 1 SELECT * FROM ontap.idx WHERE request_id = 5000;
```

**Cần nhớ**
- `GRANULARITY n` nghĩa là mỗi mục index phủ n granule.
- `ADD INDEX` chỉ áp dụng cho dữ liệu mới, dữ liệu cũ cần `MATERIALIZE INDEX`.
- `set(0)` là không giới hạn số giá trị. Khối nào vượt quá N thì index của khối đó vô dụng.
- Giá trị rải đều khắp mọi khối thì cả hai loại đều không giúp gì.

**Luyện:** [Đề 1 câu 10](#/exam/1/10), [Đề 2 câu 10](#/exam/2/10), [Đề 3 câu 10](#/exam/3/10), [Đề 4 câu 9](#/exam/4/9), [Đề 5 câu 9](#/exam/5/9), [Đề 6 câu 11](#/exam/6/11), [Đề 7 câu 8](#/exam/7/8), [Đề 8 câu 12](#/exam/8/12), [Đề 9 câu 11](#/exam/9/11), [Đề 10 câu 6](#/exam/10/6)

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Phần 5: Dedup và mutation

### 5.1 Lightweight delete

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.del (id UInt32) ENGINE = MergeTree ORDER BY id;
INSERT INTO ontap.del SELECT number FROM numbers(10);

DELETE FROM ontap.del WHERE id IN (SELECT number * 2 FROM numbers(5));
SELECT groupArray(id) FROM ontap.del;
```

**Cần nhớ**
- `DELETE FROM t WHERE ...` là lightweight: chỉ đánh dấu dòng, xoá thật khi merge.
- `ALTER TABLE t DELETE WHERE ...` là mutation nặng: ghi lại cả part.
- `DELETE` bắt buộc có `WHERE`. Xoá hết thì dùng `TRUNCATE`.
- Xoá theo cả khoảng thời gian lớn thì `DROP PARTITION` rẻ nhất.

**Luyện:** [Đề 1 câu 11](#/exam/1/11), [Đề 3 câu 4](#/exam/3/4), [Đề 4 câu 10](#/exam/4/10), [Đề 5 câu 12](#/exam/5/12), [Đề 6 câu 9](#/exam/6/9), [Đề 7 câu 11](#/exam/7/11), [Đề 8 câu 10](#/exam/8/10), [Đề 9 câu 10](#/exam/9/10), [Đề 10 câu 9](#/exam/10/9)

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

### 5.2 Upsert với ReplacingMergeTree

Thay vì sửa dòng cũ, cứ insert dòng mới cùng khoá. Khi merge, ClickHouse giữ lại một dòng cho mỗi khoá.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.profile (id UInt32, name String, version UInt32, is_deleted UInt8)
ENGINE = ReplacingMergeTree(version, is_deleted)
ORDER BY id;

INSERT INTO ontap.profile VALUES (1, 'mới', 5, 0), (2, 'còn', 1, 0);
INSERT INTO ontap.profile VALUES (1, 'cũ, đến trễ', 3, 0), (2, 'còn', 2, 1);

SELECT count() AS raw_rows FROM ontap.profile;
SELECT id, name FROM ontap.profile FINAL;
```

**Cần nhớ**
- Khoá để nhận diện trùng là `ORDER BY`, không phải `PRIMARY KEY`.
- Tham số `version` giữ dòng có giá trị lớn nhất. Không có thì giữ dòng insert sau cùng.
- Tham số `is_deleted` (`UInt8`) để xoá: insert dòng có version cao hơn và cờ bằng 1.
- Đọc cho đúng: `FINAL`, hoặc `argMax(cột, version) ... GROUP BY khoá`.
- Dedup chỉ diễn ra **trong cùng partition**.

**Lỗi hay gặp**
- Đưa `version` hoặc `updated_at` vào `ORDER BY`: không dòng nào được gộp.
- Tin rằng `OPTIMIZE TABLE ... FINAL` là cách dùng hằng ngày. Lệnh này rất nặng.

**Luyện:** [Đề 1 câu 12](#/exam/1/12), [Đề 3 câu 11](#/exam/3/11), [Đề 4 câu 11](#/exam/4/11), [Đề 7 câu 9](#/exam/7/9), [Đề 8 câu 9](#/exam/8/9), [Đề 10 câu 7](#/exam/10/7)

Docs: https://clickhouse.com/docs/guides/replacing-merge-tree

### 5.3 Update thường xuyên với CollapsingMergeTree

Mỗi dòng có cột `sign`: 1 là trạng thái đang có, -1 là huỷ. Khi merge, một cặp 1 và -1 cùng khoá triệt tiêu nhau.

```sql
CREATE DATABASE IF NOT EXISTS ontap;
CREATE OR REPLACE TABLE ontap.balance (user_id UInt32, amount Int64, sign Int8)
ENGINE = CollapsingMergeTree(sign)
ORDER BY user_id;

INSERT INTO ontap.balance VALUES (1, 100, 1), (2, 50, 1);
-- user 1 đổi từ 100 thành 80: huỷ dòng cũ, rồi ghi dòng mới
INSERT INTO ontap.balance VALUES (1, 100, -1), (1, 80, 1);

SELECT user_id, sum(amount * sign) AS amount
FROM ontap.balance
GROUP BY user_id
HAVING sum(sign) > 0
ORDER BY user_id;

SELECT sum(sign) AS users, sum(amount * sign) AS total FROM ontap.balance;
```

**Cần nhớ**
- Dòng huỷ phải **chép đúng giá trị cũ**, nên cần biết trạng thái cũ trước khi update.
- Thứ tự insert quan trọng: dòng huỷ trước, dòng mới sau. Không đảm bảo được thứ tự thì dùng `VersionedCollapsingMergeTree(sign, version)`.
- Đếm bằng `sum(sign)`, tính tổng bằng `sum(x * sign)`, hoặc đọc với `FINAL`.
- `sign` phải là `Int8`.

**So với ReplacingMergeTree:** Collapsing cho tính tổng đúng mà không cần `FINAL`, đổi lại phải biết giá trị cũ. Replacing đơn giản hơn vì chỉ cần insert dòng mới.

**Luyện:** [Đề 2 câu 11](#/exam/2/11), [Đề 3 câu 12](#/exam/3/12), [Đề 5 câu 10](#/exam/5/10), [Đề 6 câu 12](#/exam/6/12), [Đề 9 câu 12](#/exam/9/12), [Đề 10 câu 8](#/exam/10/8)

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree

## Mẹo khi thi

**Trước khi thi**
- Mở sẵn trong docs các trang: các engine họ MergeTree, `CREATE DICTIONARY`, `s3`, materialized view, projection, skipping index.
- Tập dùng ô tìm kiếm của docs, vì đó là công cụ duy nhất được phép.

**Trong lúc thi**
- Đọc lướt cả đề, làm câu chắc trước. 2 giờ cho 12 câu là khoảng 10 phút mỗi câu.
- Tên database, bảng, cột phải đúng từng chữ. Bài được chấm chủ yếu bằng script.
- Làm xong mỗi câu thì tự kiểm tra: số dòng, vài dòng mẫu, `SHOW CREATE TABLE`.

**Các lệnh tự kiểm tra**

```sql example
SHOW CREATE TABLE db.t;                             -- định nghĩa bảng
EXPLAIN indexes = 1 SELECT ...;                     -- granule đọc trên tổng
EXPLAIN ESTIMATE SELECT ...;                        -- số dòng và granule sẽ đọc
SELECT * FROM system.mutations WHERE NOT is_done;   -- MATERIALIZE, DELETE đã xong chưa
SELECT * FROM system.data_skipping_indices;         -- skipping index
SELECT * FROM system.projections;                   -- projection
SELECT name, status, last_exception FROM system.dictionaries;
```
