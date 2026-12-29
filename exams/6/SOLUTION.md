# Lời giải đề 6: Payments and wallets

Nên tự làm hết đề rồi mới đọc. Xem riêng một câu: `./exam solution 6 <task>`.

## Task 1: UUID, ngày sinh cũ và số thập phân chính xác

```sql
CREATE DATABASE IF NOT EXISTS bank;
CREATE TABLE bank.accounts
(
    account_id   UUID,
    holder       String,
    birth_date   Date32,
    currency     LowCardinality(String),
    credit_limit Decimal(14, 4),
    risk_score   Int8
)
ENGINE = MergeTree
ORDER BY account_id;

INSERT INTO bank.accounts
SELECT * FROM file('bank_accounts.csv', 'CSVWithNames',
    'account_id UUID, holder String, birth_date Date32, currency String, credit_limit Decimal(14, 4), risk_score Int8');
```

**Vì sao**
- `UUID` chiếm 16 byte, còn dạng chữ là 36 ký tự.
- `Date` chỉ bắt đầu từ 1970-01-01. Ngày sinh năm 1935 cần `Date32` (từ năm 1900).
- 10 chữ số trước dấu phẩy cộng tối đa 4 chữ số sau là 14, nên `Decimal(14, 4)`. Precision từ 10 đến 18 đều chiếm 8 byte, vì vậy `Decimal(18, 4)` cũng được.
- `Int8` chứa từ -128 đến 127.

**Lỗi hay gặp:** viết `Decimal(10, 4)`. Tham số đầu là **tổng** số chữ số, nên kiểu này chỉ còn 6 chữ số trước dấu phẩy.

Docs: https://clickhouse.com/docs/sql-reference/data-types/date32

## Task 2: Che số thẻ khi insert

```sql
CREATE TABLE bank.card_payments
(
    payment_id  UInt32,
    card_masked String,
    amount      Decimal(12, 2),
    paid_at     DateTime
)
ENGINE = MergeTree
ORDER BY payment_id;

INSERT INTO bank.card_payments
WITH replaceRegexpAll(card_number, '[^0-9]', '') AS digits
SELECT
    payment_id,
    concat(repeat('*', length(digits) - 4), right(digits, 4)),
    toDecimal64(replaceAll(amount, ',', ''), 2),
    parseDateTimeBestEffort(paid_at, 'UTC')
FROM s3('http://s3:9000/exam/bank/card_payments.csv.zst', 'examuser', 'exampass123', 'CSVWithNames',
        'payment_id UInt32, card_number String, amount String, paid_at String');
```

**Vì sao**
- Che ngay trong câu `INSERT ... SELECT` thì số thẻ gốc không bao giờ được ghi xuống bảng.
- Bỏ hết ký tự không phải số trước, rồi mới đếm độ dài: thẻ 15 số có 11 dấu `*`, thẻ 16 số có 12 dấu. Lấy `right(card_number, 4)` từ chuỗi gốc là sai với thẻ 15 số có dấu cách, vì nhóm cuối chỉ có 3 chữ số.
- `parseDateTimeBestEffort` hiểu phần offset (`+07:00`, `Z`) và đổi về đúng thời điểm.
- Khai báo cột là `String` trong hàm `s3` để tự kiểm soát việc chuyển kiểu.

**Lỗi hay gặp:** cắt 19 ký tự đầu của `paid_at` rồi đổi sang `DateTime`: mất offset, giờ bị lệch.

Docs: https://clickhouse.com/docs/sql-reference/functions/type-conversion-functions

## Task 3: Primary key có khoảng thời gian

```sql
CREATE TABLE bank.ledger
(
    booked_at  DateTime,
    bank       LowCardinality(String),
    channel    LowCardinality(String),
    account_id UInt32,
    amount     Decimal(12, 2)
)
ENGINE = MergeTree
ORDER BY (bank, channel, booked_at);

INSERT INTO bank.ledger SELECT * FROM lab6.ledger;
```

**Vì sao**
- Cột lọc bằng `=` đứng trước, cột lọc theo khoảng (`booked_at`) đứng cuối.
- Query A không lọc `channel`, nhưng vẫn nhanh: chỉ có 4 channel nên trong mỗi channel, ClickHouse vẫn loại được các granule nằm ngoài tháng cần tìm.

**Lỗi hay gặp**
- `(bank, booked_at, channel)`: A và C tốt, nhưng B phải đọc hết dữ liệu của bank vì mỗi granule đều có đủ 4 channel.
- `(booked_at, ...)`: A phải đọc dữ liệu cả tháng của mọi bank, còn B đọc toàn bảng.

**Cách khác:** `(channel, bank, booked_at)` cũng đạt, vì cả hai cột đầu đều rất ít giá trị.

Docs: https://clickhouse.com/docs/guides/best-practices/sparse-primary-indexes

## Task 4: Copy bảng và loại dòng lặp

```sql
CREATE TABLE bank.transfers
(
    transfer_id UInt32,
    currency    LowCardinality(String),
    amount      Decimal(18, 3),
    received_at DateTime
)
ENGINE = MergeTree
ORDER BY transfer_id;

INSERT INTO bank.transfers
SELECT
    transfer_id,
    currency,
    toDecimal64(amount_minor, 3) / multiIf(currency = 'VND', 1, currency = 'KWD', 1000, 100),
    received_at
FROM lab6.transfer_feed
ORDER BY transfer_id, received_at
LIMIT 1 BY transfer_id;
```

**Vì sao**
- `LIMIT 1 BY transfer_id` giữ dòng đầu tiên của mỗi `transfer_id` theo thứ tự của `ORDER BY`, tức là dòng nhận sớm nhất.
- Đổi sang `Decimal` có 3 chữ số thập phân trước rồi mới chia, nên kết quả chính xác.

**Lỗi hay gặp**
- `SELECT DISTINCT`: các bản lặp khác `received_at` và `amount_minor`, nên không bị loại.
- `amount_minor / 1000` ra số thực. Khi ghi vào `Decimal`, phần dư bị cắt chứ không làm tròn, nên một số dòng lệch ở chữ số cuối.
- `min(received_at)` đi cùng `any(amount_minor)`: hai giá trị có thể đến từ hai dòng khác nhau.

**Cách khác:** gom nhóm và dùng `argMin`.

```sql example
SELECT transfer_id, any(currency), argMin(amount_minor, received_at), min(received_at)
FROM lab6.transfer_feed
GROUP BY transfer_id;
```

Docs: https://clickhouse.com/docs/sql-reference/statements/select/limit-by

## Task 5: Dictionary tỷ giá theo khoảng ngày

```sql
CREATE DICTIONARY bank.dict_fx
(
    currency   String,
    valid_from Date,
    valid_to   Date,
    rate       Decimal(18, 8)
)
PRIMARY KEY currency
SOURCE(CLICKHOUSE(DB 'lab6' TABLE 'fx_rates'))
LAYOUT(COMPLEX_KEY_RANGE_HASHED())
RANGE(MIN valid_from MAX valid_to)
LIFETIME(300);

CREATE VIEW bank.v_volume_usd AS
SELECT
    currency,
    count() AS payments,
    round(sum(amount * dictGetOrDefault('bank.dict_fx', 'rate', tuple(currency), paid_on, toDecimal64(1, 8))), 2) AS amount_usd
FROM lab6.fx_payments
GROUP BY currency;
```

**Vì sao**
- Layout dạng `RANGE_HASHED` tìm theo key **và** một ngày nằm trong khoảng `MIN` đến `MAX`, tính cả hai đầu.
- Key ở đây là `String`, nên layout là `COMPLEX_KEY_RANGE_HASHED`. Khi tạo bằng SQL, viết `RANGE_HASHED()` cũng chạy: ClickHouse 25.8 tự đổi sang bản complex key vì key không phải số nguyên.
- `USD` không có trong dictionary, `dictGetOrDefault` trả về 1.

**Lỗi hay gặp:** dùng `dictGet` thường: `USD` nhận giá trị mặc định 0, tổng thành 0 mà không có lỗi nào được báo.

Docs: https://clickhouse.com/docs/sql-reference/statements/create/dictionary

## Task 6: Số dư mỗi ngày theo tài khoản

```sql
CREATE VIEW bank.v_daily_balance AS
SELECT
    account_id,
    day,
    change,
    sum(change) OVER (PARTITION BY account_id ORDER BY day) AS balance
FROM
(
    SELECT
        account_id,
        toDate(moved_at) AS day,
        sumIf(amount, direction = 'in') - sumIf(amount, direction = 'out') AS change
    FROM lab6.movements
    GROUP BY account_id, day
)
ORDER BY account_id, day;
```

**Vì sao**
- `PARTITION BY account_id` bắt đầu tổng luỹ kế lại từ đầu cho từng tài khoản.
- Subquery gom về một dòng mỗi ngày, window function chỉ cần cộng dồn các dòng đó.

**Lỗi hay gặp:** thiếu `PARTITION BY`: số dư của mọi tài khoản bị cộng chung vào nhau.

Docs: https://clickhouse.com/docs/sql-reference/window-functions

## Task 7: Hoạt động đáng ngờ theo khung 10 phút

```sql
CREATE VIEW bank.v_suspicious AS
SELECT
    account_id,
    toStartOfInterval(attempted_at, INTERVAL 10 MINUTE) AS bucket,
    count()                                             AS attempts,
    countIf(result = 'declined')                        AS declined,
    arraySort(groupUniqArray(country))                  AS countries
FROM lab6.auth_attempts
GROUP BY account_id, bucket
HAVING length(countries) >= 3;
```

**Vì sao**
- `groupUniqArray` gom các giá trị khác nhau thành mảng nhưng không đảm bảo thứ tự, nên cần `arraySort`.
- Điều kiện trên kết quả aggregate phải đặt ở `HAVING`, vì `WHERE` chạy trước khi gom nhóm.

**Lỗi hay gặp:** dùng `groupArray`: mảng có cả giá trị lặp, 3 lần thử từ cùng một nước cũng bị tính.

Docs: https://clickhouse.com/docs/sql-reference/aggregate-functions/reference/groupuniqarray

## Task 8: Materialized view với state có điều kiện

```sql
CREATE TABLE bank.merchant_monthly
(
    merchant_id UInt16,
    month       Date,
    captured    AggregateFunction(sumIf, Decimal(12, 2), UInt8),
    payers      AggregateFunction(uniqExactIf, UInt32, UInt8),
    last_amount AggregateFunction(argMax, Decimal(12, 2), DateTime)
)
ENGINE = AggregatingMergeTree
ORDER BY (merchant_id, month);

CREATE MATERIALIZED VIEW bank.mv_merchant_monthly TO bank.merchant_monthly AS
SELECT
    merchant_id,
    toStartOfMonth(paid_at)                         AS month,
    sumIfState(amount, status = 'captured')         AS captured,
    uniqExactIfState(account_id, status = 'captured') AS payers,
    argMaxState(amount, paid_at)                    AS last_amount
FROM lab6.merchant_payments
GROUP BY merchant_id, month;

INSERT INTO bank.merchant_monthly
SELECT
    merchant_id,
    toStartOfMonth(paid_at) AS month,
    sumIfState(amount, status = 'captured'),
    uniqExactIfState(account_id, status = 'captured'),
    argMaxState(amount, paid_at)
FROM lab6.merchant_payments
GROUP BY merchant_id, month;

INSERT INTO lab6.merchant_payments SELECT * FROM lab6.merchant_payments_new;

CREATE VIEW bank.v_merchant_monthly AS
SELECT
    merchant_id,
    month,
    sumIfMerge(captured)     AS captured,
    uniqExactIfMerge(payers) AS payers,
    argMaxMerge(last_amount) AS last_amount
FROM bank.merchant_monthly
GROUP BY merchant_id, month;
```

**Vì sao**
- Mỗi cột có điều kiện riêng, nên điều kiện nằm trong `-If`. Nếu đặt `WHERE status = 'captured'` thì `last_amount` sẽ bỏ sót các lần thanh toán khác.
- `argMaxState(amount, paid_at)` lưu cả giá trị lẫn thời điểm, nhờ vậy khi gộp vẫn biết lần nào mới nhất.

**Lỗi hay gặp:** lưu `last_amount` bằng `SimpleAggregateFunction(anyLast, ...)`: kết quả phụ thuộc thứ tự merge, không phụ thuộc `paid_at`.

**Cách khác:** `captured` có thể là `SimpleAggregateFunction(sum, Decimal(38, 2))` và ghi bằng `sumIf`.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/aggregatingmergetree

## Task 9: Lightweight delete theo khoảng ngày

```sql
DELETE FROM lab6.payment_requests
WHERE created_at >= '2025-02-01' AND created_at < '2025-03-01'
  AND status IN ('expired', 'canceled');
```

**Vì sao**
- Khoảng nửa mở (`>=` đầu tháng, `<` đầu tháng sau) lấy trọn ngày cuối tháng.

**Lỗi hay gặp**
- `created_at BETWEEN '2025-02-01' AND '2025-02-28'`: với `DateTime`, mốc cuối là 00:00:00, nên gần như cả ngày 28 bị bỏ sót.
- `... AND status = 'expired' OR status = 'canceled'`: `AND` ưu tiên hơn `OR`, nên dòng `canceled` của mọi tháng đều bị xoá.

Docs: https://clickhouse.com/docs/sql-reference/statements/delete

## Task 10: Một projection cho hai báo cáo

```sql
ALTER TABLE lab6.topups
    ADD PROJECTION p_provider_day
    (
        SELECT provider, toDate(created_at), count(), sum(amount), sum(fee), max(fee)
        GROUP BY provider, toDate(created_at)
    );

ALTER TABLE lab6.topups
    MATERIALIZE PROJECTION p_provider_day SETTINGS mutations_sync = 1;
```

**Vì sao**
- Projection lưu state của aggregate, nên có thể gộp tiếp từ mức ngày lên mức provider. Báo cáo B vì vậy dùng được cùng projection với báo cáo A.
- `GROUP BY` của projection phải có đủ các cột nhóm của cả hai query, và phần `SELECT` phải có đủ các hàm aggregate của cả hai.

**Lỗi hay gặp:** thiếu một hàm, ví dụ `max(fee)`: báo cáo B lặng lẽ quay về đọc toàn bộ bảng. Kiểm tra bằng `EXPLAIN`.

Docs: https://clickhouse.com/docs/sql-reference/statements/alter/projection

## Task 11: Index minmax trên cột tiền phù hợp

```sql
ALTER TABLE lab6.fund_ledger ADD INDEX idx_money fund_total TYPE minmax GRANULARITY 1;
ALTER TABLE lab6.fund_ledger MATERIALIZE INDEX idx_money SETTINGS mutations_sync = 1;
```

**Vì sao**
- `minmax` lưu giá trị nhỏ nhất và lớn nhất của từng khối, và chỉ có ích khi các khối có khoảng giá trị khác nhau.
- `fund_total` là số cộng dồn theo `entry_no`, tiền vào nhiều hơn tiền ra, nên nó tăng dần theo thứ tự sắp xếp. Mỗi khối có một khoảng hẹp riêng.
- `amount` ngẫu nhiên: khối nào cũng trải từ khoảng -1000 đến 1000, nên không bỏ qua được khối nào.

Cách tự kiểm tra trước khi tạo index:

```sql example
SELECT intDiv(entry_no, 8192) AS block, min(amount), max(amount), min(fund_total), max(fund_total)
FROM lab6.fund_ledger GROUP BY block ORDER BY block LIMIT 5;
```

**Lỗi hay gặp:** quên `MATERIALIZE INDEX`: index chỉ có cho dữ liệu insert sau đó.

Docs: https://clickhouse.com/docs/optimize/skipping-indexes

## Task 12: Áp dụng log thay đổi với CollapsingMergeTree

```sql
CREATE TABLE bank.wallets
(
    wallet_id UInt32,
    currency  LowCardinality(String),
    balance   Decimal(14, 2),
    sign      Int8
)
ENGINE = CollapsingMergeTree(sign)
ORDER BY wallet_id;

INSERT INTO bank.wallets SELECT wallet_id, currency, balance, 1 FROM lab6.wallet_opening;

-- mỗi dòng log thành tối đa hai dòng: huỷ số dư cũ (-1), ghi số dư mới (+1)
INSERT INTO bank.wallets
SELECT wallet_id, currency, assumeNotNull(state.1), state.2
FROM
(
    SELECT wallet_id, seq, currency, arrayJoin([(old_balance, -1), (new_balance, 1)]) AS state
    FROM lab6.wallet_log
)
WHERE state.1 IS NOT NULL
ORDER BY wallet_id, seq, state.2;

CREATE VIEW bank.v_wallet_totals AS
SELECT currency, sum(sign) AS wallets, sum(balance * sign) AS total
FROM bank.wallets
GROUP BY currency;
```

**Vì sao**
- `arrayJoin` biến một dòng log thành cặp huỷ và ghi trong cùng một câu insert. Dòng có giá trị `NULL` bị bỏ: ví mới không có gì để huỷ, ví đóng không có số dư mới.
- `ORDER BY wallet_id, seq, state.2` đặt các dòng đúng thứ tự: huỷ cũ, ghi mới, rồi tới thay đổi tiếp theo. CollapsingMergeTree dựa vào thứ tự này để biết dòng nào là cuối cùng.
- `sum(sign)` và `sum(balance * sign)` đúng cả trước lẫn sau khi merge.

**Lỗi hay gặp**
- Tách thành hai câu insert, một câu ghi hết `+1` và một câu ghi hết `-1`. Mặc định ClickHouse gộp dòng ngay trong từng lần insert (`optimize_on_insert`), nên mỗi ví chỉ còn một dòng `+1` và một dòng `-1`, số dư sai.
- Dùng `count()` và `sum(balance)`: đếm cả dòng đã huỷ.

**Cách khác:** chỉ ghi thay đổi ròng, tức là huỷ số dư mở đầu rồi ghi số dư cuối cùng của mỗi ví.

Docs: https://clickhouse.com/docs/engines/table-engines/mergetree-family/collapsingmergetree
