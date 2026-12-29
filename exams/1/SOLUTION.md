# Lời giải đề 1: E-commerce shop

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 1 <task>`.

## Task 1: Tạo database, bảng và load TSV

```sql
CREATE DATABASE IF NOT EXISTS shop;
CREATE TABLE shop.products
(
    product_id UInt16,
    name       String,
    category   LowCardinality(String),
    price      Decimal(10, 2),
    created_at Date
)
ENGINE = MergeTree
ORDER BY product_id;

INSERT INTO shop.products FROM INFILE 'products.tsv' FORMAT TSVWithNames;
```

**Vì sao**
- `UInt16` chứa được tới 65.535, vừa đủ cho giới hạn 60.000. `UInt8` chỉ tới 255, còn `UInt32` tốn gấp đôi.
- `LowCardinality(String)` lưu cột dưới dạng từ điển, hợp với cột có ít giá trị khác nhau (mốc hay dùng là dưới khoảng 10.000).
- Tiền thì dùng `Decimal`, không dùng `Float` vì float bị sai số.

**Lỗi hay gặp**
- Dùng `FORMAT TSV` cho file có header: dòng tiêu đề bị đọc như dữ liệu. Phải là `TSVWithNames`.
- `FROM INFILE` là tính năng của `clickhouse-client`, không chạy được trong Web UI. Ở đó thì dùng `INSERT INTO ... SELECT * FROM file('products.tsv')`.

**Mẹo:** `DESCRIBE file('products.tsv')` cho xem kiểu dữ liệu ClickHouse tự đoán, rồi sửa lại cho gọn.

Docs: https://clickhouse.com/docs/sql-reference/statements/insert-into

## Task 2: Load CSV kèm biến đổi

```sql
CREATE TABLE shop.orders
(
    order_id    UInt32,
    customer_id UInt32,
    product_id  UInt16,
    quantity    UInt8,
    unit_price  Decimal(10, 2),
    status      LowCardinality(String),
    country     LowCardinality(String),
    ordered_at  DateTime,
    total       Decimal(12, 2)
)
ENGINE = MergeTree
ORDER BY order_id;

INSERT INTO shop.orders
SELECT
    order_id, customer_id, product_id, quantity, unit_price,
    lower(trim(status)),
    if(country = '', 'unknown', country),
    parseDateTime(ordered_at, '%d/%m/%Y %H:%i:%S'),
    quantity * unit_price
FROM file('orders.csv', 'CSVWithNames',
    'order_id UInt32, customer_id UInt32, product_id UInt16, quantity UInt8, unit_price Decimal(10,2),
     status String, country String, ordered_at String');
```

**Vì sao**
- Tự khai báo schema cho `file()` để kiểm soát kiểu. Nếu để tự đoán, `unit_price` thành `Float64` và cột có thể thành `Nullable`.
- `parseDateTime` dùng cú pháp của MySQL: `%i` là phút, `%S` là giây (`%M` là tên tháng).

**Cách khác** là dùng `input()`, đẩy file vào từ shell (`./exam shell`). Cách này hợp khi file nằm ở máy client chứ không ở server:

```bash
clickhouse-client -q "
  INSERT INTO shop.orders
  SELECT order_id, ..., quantity * unit_price
  FROM input('order_id UInt32, ..., ordered_at String')
  FORMAT CSVWithNames" < orders.csv
```

Lưu ý: `INSERT ... SELECT ... FROM input(...)` không ghép được với `FROM INFILE`, sẽ báo lỗi cú pháp.

**Lỗi hay gặp:** nhầm `03/04/2025` là ngày 3 tháng 4 hay ngày 4 tháng 3. `parseDateTimeBestEffort` hiểu là ngày trước (đúng với đề này), còn `parseDateTimeBestEffortUS` hiểu là tháng trước. Ghi rõ format như trên là chắc nhất.

Docs: https://clickhouse.com/docs/sql-reference/functions/type-conversion-functions

## Task 3: Chọn primary key

```sql
CREATE TABLE shop.events
(
    ts          DateTime,
    event_type  LowCardinality(String),
    user_id     UInt32,
    page        String,
    duration_ms UInt32
)
ENGINE = MergeTree
ORDER BY (event_type, user_id, ts);

INSERT INTO shop.events SELECT * FROM lab1.events;
```

**Vì sao**
- Query A chỉ lọc theo `event_type`, nên cột này phải đứng đầu key.
- Query B lọc thêm `user_id`, nên cột này đứng thứ hai.
- Nguyên tắc chung: cột hay nằm trong `WHERE` đứng trước. Nếu nhiều cột cùng hay được lọc, cột có ít giá trị khác nhau đứng trước.

**Nếu đảo thành `(user_id, event_type)`:** query B vẫn nhanh nhưng query A đọc cả bảng. Mỗi granule 8.192 dòng chứa khoảng 400 user, nên loại event nào cũng có mặt và không bỏ qua được granule nào.

**Cách tự kiểm tra**

```sql example
EXPLAIN indexes = 1 SELECT * FROM shop.events WHERE event_type = 'purchase' AND user_id = 4242;
-- xem dòng "Granules: đọc/tổng"
```

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

## Task 4: Load Parquet từ S3

```sql
CREATE TABLE shop.reviews
(
    review_id  UInt32,
    product_id UInt16,
    rating     UInt8,
    body       String,
    created_at DateTime
)
ENGINE = MergeTree
ORDER BY (product_id, review_id);

INSERT INTO shop.reviews
SELECT review_id, product_id, rating, body, fromUnixTimestamp64Milli(created_ms)
FROM s3('http://s3:9000/exam/shop/reviews.parquet', 'examuser', 'exampass123', 'Parquet')
WHERE rating BETWEEN 1 AND 5;
```

**Vì sao**
- `fromUnixTimestamp64Milli` đổi mili giây thành `DateTime64(3)`, khi insert sẽ tự về `DateTime`. Cách khác: `toDateTime(intDiv(created_ms, 1000))`.
- Parquet có sẵn schema nên không cần khai báo cột.

**Lỗi hay gặp:** đưa thẳng `created_ms` vào `toDateTime()`. Hàm này nhận giây, nên ngày tháng sẽ sai hoàn toàn.

**Mẹo khi thi:** bucket public thì bỏ hai tham số key, hoặc ghi `NOSIGN`.

Docs: https://clickhouse.com/docs/sql-reference/table-functions/s3

## Task 5: Tìm chuỗi con theo giờ

```sql
CREATE VIEW shop.v_checkout_hourly AS
SELECT
    toStartOfHour(ts) AS hour,
    count()           AS hits,
    uniqExact(user_id) AS users
FROM lab1.page_hits
WHERE positionCaseInsensitive(url, 'checkout') > 0
GROUP BY hour
ORDER BY hour;
```

**Vì sao**
- `positionCaseInsensitive` trả vị trí tìm thấy, 0 nếu không có. Viết `url ILIKE '%checkout%'` cũng đúng.
- Đề đòi số chính xác nên dùng `uniqExact` (hoặc `count(DISTINCT ...)`). `uniq` chỉ là ước lượng.

**Lỗi hay gặp:** dùng `LIKE` hay `position`, vốn phân biệt hoa thường, nên sót `CheckOut` và `Checkout`.

Docs: https://clickhouse.com/docs/sql-reference/functions/string-search-functions

## Task 6: Thống kê theo category

```sql
CREATE VIEW shop.v_category_stats AS
SELECT
    category,
    count()                      AS sales,
    sum(amount)                  AS revenue,
    uniqExact(customer_id)       AS customers,
    max(amount)                  AS max_amount,
    quantileExact(0.95)(amount)  AS p95_amount
FROM lab1.sales
WHERE sold_at >= '2025-02-01' AND sold_at < '2025-03-01'
GROUP BY category
ORDER BY revenue DESC;
```

**Vì sao**
- Hàm quantile có hai cặp ngoặc: cặp đầu là mức quantile, cặp sau là cột.
- `quantile` là ước lượng, `quantileExact` là chính xác nhưng tốn RAM hơn.

**Lỗi hay gặp:** `sold_at BETWEEN '2025-02-01' AND '2025-02-28'` làm mất cả ngày 28, vì mốc cuối được hiểu là 00:00:00.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/quantileexact

## Task 7: Dictionary

```sql
CREATE DICTIONARY shop.dict_customers
(
    customer_id UInt64,
    name        String,
    tier        String DEFAULT 'none'
)
PRIMARY KEY customer_id
SOURCE(CLICKHOUSE(DB 'lab1' TABLE 'customers'))
LAYOUT(HASHED())
LIFETIME(MIN 300 MAX 600);

CREATE VIEW shop.v_tier_revenue AS
SELECT
    dictGet('shop.dict_customers', 'tier', customer_id) AS tier,
    sum(amount) AS revenue
FROM lab1.invoices
GROUP BY tier;
```

**Vì sao**
- `DEFAULT 'none'` là giá trị trả về khi không tìm thấy key.
- `HASHED` là layout an toàn cho hầu hết trường hợp key số. `FLAT` nhanh hơn nhưng chỉ hợp khi key nhỏ (mặc định dưới 500.000).
- `LIFETIME` là khoảng thời gian (giây) để dictionary tự nạp lại.

**Lỗi hay gặp:** quên một trong bốn phần `PRIMARY KEY`, `SOURCE`, `LAYOUT`, `LIFETIME`.

**Cách tự kiểm tra:** `SELECT name, status, last_exception FROM system.dictionaries`.

Docs: https://clickhouse.com/docs/sql-reference/statements/create/dictionary

## Task 8: Materialized view với AggregatingMergeTree

```sql
CREATE TABLE shop.daily_payments
(
    day       Date,
    method    LowCardinality(String),
    total     AggregateFunction(sum, Decimal(10, 2)),
    customers AggregateFunction(uniqExact, UInt32)
)
ENGINE = AggregatingMergeTree
ORDER BY (day, method);

CREATE MATERIALIZED VIEW shop.mv_daily_payments TO shop.daily_payments AS
SELECT
    toDate(paid_at)             AS day,
    method,
    sumState(amount)            AS total,
    uniqExactState(customer_id) AS customers
FROM lab1.payments
GROUP BY day, method;

INSERT INTO shop.daily_payments
SELECT toDate(paid_at) AS day, method, sumState(amount), uniqExactState(customer_id)
FROM lab1.payments
GROUP BY day, method;

INSERT INTO lab1.payments SELECT * FROM lab1.payments_new;

CREATE VIEW shop.v_daily_payments AS
SELECT day, method, sumMerge(total) AS total, uniqExactMerge(customers) AS customers
FROM shop.daily_payments
GROUP BY day, method;
```

**Vì sao**
- Materialized view chỉ xử lý dữ liệu **insert sau khi nó được tạo**, nên dữ liệu cũ phải nạp tay (backfill).
- Bộ ba cần nhớ: cột kiểu `AggregateFunction(...)`, ghi bằng hàm `-State`, đọc bằng hàm `-Merge`.
- Khi đọc vẫn phải `GROUP BY`, vì các part có thể chưa merge.

**Lỗi hay gặp**
- Quên đặt alias trong MV. MV khớp cột với bảng đích theo **tên**, nên alias sai sẽ báo lỗi `THERE_IS_NO_COLUMN`. Ngược lại, `INSERT ... SELECT` lúc backfill khớp theo **thứ tự** cột.
- Lưu số khách bằng `count` hoặc `sum`: cùng một khách ở hai lần insert sẽ bị đếm hai lần.
- Backfill sau khi đã insert `payments_new`: phần mới bị tính hai lần.

**Làm sai muốn làm lại:** `./exam redo 1 8` đưa riêng câu này về ban đầu.

Docs: https://clickhouse.com/docs/materialized-view/incremental-materialized-view

## Task 9: Projection

```sql
ALTER TABLE lab1.page_views
    ADD PROJECTION p_user (SELECT * ORDER BY user_id);

ALTER TABLE lab1.page_views
    MATERIALIZE PROJECTION p_user SETTINGS mutations_sync = 1;
```

**Vì sao**
- Projection là bản sao ẩn của dữ liệu với thứ tự sắp xếp khác. ClickHouse tự chọn dùng khi có lợi.
- `ADD PROJECTION` chỉ áp dụng cho dữ liệu mới. Dữ liệu cũ cần `MATERIALIZE PROJECTION`.
- `mutations_sync = 1` để lệnh chờ xong mới trả về.

**Cách tự kiểm tra:** `EXPLAIN` câu query, trong kết quả phải thấy `ReadFromMergeTree (p_user)`.

Docs: https://clickhouse.com/docs/sql-reference/statements/alter/projection

## Task 10: Skipping index minmax

```sql
ALTER TABLE lab1.app_logs
    ADD INDEX idx_request request_id TYPE minmax GRANULARITY 1;

ALTER TABLE lab1.app_logs
    MATERIALIZE INDEX idx_request SETTINGS mutations_sync = 1;
```

**Vì sao**
- `minmax` lưu giá trị nhỏ nhất và lớn nhất của mỗi khối granule. Nó hiệu quả khi cột **tương quan với thứ tự sắp xếp**: ở đây `request_id` tăng theo `ts`.
- `GRANULARITY 1` nghĩa là mỗi granule có một mục index, lọc mịn nhất.

**Lỗi hay gặp:** quên `MATERIALIZE INDEX`, index có đó nhưng dữ liệu cũ không được hưởng.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 11: Lightweight delete

```sql
DELETE FROM lab1.accounts
WHERE email LIKE '%@spam.example' AND last_login < '2024-01-01';
```

**Vì sao**
- `DELETE FROM` chỉ đánh dấu dòng là đã xoá (cột ẩn `_row_exists`), và xoá thật khi merge. Nhẹ hơn nhiều so với `ALTER TABLE ... DELETE`, vốn ghi lại cả part.

**Mẹo:** chạy `SELECT count()` với cùng `WHERE` trước khi xoá.

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

## Task 12: Upsert với ReplacingMergeTree

```sql
CREATE TABLE shop.stock
(
    sku        String,
    warehouse  LowCardinality(String),
    quantity   UInt32,
    updated_at DateTime
)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY (sku, warehouse);

INSERT INTO shop.stock SELECT * FROM lab1.stock_feed;

CREATE VIEW shop.v_stock AS
SELECT sku, warehouse, quantity, updated_at
FROM shop.stock FINAL;
```

**Vì sao**
- `ORDER BY` chính là khoá để nhận diện trùng: các dòng cùng `(sku, warehouse)` được gộp làm một.
- Truyền `updated_at` làm version để giữ dòng mới nhất. Không truyền thì ClickHouse giữ dòng **insert sau cùng**, sai khi dữ liệu đến lộn xộn.
- Việc gộp chỉ xảy ra khi merge, không biết lúc nào. `FINAL` gộp ngay lúc đọc nên kết quả luôn đúng.

**Cách khác không dùng `FINAL`**

```sql example
SELECT sku, warehouse, argMax(quantity, updated_at) AS quantity, max(updated_at) AS updated_at
FROM shop.stock GROUP BY sku, warehouse;
```

**Lỗi hay gặp:** đưa `updated_at` vào `ORDER BY`. Khi đó mỗi lần cập nhật là một khoá riêng và không dòng nào được gộp.

Docs: https://clickhouse.com/docs/guides/replacing-merge-tree
